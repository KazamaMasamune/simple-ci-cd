import asyncio
import sqlite3
import httpx
import pytest
import app

@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DB", str(tmp_path / "test.db"))
    app.initialize()

def test_idempotency():
    first = app.enqueue("order-1", {"amount": 10})
    assert app.enqueue("order-1", {"amount": 10})["id"] == first["id"]
    with pytest.raises(ValueError):
        app.enqueue("order-1", {"amount": 20})

def test_retry_then_success():
    event = app.enqueue("order-2", {"event": "order.created"})
    codes = iter([503, 503, 200])
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda request: httpx.Response(next(codes)))) as client:
            for _ in range(3):
                assert await app.deliver(client)
                with app.connection() as db:
                    db.execute("UPDATE events SET next_attempt=0")
    asyncio.run(run())
    with app.connection() as db:
        row = db.execute("SELECT * FROM events WHERE id=?", (event["id"],)).fetchone()
        assert row["status"] == "delivered"
        assert row["attempts"] == 3
        assert db.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0] == 3

def test_permanent_failure():
    app.enqueue("bad", {})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda request: httpx.Response(400))) as client:
            await app.deliver(client)
    asyncio.run(run())
    assert app.events()[0]["status"] == "failed"

def test_restart_recovery():
    app.enqueue("recover", {})
    assert app.claim()["status"] == "pending"
    app.initialize()
    assert app.events()[0]["status"] == "pending"
