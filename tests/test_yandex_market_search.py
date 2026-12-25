import json
import unittest

from app.parsers.yandex_market import YandexMarketParser, parse_yandex_market_search_html


class YandexMarketSearchTests(unittest.TestCase):
    def _html(self):
        payload = {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": 1,
                    "item": {
                        "@type": "Product",
                        "name": "Наушники Baseus One",
                        "url": "https://market.yandex.ru/card/baseus-one/111",
                        "image": "https://img.example/one.jpg",
                        "brand": {"@type": "Brand", "name": "Baseus"},
                        "offers": {"@type": "Offer", "price": 2100, "availability": "https://schema.org/InStock"},
                        "aggregateRating": {"@type": "AggregateRating", "ratingValue": 4.8, "reviewCount": 25},
                    },
                },
                {
                    "@type": "ListItem",
                    "position": 2,
                    "item": {
                        "@type": "Product",
                        "name": "Наушники Baseus Two",
                        "url": "https://market.yandex.ru/card/baseus-two/222",
                        "image": "https://img.example/two.jpg",
                        "offers": {"@type": "Offer", "price": 3200},
                    },
                },
            ],
        }
        # Search pages may repeat each Product node outside ItemList; duplicates must collapse.
        repeated = payload["itemListElement"][0]["item"]
        return '<html><script type="application/ld+json">' + json.dumps([payload, repeated]) + "</script></html>"

    def test_search_returns_real_individual_product_urls_and_prices(self):
        products = parse_yandex_market_search_html(self._html(), max_results=5)
        self.assertEqual(len(products), 2)
        self.assertEqual(products[0].url, "https://market.yandex.ru/card/baseus-one/111")
        self.assertEqual(products[0].price, 2100)
        self.assertEqual(products[0].rating, 4.8)
        self.assertEqual(products[0].reviews_count, 25)
        self.assertEqual(products[1].url, "https://market.yandex.ru/card/baseus-two/222")
        self.assertEqual(products[1].price, 3200)

    def test_search_respects_limit_and_rejects_search_page_urls(self):
        html = self._html().replace(
            "https://market.yandex.ru/card/baseus-two/222",
            "https://market.yandex.ru/search?text=wrong",
        )
        products = parse_yandex_market_search_html(html, max_results=1)
        self.assertEqual(len(products), 1)
        self.assertNotIn("/search", products[0].url)

    def test_parser_exposes_search(self):
        self.assertTrue(callable(YandexMarketParser().search))


def test_search_rejects_host_lookalike_credentials_and_nonproduct_pages():
    nodes = [
        {"@type": "Product", "name": "item", "url": url}
        for url in [
            "https://market.yandex.ru.evil.invalid/card/item/1",
            "https://user:pass@market.yandex.ru/card/item/2",
            "https://market.yandex.ru/search?text=item",
            "https://market.yandex.ru/category/item",
            "/card/item/3",
            "/card/item/3?utm_source=duplicate",
        ]
    ]
    results = parse_yandex_market_search_html('<script type="application/ld+json">' + json.dumps(nodes) + "</script>")
    assert [x.url for x in results] == ["https://market.yandex.ru/card/item/3"]
    assert results[0].availability == "unknown"


def test_search_fetches_individual_offers_and_disallows_redirects():
    import asyncio
    from unittest.mock import AsyncMock, MagicMock, patch

    async def chunks(_size):
        yield YandexMarketSearchTests()._html().encode()

    async def run():
        response = MagicMock(status=200, charset="utf-8")
        response.content.iter_chunked.side_effect = chunks
        response.__aenter__ = AsyncMock(return_value=response)
        response.__aexit__ = AsyncMock(return_value=False)
        session = MagicMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=False)
        session.get.return_value = response
        recorder = AsyncMock()
        with patch("app.parsers.yandex_market.aiohttp.ClientSession", return_value=session):
            results = await YandexMarketParser(recorder).search("test", max_results=2)
        assert [x.url for x in results] == [
            "https://market.yandex.ru/card/baseus-one/111",
            "https://market.yandex.ru/card/baseus-two/222",
        ]
        assert session.get.call_args.kwargs["allow_redirects"] is False
        assert recorder.await_args.kwargs["status"] == "ok"

    asyncio.run(run())


def test_product_fetch_disallows_redirects_to_untrusted_hosts():
    import asyncio
    from unittest.mock import AsyncMock, MagicMock, patch

    async def run():
        response = MagicMock(status=302)
        response.text = AsyncMock(return_value="")
        response.__aenter__ = AsyncMock(return_value=response)
        response.__aexit__ = AsyncMock(return_value=False)
        session = MagicMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=False)
        session.get.return_value = response
        with patch("app.parsers.yandex_market.aiohttp.ClientSession", return_value=session):
            result = await YandexMarketParser().fetch_product("https://market.yandex.ru/card/example/123")
        assert result is None
        assert session.get.call_args.kwargs["allow_redirects"] is False

    asyncio.run(run())


def test_search_retries_transient_server_errors():
    import asyncio
    from unittest.mock import AsyncMock, MagicMock, patch

    async def chunks(body):
        yield body

    def response(status, body=None):
        item = MagicMock(status=status, charset="utf-8")
        item.__aenter__ = AsyncMock(return_value=item)
        item.__aexit__ = AsyncMock(return_value=False)
        if body is not None:
            item.content.iter_chunked.side_effect = lambda _size: chunks(body)
        return item

    async def run():
        first = response(503)
        second = response(200, YandexMarketSearchTests()._html().encode())
        session = MagicMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=False)
        session.get.side_effect = [first, second]
        recorder = AsyncMock()
        with (
            patch("app.parsers.yandex_market.aiohttp.ClientSession", return_value=session),
            patch("app.parsers.yandex_market.asyncio.sleep", new_callable=AsyncMock) as sleep,
        ):
            results = await YandexMarketParser(recorder).search("test", max_results=2)

        assert len(results) == 2
        assert session.get.call_count == 2
        sleep.assert_awaited_once()
        assert [call.kwargs["status"] for call in recorder.await_args_list] == ["http_error", "ok"]

    asyncio.run(run())


def test_product_fetch_rejects_untrusted_url_without_network():
    import asyncio
    from unittest.mock import patch

    with patch("app.parsers.yandex_market.aiohttp.ClientSession") as session:
        for url in (
            "http://127.0.0.1/test",
            "https://market.yandex.ru.evil.invalid/card/item/1",
            "https://user:pass@market.yandex.ru/card/item/1",
        ):
            assert asyncio.run(YandexMarketParser().fetch_product(url)) is None
        session.assert_not_called()


def test_product_fetch_rejects_oversized_response():
    import asyncio
    from unittest.mock import AsyncMock, MagicMock, patch

    async def chunks(size):
        yield b"x" * 17

    response = MagicMock(status=200, charset="utf-8")
    response.content.iter_chunked.side_effect = chunks
    response.__aenter__ = AsyncMock(return_value=response)
    response.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)
    session.get.return_value = response
    with (
        patch("app.parsers.yandex_market.aiohttp.ClientSession", return_value=session),
        patch("app.parsers.yandex_market.MAX_SEARCH_HTML_BYTES", 16),
    ):
        assert asyncio.run(YandexMarketParser().fetch_product("https://market.yandex.ru/card/item/1")) is None
