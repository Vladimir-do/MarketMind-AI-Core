"""Regression tests for the browser boundary and aggregate request size."""

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from app.web.local_boundary import LocalWebBoundary


def _app():
    app = FastAPI()
    app.state.calls = 0

    @app.post("/change")
    async def change(request: Request):
        app.state.calls += 1
        return {"body": (await request.body()).decode()}

    @app.get("/status")
    async def status():
        return {"ok": True}

    app.add_middleware(LocalWebBoundary, max_body_bytes=32)
    return app


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["localhost.evil.test", "attacker.test", "127.0.0.1.evil.test", "localhost:99999"])
async def test_bad_host(host):
    app = _app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        response = await client.post("/change", headers={"Host": host}, content=b"test")
    assert response.status_code == 400
    assert app.state.calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.test"},
        {"Origin": "null"},
        {"Origin": "http://localhost:9000"},
        {"Origin": "https://localhost"},
        {"Origin": "http://127.0.0.1"},
        {"Referer": "https://evil.test/page"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Sec-Fetch-Site": "none"},
    ],
)
async def test_foreign_request_rejected_before_mutation(headers):
    app = _app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        response = await client.post("/change", headers=headers, content=b"test")
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers
    assert app.state.calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("base_url", ["http://localhost:18080", "http://127.0.0.1:8000", "http://[::1]:8080"])
async def test_same_origin_and_cli_supported(base_url):
    app = _app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url=base_url) as client:
        response = await client.post(
            "/change", headers={"Origin": base_url, "Sec-Fetch-Site": "same-origin"}, content=b"test"
        )
        assert response.status_code == 200
        assert response.json() == {"body": "test"}
        assert response.headers["X-Frame-Options"] == "DENY"
        assert (await client.post("/change", content=b"cli")).status_code == 200
        assert (await client.get("/status", headers={"Sec-Fetch-Site": "none"})).status_code == 200
    assert app.state.calls == 2


@pytest.mark.asyncio
async def test_preflight_not_authorized_and_duplicate_hosts_rejected():
    app = _app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        response = await client.options(
            "/change", headers={"Origin": "https://evil.test", "Access-Control-Request-Method": "POST"}
        )
        assert response.status_code == 403
        assert "access-control-allow-origin" not in response.headers
        response = await client.post("/change", headers=[("Host", "localhost"), ("Host", "evil.test")], content=b"x")
        assert response.status_code == 400
    assert app.state.calls == 0


@pytest.mark.asyncio
async def test_content_length_and_chunked_limits():
    app = _app()

    async def streamed():
        yield b"a" * 20
        yield b"b" * 20

    async def exact():
        yield b"a" * 16
        yield b"b" * 16

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        assert (await client.post("/change", content=b"x" * 33)).status_code == 413
        assert (await client.post("/change", content=streamed())).status_code == 413
        assert app.state.calls == 0
        response = await client.post("/change", content=exact())
        assert response.status_code == 200
        assert response.json()["body"] == "a" * 16 + "b" * 16
    assert app.state.calls == 1


@pytest.mark.asyncio
async def test_restore_refused_during_active_request_and_blocks_new_requests():
    import asyncio

    app = _app()
    operation_started = asyncio.Event()
    operation_done = asyncio.Event()
    restore_started = asyncio.Event()
    restore_done = asyncio.Event()

    @app.get("/operation")
    async def operation():
        operation_started.set()
        await operation_done.wait()
        return {"ok": True}

    @app.post("/system/backups/test.db/restore")
    async def restore():
        restore_started.set()
        await restore_done.wait()
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        active = asyncio.create_task(client.get("/operation"))
        await operation_started.wait()
        assert (await client.post("/system/backups/test.db/restore")).status_code == 409
        operation_done.set()
        await active
        restoring = asyncio.create_task(client.post("/system/backups/test.db/restore"))
        await restore_started.wait()
        assert (await client.get("/status")).status_code == 409
        restore_done.set()
        assert (await restoring).status_code == 200
        assert (await client.get("/status")).status_code == 200
