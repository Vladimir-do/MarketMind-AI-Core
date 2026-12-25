from __future__ import annotations

from urllib.parse import urlparse

YANDEX_MARKET_HOSTS = (
    "market.yandex.ru",
    "market.yandex.by",
    "market.yandex.kz",
    "market.yandex.uz",
)

OZON_HOSTS = ("ozon.ru",)

WILDBERRIES_HOSTS = ("wildberries.ru", "wb.ru")

FUNPAY_HOSTS = ("funpay.com",)


def _host_matches(host: str, domains: tuple[str, ...]) -> bool:
    # Exact host or a proper subdomain only — a plain substring check (e.g.
    # "ozon.ru" in host) also matches attacker-controlled hosts like
    # "ozon.ru.evil.com", which would route the URL to a real fetch/browser
    # navigation against an arbitrary host (SSRF).
    return any(host == item or host.endswith("." + item) for item in domains)


def _marketplace_host(url: str) -> str:
    if not url or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url):
        return ""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or parsed.username is not None or parsed.password is not None:
            return ""
        if parsed.port not in (None, 443 if parsed.scheme == "https" else 80):
            return ""
        return (parsed.hostname or "").lower()
    except ValueError:
        return ""


def is_yandex_market_url(url: str) -> bool:
    return _host_matches(_marketplace_host(url), YANDEX_MARKET_HOSTS)


def is_ozon_url(url: str) -> bool:
    return _host_matches(_marketplace_host(url), OZON_HOSTS)


def is_wildberries_url(url: str) -> bool:
    return _host_matches(_marketplace_host(url), WILDBERRIES_HOSTS)


def is_funpay_url(url: str) -> bool:
    return _host_matches(_marketplace_host(url), FUNPAY_HOSTS)
