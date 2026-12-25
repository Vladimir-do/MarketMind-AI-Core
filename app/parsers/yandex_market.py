import asyncio
import contextlib
import json
import re
from collections.abc import Awaitable, Callable
from time import perf_counter
from urllib.parse import quote_plus, urljoin, urlsplit, urlunsplit

import aiohttp
from bs4 import BeautifulSoup

from app.config import logger
from app.parsers.base import BaseParser, ProductData
from app.utils.urls import YANDEX_MARKET_HOSTS, is_yandex_market_url  # noqa: F401 — backward compat re-export

AttemptRecorder = Callable[..., Awaitable[None]]

MAX_FETCH_ATTEMPTS = 3
RETRY_BASE_DELAY_SECONDS = 1.0
MAX_SEARCH_HTML_BYTES = 8 * 1024 * 1024


async def _read_html(response: aiohttp.ClientResponse) -> str:
    data = bytearray()
    async for chunk in response.content.iter_chunked(64 * 1024):
        if len(data) + len(chunk) > MAX_SEARCH_HTML_BYTES:
            raise ValueError("Yandex Market HTML exceeds size limit")
        data.extend(chunk)
    return data.decode(response.charset or "utf-8", errors="replace")


def parse_yandex_market_html(html: str, url: str) -> ProductData | None:
    soup = BeautifulSoup(html or "", "lxml")
    page_text = soup.get_text(" ", strip=True).lower()

    json_ld_items = _json_ld_items(soup)
    product = _first_product_json_ld(json_ld_items)

    name = _json_value(product, "name") or _meta(soup, "og:title") or _h1(soup)
    name = _clean_name(name)
    if not name:
        return None

    offer = _json_value(product, "offers")
    price = _price_from_offer(offer) or _extract_price(page_text)
    old_price = None
    discount_pct = None
    availability = _availability_from_offer(offer, page_text, price)
    image_url = _image_from_json(product) or _meta(soup, "og:image")
    if image_url:
        image_url = urljoin(url, image_url)

    rating = _rating_from_json(product)
    reviews_count = _reviews_count_from_json(product)
    brand = _brand_from_json(product)
    category = _category_from_json(product)
    seller_name = _seller_from_offer(offer)
    reviews = _reviews_from_json(product)

    return ProductData(
        name=name,
        price=price,
        old_price=old_price,
        discount_pct=discount_pct,
        availability=availability,
        url=url,
        image_url=image_url,
        rating=rating,
        reviews_count=reviews_count,
        seller_name=seller_name,
        brand=brand,
        category=category,
        marketplace="yandex_market",
        reviews=reviews,
    )


def parse_yandex_market_search_html(html: str, max_results: int = 5) -> list[ProductData]:
    """Extract real product offers from Schema.org Product nodes in ItemList."""
    if max_results <= 0 or not html:
        return []
    soup = BeautifulSoup(html, "lxml")
    products: list[ProductData] = []
    seen_urls: set[str] = set()
    for node in _walk_json(_json_ld_items(soup)):
        if not isinstance(node, dict) or str(node.get("@type", "")).lower() != "product":
            continue
        name = _clean_name(node.get("name"))
        raw_url = node.get("url") or node.get("@id")
        product_url = raw_url.strip() if isinstance(raw_url, str) else ""
        if not name or not product_url:
            continue
        try:
            product_url = urljoin("https://market.yandex.ru/", product_url)
            if not is_yandex_market_url(product_url):
                continue
            target = urlsplit(product_url)
        except ValueError:
            continue
        # Only actual product pages, never search/category/tracking endpoints.
        if not target.path.lower().startswith(("/card/", "/product/", "/product--")):
            continue
        canonical_url = urlunsplit((target.scheme, target.netloc.lower(), target.path.rstrip("/"), "", ""))
        if canonical_url in seen_urls:
            continue
        seen_urls.add(canonical_url)
        offer = node.get("offers")
        price = _price_from_offer(offer)
        image_url = _image_from_json(node)
        if image_url:
            image_url = urljoin("https://market.yandex.ru/", image_url)
        products.append(
            ProductData(
                name=name,
                price=price,
                old_price=None,
                discount_pct=None,
                availability=_availability_from_offer(offer, "", price),
                url=product_url,
                image_url=image_url,
                rating=_rating_from_json(node),
                reviews_count=_reviews_count_from_json(node),
                seller_name=_seller_from_offer(offer),
                brand=_brand_from_json(node),
                category=_category_from_json(node),
                marketplace="yandex_market",
                reviews=_reviews_from_json(node),
            )
        )
        if len(products) >= max_results:
            break
    return products


class YandexMarketParser(BaseParser):
    def __init__(self, attempt_recorder: AttemptRecorder | None = None):
        self._attempt_recorder = attempt_recorder

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return is_yandex_market_url(url)

    async def _record_attempt(
        self,
        *,
        url: str,
        source: str,
        status: str,
        latency_ms: int,
        http_status: int | None = None,
        error: Exception | None = None,
    ) -> None:
        if not self._attempt_recorder:
            return
        with contextlib.suppress(Exception):
            await self._attempt_recorder(
                url=url,
                marketplace="yandex_market",
                source=source,
                status=status,
                latency_ms=latency_ms,
                http_status=http_status,
                error_class=type(error).__name__ if error else None,
                error_text=str(error) if error else None,
            )

    async def fetch_product(self, url: str) -> ProductData | None:
        if not is_yandex_market_url(url):
            return None
        started = perf_counter()
        status_code = None
        for attempt in range(MAX_FETCH_ATTEMPTS):
            status_code = None
            attempt_started = perf_counter()
            try:
                retry_server_error = False
                async with (
                    aiohttp.ClientSession(headers=_headers(url)) as session,
                    session.get(
                        url,
                        timeout=aiohttp.ClientTimeout(total=30),
                        allow_redirects=False,
                    ) as response,
                ):
                    status_code = response.status
                    retry_server_error = status_code >= 500 and attempt + 1 < MAX_FETCH_ATTEMPTS
                    html = await _read_html(response) if status_code == 200 else ""

                if retry_server_error:
                    await self._record_attempt(
                        url=url,
                        source="html",
                        status="http_error",
                        http_status=status_code,
                        latency_ms=int((perf_counter() - attempt_started) * 1000),
                    )
                    delay = RETRY_BASE_DELAY_SECONDS * (2**attempt)
                    logger.warning(
                        "Yandex Market temporary server error: "
                        f"status={status_code}, attempt={attempt + 1}/{MAX_FETCH_ATTEMPTS}; "
                        f"retrying in {delay:.1f}s"
                    )
                    await asyncio.sleep(delay)
                    continue

                latency_ms = int((perf_counter() - attempt_started) * 1000)
                if status_code in {403, 429}:
                    logger.warning(f"Yandex Market blocked: status={status_code} url={url}")
                    await self._record_attempt(
                        url=url,
                        source="html",
                        status="blocked",
                        http_status=status_code,
                        latency_ms=latency_ms,
                    )
                    return None
                if status_code >= 300:
                    await self._record_attempt(
                        url=url,
                        source="html",
                        status="http_error",
                        http_status=status_code,
                        latency_ms=latency_ms,
                    )
                    return None
                data = parse_yandex_market_html(html, url)
                if not data and _looks_blocked(html.lower()):
                    await self._record_attempt(
                        url=url,
                        source="html",
                        status="blocked",
                        http_status=status_code,
                        latency_ms=latency_ms,
                    )
                    return None
                await self._record_attempt(
                    url=url,
                    source="html",
                    status="ok" if data else "parse_error",
                    http_status=status_code,
                    latency_ms=latency_ms,
                )
                return data
            except (TimeoutError, aiohttp.ClientError) as exc:
                latency_ms = int((perf_counter() - attempt_started) * 1000)
                if attempt + 1 < MAX_FETCH_ATTEMPTS:
                    await self._record_attempt(
                        url=url,
                        source="html",
                        status="error",
                        http_status=status_code,
                        latency_ms=latency_ms,
                        error=exc,
                    )
                    delay = RETRY_BASE_DELAY_SECONDS * (2**attempt)
                    logger.warning(
                        "Yandex Market temporary network error: "
                        f"{type(exc).__name__}, attempt={attempt + 1}/{MAX_FETCH_ATTEMPTS}; "
                        f"retrying in {delay:.1f}s"
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.warning(f"Yandex Market fetch error after retries: {exc}")
                await self._record_attempt(
                    url=url,
                    source="html",
                    status="error",
                    http_status=status_code,
                    latency_ms=latency_ms,
                    error=exc,
                )
                return None
            except Exception as exc:
                latency_ms = int((perf_counter() - attempt_started) * 1000)
                logger.warning(f"Yandex Market fetch error: {exc}")
                await self._record_attempt(
                    url=url,
                    source="html",
                    status="error",
                    http_status=status_code,
                    latency_ms=latency_ms,
                    error=exc,
                )
                return None

        # Defensive fallback: the bounded loop always returns from its final attempt.
        await self._record_attempt(
            url=url,
            source="html",
            status="error",
            http_status=status_code,
            latency_ms=int((perf_counter() - started) * 1000),
        )
        return None

    async def search(self, query: str, max_results: int = 5) -> list[ProductData]:
        url = f"https://market.yandex.ru/search?text={quote_plus(query)}"
        if max_results <= 0 or not query.strip():
            return []
        for attempt in range(MAX_FETCH_ATTEMPTS):
            status = None
            attempt_started = perf_counter()
            retry_server_error = False
            try:
                async with (
                    aiohttp.ClientSession(headers=_headers(url)) as session,
                    session.get(
                        url,
                        timeout=aiohttp.ClientTimeout(total=30),
                        allow_redirects=False,
                    ) as response,
                ):
                    status = response.status
                    retry_server_error = status >= 500 and attempt + 1 < MAX_FETCH_ATTEMPTS
                    if retry_server_error:
                        await self._record_attempt(
                            url=url,
                            source="search_jsonld",
                            status="http_error",
                            http_status=status,
                            latency_ms=int((perf_counter() - attempt_started) * 1000),
                        )
                    elif status != 200:
                        await self._record_attempt(
                            url=url,
                            source="search_jsonld",
                            status="blocked" if status in (403, 429) else "http_error",
                            http_status=status,
                            latency_ms=int((perf_counter() - attempt_started) * 1000),
                        )
                        return []
                    else:
                        html = await _read_html(response)
                if retry_server_error:
                    delay = RETRY_BASE_DELAY_SECONDS * (2**attempt)
                    logger.warning(
                        "Yandex Market search temporary server error: "
                        f"status={status}, attempt={attempt + 1}/{MAX_FETCH_ATTEMPTS}; "
                        f"retrying in {delay:.1f}s"
                    )
                    await asyncio.sleep(delay)
                    continue
                results = parse_yandex_market_search_html(html, max_results)
                await self._record_attempt(
                    url=url,
                    source="search_jsonld",
                    status="ok" if results else ("blocked" if _looks_blocked(html.lower()) else "parse_error"),
                    http_status=status,
                    latency_ms=int((perf_counter() - attempt_started) * 1000),
                )
                return results
            except (aiohttp.ClientError, TimeoutError) as exc:
                latency_ms = int((perf_counter() - attempt_started) * 1000)
                await self._record_attempt(
                    url=url,
                    source="search_jsonld",
                    status="error",
                    http_status=status,
                    latency_ms=latency_ms,
                    error=exc,
                )
                if attempt + 1 < MAX_FETCH_ATTEMPTS:
                    delay = RETRY_BASE_DELAY_SECONDS * (2**attempt)
                    logger.warning(
                        "Yandex Market search temporary network error: "
                        f"{type(exc).__name__}, attempt={attempt + 1}/{MAX_FETCH_ATTEMPTS}; "
                        f"retrying in {delay:.1f}s"
                    )
                    await asyncio.sleep(delay)
                    continue
                return []
            except (ValueError, LookupError) as exc:
                await self._record_attempt(
                    url=url,
                    source="search_jsonld",
                    status="error",
                    http_status=status,
                    latency_ms=int((perf_counter() - attempt_started) * 1000),
                    error=exc,
                )
                return []
        return []


def _headers(url: str) -> dict[str, str]:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://market.yandex.ru/",
    }


def _json_ld_items(soup: BeautifulSoup) -> list[dict | list]:
    items = []
    for script in soup.select("script[type='application/ld+json']"):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items.append(payload)
    return items


def _first_product_json_ld(items: list[dict | list]) -> dict:
    for item in _walk_json(items):
        if isinstance(item, dict) and str(item.get("@type", "")).lower() == "product":
            return item
    return {}


def _walk_json(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_json(child)


def _json_value(payload, key: str):
    return payload.get(key) if isinstance(payload, dict) else None


def _meta(soup: BeautifulSoup, prop: str) -> str:
    node = soup.select_one(f"meta[property='{prop}']") or soup.select_one(f"meta[name='{prop}']")
    return str(node.get("content") or "").strip() if node else ""


def _h1(soup: BeautifulSoup) -> str:
    node = soup.select_one("h1")
    return node.get_text(" ", strip=True) if node else ""


def _clean_name(value: str | None) -> str:
    value = re.sub(r"\s+", " ", str(value or "")).strip()
    return re.sub(r"\s+[|:,-]\s+Яндекс Маркет.*$", "", value, flags=re.I)


def _price_from_offer(offer) -> int | None:
    if isinstance(offer, list):
        prices = [_price_from_offer(item) for item in offer]
        prices = [price for price in prices if price is not None]
        return min(prices) if prices else None
    if not isinstance(offer, dict):
        return None
    for key in ("price", "lowPrice", "highPrice"):
        value = offer.get(key)
        price = _int_price(value)
        if price:
            return price
    return None


def _extract_price(text: str) -> int | None:
    candidates = []
    for match in re.finditer(r"(\d[\d\s]{1,12})\s*(?:₽|руб)", text, flags=re.I):
        price = _int_price(match.group(1))
        if price and 10 <= price <= 50_000_000:
            candidates.append(price)
    return min(candidates) if candidates else None


def _int_price(value) -> int | None:
    raw = re.sub(r"[^\d]", "", str(value or ""))
    if not raw:
        return None
    price = int(raw)
    return price if price > 0 else None


def _availability_from_offer(offer, text: str, price: int | None) -> str:
    values = []
    if isinstance(offer, list):
        values = [str(item.get("availability", "")) for item in offer if isinstance(item, dict)]
    elif isinstance(offer, dict):
        values = [str(offer.get("availability", ""))]
    joined = " ".join(values).lower()
    if "outofstock" in joined or "soldout" in joined or "нет в продаже" in text:
        return "out_of_stock"
    if "instock" in joined:
        return "in_stock"
    if "outofstock" in joined or "soldout" in joined:
        return "out_of_stock"
    # A missing stock signal is not proof that the product is unavailable.
    return "unknown"


def _image_from_json(product: dict) -> str | None:
    image = _json_value(product, "image")
    if isinstance(image, list) and image:
        return str(image[0])
    if isinstance(image, str):
        return image
    return None


def _rating_from_json(product: dict) -> float | None:
    rating = _json_value(product, "aggregateRating")
    value = _json_value(rating, "ratingValue")
    try:
        parsed = float(str(value).replace(",", ".")) if value is not None else None
    except (TypeError, ValueError):
        return None
    return parsed if parsed is not None and 0 <= parsed <= 5 else None


def _reviews_count_from_json(product: dict) -> int | None:
    rating = _json_value(product, "aggregateRating")
    for key in ("reviewCount", "ratingCount"):
        raw = _json_value(rating, key)
        try:
            value = int(str(raw).replace(" ", "").replace("\u00a0", ""))
        except (TypeError, ValueError):
            continue
        if value >= 0:
            return value
    return None


def _reviews_from_json(product: dict, limit: int = 20) -> list[str]:
    """Extract only explicit review text; never synthesize review content."""
    raw_reviews = _json_value(product, "review")
    if isinstance(raw_reviews, dict):
        raw_reviews = [raw_reviews]
    if not isinstance(raw_reviews, list):
        return []
    reviews = []
    seen = set()
    for item in raw_reviews:
        if not isinstance(item, dict):
            continue
        body = item.get("reviewBody") or item.get("description")
        if not isinstance(body, str):
            continue
        body = re.sub(r"\s+", " ", body).strip()
        if body and body.casefold() not in seen:
            seen.add(body.casefold())
            reviews.append(body[:2000])
        if len(reviews) >= limit:
            break
    return reviews


def _seller_from_offer(offer) -> str | None:
    offers = offer if isinstance(offer, list) else [offer]
    for item in offers:
        if not isinstance(item, dict):
            continue
        seller = item.get("seller")
        if isinstance(seller, dict):
            name = seller.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
        elif isinstance(seller, str) and seller.strip():
            return seller.strip()
    return None


def _category_from_json(product: dict) -> str | None:
    value = _json_value(product, "category")
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list):
        parts = [str(part).strip() for part in value if str(part).strip()]
        return " / ".join(parts) or None
    return None


def _brand_from_json(product: dict) -> str | None:
    brand = _json_value(product, "brand")
    if isinstance(brand, dict):
        name = brand.get("name")
        return str(name).strip() if name else None
    if isinstance(brand, str):
        return brand.strip()
    return None


def _looks_blocked(text: str) -> bool:
    needles = (
        "captcha",
        "showcaptcha",
        "robot",
        "подтвердите, что запросы отправляли вы",
        "доступ ограничен",
    )
    return any(needle in text for needle in needles)
