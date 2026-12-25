"""Security regression tests for Ozon browser navigation boundaries."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.parsers.ozon import _guard_ozon_navigation


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/",
        "http://[::1]:8000/",
        "http://localhost:8000/",
        "https://ozon.ru.evil.invalid/product/1",
        "https://evil.invalid/redirect",
    ],
)
async def test_off_domain_navigation_is_aborted(url):
    request = SimpleNamespace(url=url, is_navigation_request=lambda: True)
    route = SimpleNamespace(request=request, abort=AsyncMock(), continue_=AsyncMock())

    await _guard_ozon_navigation(route)

    route.abort.assert_awaited_once()
    route.continue_.assert_not_awaited()


@pytest.mark.asyncio
async def test_trusted_ozon_navigation_is_allowed():
    request = SimpleNamespace(
        url="https://www.ozon.ru/product/example-123456789/",
        is_navigation_request=lambda: True,
    )
    route = SimpleNamespace(request=request, abort=AsyncMock(), continue_=AsyncMock())

    await _guard_ozon_navigation(route)

    route.continue_.assert_awaited_once()
    route.abort.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_navigation_resource_is_not_treated_as_redirect():
    request = SimpleNamespace(url="https://cdn.example/image.jpg", is_navigation_request=lambda: False)
    route = SimpleNamespace(request=request, abort=AsyncMock(), continue_=AsyncMock())

    await _guard_ozon_navigation(route)

    route.continue_.assert_awaited_once()
    route.abort.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/admin",
        "http://[::1]:8000/",
        "http://localhost:8000/",
        "http://2130706433:8000/",
        "http://0x7f000001:8000/",
        "http://0177.0.0.1:8000/",
    ],
)
async def test_private_literal_subresource_is_aborted(url):
    request = SimpleNamespace(url=url, is_navigation_request=lambda: False)
    route = SimpleNamespace(request=request, abort=AsyncMock(), continue_=AsyncMock())

    await _guard_ozon_navigation(route)

    route.abort.assert_awaited_once()
    route.continue_.assert_not_awaited()
