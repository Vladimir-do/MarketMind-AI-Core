"""Helpers for resolving product images during import parsing."""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
from contextlib import closing
from functools import lru_cache
from html import unescape
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

_PLACEHOLDER_IMAGE_HOSTS = {
    "example.com",
    "example.org",
    "example.net",
    "example.test",
    "img.test",
}

_USER_AGENT = "MarketMind-AI-Importer/1.0"
_REDIRECT_CODES = {301, 302, 303, 307, 308}
_MAX_REDIRECTS = 5


def _public_address(value: str) -> bool:
    address = ipaddress.ip_address(value.split("%", 1)[0])
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return (
        address.is_global
        and not address.is_multicast
        and not address.is_reserved
        and not getattr(address, "is_site_local", False)
    )


def _connect_public(host: str, port: int, timeout: float) -> socket.socket:
    """Resolve once, reject non-public answers, connect to the vetted sockaddr.

    Connecting to the hostname again after validation would permit DNS rebinding.
    TLS and HTTP still use the original hostname for verification and Host.
    """
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not addresses or any(not _public_address(item[4][0]) for item in addresses):
        raise OSError("Source host must resolve exclusively to public unicast addresses")
    last_error = None
    for family, kind, protocol, _, sockaddr in addresses:
        sock = socket.socket(family, kind, protocol)
        try:
            sock.settimeout(timeout)
            sock.connect(sockaddr)
            return sock
        except OSError as exc:
            last_error = exc
            sock.close()
    raise OSError("Could not connect to public source host") from last_error


class _PublicHTTPConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        self.sock = _connect_public(self.host, self.port, self.timeout)


class _PublicHTTPSConnection(http.client.HTTPSConnection):
    def connect(self) -> None:
        raw = _connect_public(self.host, self.port, self.timeout)
        try:
            self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def _fetch_source(url: str) -> tuple[bytes, str] | None:
    """Fetch only public HTTP(S) pages; validate each redirect before connecting."""
    for _ in range(_MAX_REDIRECTS + 1):
        current_url = _normalize_url(url)
        if not current_url:
            return None
        parsed = urlparse(current_url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        # Auto-discovery is an optional web-page fetch, not a generic service proxy.
        if port != (443 if parsed.scheme == "https" else 80):
            return None
        connection_class = _PublicHTTPSConnection if parsed.scheme == "https" else _PublicHTTPConnection
        target = parsed.path or "/"
        if parsed.params:
            target += ";" + parsed.params
        if parsed.query:
            target += "?" + parsed.query
        with closing(connection_class(parsed.hostname, port=port, timeout=12)) as connection:
            connection.request(
                "GET",
                target,
                headers={
                    "User-Agent": _USER_AGENT,
                    "Accept-Language": "ru,en;q=0.9",
                },
            )
            with closing(connection.getresponse()) as response:
                if response.status in _REDIRECT_CODES:
                    location = response.getheader("Location")
                    if not location:
                        return None
                    url = urljoin(current_url, location)
                    continue
                if not 200 <= response.status < 300:
                    return None
                content_type = response.getheader("Content-Type", "")
                if "html" not in content_type.lower() and "xml" not in content_type.lower():
                    return None
                return response.read(1_200_000), current_url
    return None


def resolve_image_url_from_source(source_url: str | None) -> str | None:
    """Fetch a product page and return the first usable image URL, if any."""
    url = _normalize_url(source_url)
    if not url:
        return None
    return _resolve_image_url_cached(url)


@lru_cache(maxsize=512)
def _resolve_image_url_cached(source_url: str) -> str | None:
    try:
        result = _fetch_source(source_url)
        if result is None:
            return None
        raw, source_url = result
    except (OSError, ValueError, http.client.HTTPException):
        return None

    soup = BeautifulSoup(raw, "lxml")
    for selector, attr in (
        ('meta[property="og:image"]', "content"),
        ('meta[name="twitter:image"]', "content"),
        ('meta[itemprop="image"]', "content"),
    ):
        node = soup.select_one(selector)
        if not node:
            continue
        url = _normalize_url(node.get(attr), base_url=source_url)
        if url:
            return url

    for selector in (
        '[itemprop="image"]',
        "img[class*='product']",
        "div[class*='product'] img",
        "div[class*='gallery'] img",
        "main img",
        "article img",
        "img",
    ):
        node = soup.select_one(selector)
        if not node:
            continue
        src = _normalize_url(node.get("src") or node.get("data-src") or node.get("content"), base_url=source_url)
        if src:
            return src
    return None


def _normalize_url(value: str | None, *, base_url: str | None = None) -> str | None:
    url = unescape((value or "").strip())
    if not url:
        return None
    if url.startswith("//"):
        url = f"https:{url}"
    elif base_url:
        try:
            url = urljoin(base_url, url)
        except ValueError:
            return None
    try:
        parsed = urlparse(url)
        host = parsed.hostname
        _ = parsed.port
        if (
            parsed.scheme not in {"http", "https"}
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url)
            or host.lower().rstrip(".") in _PLACEHOLDER_IMAGE_HOSTS
        ):
            return None
        # Reject obvious literal private image URLs without performing DNS for CDN links.
        try:
            ipaddress.ip_address(host.split("%", 1)[0])
        except ValueError:
            pass
        else:
            if not _public_address(host):
                return None
    except (ValueError, UnicodeError):
        return None
    return url
