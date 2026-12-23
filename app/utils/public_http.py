"""Direct, DNS-pinned connections for fetching untrusted public web pages."""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
from contextlib import closing
from http.cookies import SimpleCookie
from urllib.parse import quote, urljoin, urlsplit

from bs4 import UnicodeDammit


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


_MAX_REDIRECTS = 5
_MAX_HTML_BYTES = 5 * 1024 * 1024
_REDIRECT_CODES = {301, 302, 303, 307, 308}
_BLOCKED_HEADERS = {
    "host",
    "content-length",
    "transfer-encoding",
    "connection",
    "proxy-authorization",
    "accept-encoding",
}


def _public_target(url: str):
    """Validate URL syntax and literal IP before opening a DNS-pinned connection."""
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url):
        raise ValueError("Invalid source URL")
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None:
        raise ValueError("Source must be a public HTTP(S) URL without credentials")
    default_port = 443 if parsed.scheme == "https" else 80
    if parsed.port is not None and parsed.port != default_port:
        raise ValueError("Only standard HTTP(S) ports are permitted")
    try:
        address = ipaddress.ip_address(parsed.hostname.split("%", 1)[0])
    except ValueError:
        pass
    else:
        if not _public_address(str(address)):
            raise ValueError("Source must be a public unicast address")
    return parsed, default_port


def fetch_public_html(
    url: str, *, headers: dict[str, str] | None = None, cookies: dict[str, str] | None = None
) -> tuple[str, str]:
    """Fetch bounded HTML, pin every connection and never forward credentials cross-origin.

    Do not use environment proxy variables: a proxy would perform its own DNS lookup.
    """
    default_headers = {"User-Agent": "MarketMind-AI/1.0", "Accept": "text/html,application/xhtml+xml"}
    request_headers = {
        **default_headers,
        **{name: value for name, value in (headers or {}).items() if name.lower() not in _BLOCKED_HEADERS},
    }
    if cookies:
        jar = SimpleCookie(cookies)
        request_headers["Cookie"] = jar.output(header="", sep=";").strip()
    request_headers["Accept-Encoding"] = "identity"
    initial, initial_port = _public_target(url)
    origin = (initial.scheme, initial.hostname, initial_port)
    # Once a cross-origin redirect occurs, drop all caller-provided headers and cookies.
    same_origin = True
    for _ in range(_MAX_REDIRECTS + 1):
        parsed, port = _public_target(url)
        same_origin = same_origin and (parsed.scheme, parsed.hostname, port) == origin
        current_headers = request_headers if same_origin else {**default_headers, "Accept-Encoding": "identity"}
        connection_class = _PublicHTTPSConnection if parsed.scheme == "https" else _PublicHTTPConnection
        target = quote(parsed.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if parsed.query:
            target += "?" + quote(parsed.query, safe="/%?&=:@!$'()*+,;~-._")
        with closing(connection_class(parsed.hostname, port=port, timeout=20)) as connection:
            connection.request("GET", target, headers=current_headers)
            with closing(connection.getresponse()) as response:
                if response.status in _REDIRECT_CODES:
                    location = response.getheader("Location")
                    if not location:
                        raise ValueError("Redirect has no Location")
                    url = urljoin(url, location)
                    continue
                if not 200 <= response.status < 300:
                    raise ValueError(f"Source HTTP {response.status}")
                content_type = response.getheader("Content-Type", "").lower()
                if "html" not in content_type and "xml" not in content_type:
                    raise ValueError("Source is not HTML")
                if response.getheader("Content-Encoding", "identity").lower() not in {"", "identity"}:
                    raise ValueError("Unsupported source content encoding")
                data = response.read(_MAX_HTML_BYTES + 1)
                if len(data) > _MAX_HTML_BYTES:
                    raise ValueError("HTML exceeds configured size limit")
                charset = response.headers.get_content_charset()
                result = UnicodeDammit(data, known_definite_encodings=[charset] if charset else []).unicode_markup
                if result is None:
                    raise ValueError("Could not decode HTML")
                return result, url
    raise ValueError("Too many redirects")
