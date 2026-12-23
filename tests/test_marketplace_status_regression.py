"""Preserve unknown availability consistently throughout marketplace and Telegram paths."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.parsers.router import search_all_marketplaces
from app.telegram_messages import availability_icon, format_product_list


@pytest.mark.asyncio
async def test_ozon_search_price_does_not_imply_stock():
    with patch(
        "app.parsers.router.search_ozon",
        AsyncMock(return_value=[{"name": "Item", "url": "https://ozon.ru/product/example-1/", "price": 100}]),
    ):
        result = await search_all_marketplaces("Item", exclude_marketplaces=("wildberries", "yandex_market"))
    assert result["ozon"][0].price == 100
    assert result["ozon"][0].availability == "unknown"


def test_telegram_status_and_html_escaping():
    product = SimpleNamespace(id=1, name="<item>", url="https://example.test/?q='x'")
    last = SimpleNamespace(price=100, availability_status="unknown")
    output = format_product_list([product], {1: last})
    assert availability_icon("unknown") == "❔"
    assert availability_icon("out_of_stock") == "❌"
    assert "❔" in output
    assert "❌" not in output
    assert "&lt;item&gt;" in output
    assert "&#x27;x&#x27;" in output
