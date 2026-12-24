"""Historical health routes restored without enabling cross-origin access."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.web.app import create_app


@pytest.mark.asyncio
async def test_health_and_readiness():
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/ready")).status_code == 503
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        try:
            app.state.db = SimpleNamespace(_engine=engine)
            assert (await client.get("/ready")).json() == {"status": "ready", "database": "ok"}
        finally:
            await engine.dispose()
        app.state.db = SimpleNamespace(_engine=SimpleNamespace(connect=Mock(side_effect=RuntimeError("secret"))))
        response = await client.get("/ready")
        assert response.status_code == 503
        assert "secret" not in response.text
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/health", headers={"Origin": "https://attacker.invalid"})).status_code == 403


@pytest.mark.asyncio
async def test_lifespan_disposes_replacement_database():
    initial = SimpleNamespace(init=AsyncMock(), _engine=SimpleNamespace(dispose=AsyncMock()))
    replacement = SimpleNamespace(_engine=SimpleNamespace(dispose=AsyncMock()))
    with patch("app.database.Database", return_value=initial):
        app = create_app()
        async with app.router.lifespan_context(app):
            # The restored database replaces the old, already disposed engine.
            await initial._engine.dispose()
            app.state.db = replacement
    initial._engine.dispose.assert_awaited_once()
    replacement._engine.dispose.assert_awaited_once()
    assert not hasattr(app.state, "db")
