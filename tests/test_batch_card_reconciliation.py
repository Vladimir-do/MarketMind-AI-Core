"""Regression coverage for recovered batch budgets and lock ownership."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app import card_filler
from app import telegram_card_handlers as handlers


@pytest.mark.asyncio
async def test_batch_budget_progress_partial_failure(monkeypatch):
    message = SimpleNamespace(chat=SimpleNamespace(id=1), answer=AsyncMock())
    lock = asyncio.Lock()
    search = AsyncMock(return_value=[])
    monkeypatch.setattr(handlers, "_search_competitors_with_fallback", search)
    monkeypatch.setattr(card_filler, "build_ozon_card_draft", lambda task: SimpleNamespace(name=task))
    monkeypatch.setattr(card_filler, "build_ozon_card_search_query", lambda draft: draft.name)

    async def draft(task, **kwargs):
        if task == "source 2":
            raise RuntimeError("failed item")
        return SimpleNamespace(
            category_hint="cat", price=100, images=["image"], weight_g=1, width_mm=1, height_mm=1, depth_mm=1
        )

    monkeypatch.setattr(card_filler, "build_enhanced_ozon_card_draft", draft)
    export = Mock()
    monkeypatch.setattr(card_filler, "export_ozon_cards_batch_xlsx", export)
    monkeypatch.setattr(card_filler, "export_ozon_cards_batch_json", Mock())
    monkeypatch.setattr(card_filler, "format_ozon_batch_preview", Mock(return_value="preview"))
    await handlers.generate_ozon_batch_card_files(
        message,
        "\n".join(f"source {i}" for i in range(1, 7)),
        parser_lock=lock,
        bot=None,
        get_active_profile=lambda _: {},
        db=SimpleNamespace(),
    )
    assert not lock.locked()
    assert [c.kwargs["exclude_marketplaces"] for c in search.await_args_list] == [
        (),
        (),
        (),
        ("yandex_market",),
        ("yandex_market",),
        ("yandex_market",),
    ]
    items = export.call_args.args[0]
    assert [item.status for item in items] == ["ready", "error", "ready", "ready", "ready", "ready"]
    answers = [c.args[0] for c in message.answer.await_args_list]
    assert any("5/6" in answer for answer in answers)
    assert any("ошибок: 1" in answer for answer in answers)


@pytest.mark.asyncio
async def test_cap_rejects_before_work():
    message = SimpleNamespace(chat=SimpleNamespace(id=1), answer=AsyncMock())
    lock = asyncio.Lock()
    await handlers.generate_ozon_batch_card_files(
        message,
        "\n".join(f"source {i}" for i in range(31)),
        parser_lock=lock,
        bot=None,
        get_active_profile=lambda _: {},
        db=SimpleNamespace(),
    )
    assert not lock.locked()
    assert "30 товаров" in message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_initial_reply_failure_releases_lock():
    message = SimpleNamespace(chat=SimpleNamespace(id=1), answer=AsyncMock(side_effect=RuntimeError("offline")))
    lock = asyncio.Lock()
    with pytest.raises(RuntimeError, match="offline"):
        await handlers.generate_ozon_batch_card_files(
            message,
            "source 1",
            parser_lock=lock,
            bot=None,
            get_active_profile=lambda _: {},
            db=SimpleNamespace(),
        )
    assert not lock.locked()


@pytest.mark.asyncio
async def test_batch_card_url_does_not_add_product_to_monitoring_db(monkeypatch):
    source = "https://www.ozon.ru/product/example-123456789/"
    message = SimpleNamespace(chat=SimpleNamespace(id=1), answer=AsyncMock())
    lock = asyncio.Lock()
    db = SimpleNamespace(
        get_product_by_hash=AsyncMock(return_value=None),
        get_last_price=AsyncMock(),
    )
    parsed = SimpleNamespace(
        name="Капсулы для иммунитета",
        brand="Тест",
        category="БАДы",
        price=550,
        old_price=None,
        discount_pct=None,
        rating=4.8,
        reviews_count=12,
        availability="in_stock",
        image_url="https://img.example/item.jpg",
        url=source,
    )
    fetch = AsyncMock(return_value=parsed)
    wait_for_marketplace = AsyncMock()
    monkeypatch.setattr(handlers, "fetch_product_auto", fetch)
    monkeypatch.setattr(handlers, "_wait_marketplace_window", wait_for_marketplace)
    monkeypatch.setattr(handlers, "_search_competitors_with_fallback", AsyncMock(return_value=[]))
    monkeypatch.setattr(card_filler, "build_ozon_card_draft", lambda task: SimpleNamespace(name=task))
    monkeypatch.setattr(card_filler, "build_ozon_card_search_query", lambda draft: draft.name)
    tasks = []

    async def build(task, **kwargs):
        tasks.append(task)
        return SimpleNamespace(
            category_hint="БАДы",
            price=550,
            images=["image"],
            weight_g=1,
            width_mm=1,
            height_mm=1,
            depth_mm=1,
        )

    monkeypatch.setattr(card_filler, "build_enhanced_ozon_card_draft", build)
    monkeypatch.setattr(card_filler, "export_ozon_cards_batch_xlsx", Mock())
    monkeypatch.setattr(card_filler, "export_ozon_cards_batch_json", Mock())
    monkeypatch.setattr(card_filler, "format_ozon_batch_preview", Mock(return_value="preview"))

    await handlers.generate_ozon_batch_card_files(
        message, source, parser_lock=lock, bot=None, get_active_profile=lambda _: {}, db=db
    )

    fetch.assert_awaited_once_with(source)
    wait_for_marketplace.assert_awaited_once()
    assert wait_for_marketplace.await_args.args[0] == "ozon"
    db.get_product_by_hash.assert_awaited_once()
    db.get_last_price.assert_not_awaited()
    assert "Капсулы для иммунитета" in tasks[0]
    assert "550" in tasks[0]
    assert source in tasks[0]
