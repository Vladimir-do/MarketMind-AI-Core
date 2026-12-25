"""AI configuration must fail closed even with credentials present."""

from unittest.mock import AsyncMock, patch

import pytest

from app import ai_client
from app.ai_recommendation.providers import factory


@pytest.mark.asyncio
@pytest.mark.parametrize("flag", ["0", "", "false", "invalid"])
async def test_disabled_blocks_both_ai_paths(monkeypatch, flag):
    monkeypatch.setenv("AI_ENABLED", flag)
    monkeypatch.setenv("AI_PROVIDER", "grok")
    monkeypatch.setenv("GROK_API_KEY", "synthetic-key")
    with (
        patch.object(ai_client, "AI_PROVIDER", "grok"),
        patch.object(ai_client, "GROK_API_KEY", "synthetic-key"),
        patch.object(ai_client, "_ask_grok", new_callable=AsyncMock) as call,
        patch.object(factory, "create_provider") as create,
    ):
        assert not ai_client.ai_is_available()
        assert "AI_ENABLED" in await ai_client.ask_ai("private test prompt")
        provider = factory.create_configured_provider()
        assert not provider.is_available()
        response = await provider.complete("private test prompt")
        assert not response.ok
        assert response.error_type == "AI_DISABLED"
        call.assert_not_awaited()
        create.assert_not_called()


@pytest.mark.asyncio
async def test_explicit_opt_in_preserves_routing(monkeypatch):
    monkeypatch.setenv("AI_ENABLED", "1")
    monkeypatch.setenv("AI_PROVIDER", "grok")
    with (
        patch.object(ai_client, "AI_PROVIDER", "grok"),
        patch.object(ai_client, "GROK_API_KEY", "synthetic-key"),
        patch.object(ai_client, "_ask_grok", new_callable=AsyncMock, return_value="ok") as call,
        patch.object(factory, "create_provider") as create,
    ):
        assert ai_client.ai_is_available()
        assert await ai_client.ask_ai("test") == "ok"
        call.assert_awaited_once()
        assert factory.create_configured_provider() is create.return_value
        create.assert_called_once()
