"""Relay: local, durable webhook delivery demo."""
import asyncio
import json
import logging
import os
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
DB = os.getenv("RELAY_DB", "relay.db")
TARGET = "http://127.0.0.1:8001/webhook"
MAX_ATTEMPTS = 3

@contextmanager
def connection():
    db = sqlite3.connect(DB, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()

def initialize():
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY, event_key TEXT UNIQUE NOT NULL,
            payload TEXT NOT NULL, status TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS deliveries (
            id INTEGER PRIMARY KEY, event_id TEXT NOT NULL,
            attempt INTEGER NOT NULL, code INTEGER, detail TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        """)
        # Single worker: recover an interrupted attempt on restart.
        db.execute("UPDATE events SET status='pending' WHERE status='sending'")

def enqueue(key, payload):
    encoded = json.dumps(payload, sort_keys=True)
    with connection() as db:
        db.execute("INSERT OR IGNORE INTO events VALUES (?, ?, ?, 'pending', 0, ?)",
                   (str(uuid.uuid4()), key, encoded, time.time()))
        row = db.execute("SELECT * FROM events WHERE event_key=?", (key,)).fetchone()
        if row["payload"] != encoded:
            raise ValueError("Idempotency key already used for another payload")
        return dict(row)

def claim():
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM events WHERE status='pending' AND next_attempt<=? ORDER BY next_attempt LIMIT 1",
                         (time.time(),)).fetchone()
        if row:
            db.execute("UPDATE events SET status='sending' WHERE id=?", (row["id"],))
            return dict(row)
        return None

async def deliver(client):
    event = claim()
    if not event:
        return False
    attempt = event["attempts"] + 1
    code = None
    try:
        response = await client.post(TARGET, json=json.loads(event["payload"]),
                                     headers={"Idempotency-Key": event["id"]})
        code = response.status_code
        detail = f"HTTP {code}"
    except httpx.RequestError as exc:
        detail = type(exc).__name__
    success = code is not None and 200 <= code < 300
    retryable = code is None or code in (408, 429) or code >= 500
    status = "delivered" if success else (
        "pending" if retryable and attempt < MAX_ATTEMPTS else "failed")
    with connection() as db:
        db.execute("INSERT INTO deliveries(event_id,attempt,code,detail,created_at) VALUES(?,?,?,?,?)",
                   (event["id"], attempt, code, detail, time.time()))
        db.execute("UPDATE events SET status=?, attempts=?, next_attempt=? WHERE id=?",
                   (status, attempt, time.time() + 2 ** attempt, event["id"]))
    logging.info("event=%s attempt=%s status=%s", event["id"], attempt, status)
    return True

async def worker():
    async with httpx.AsyncClient(timeout=3, follow_redirects=False) as client:
        while True:
            try:
                if not await deliver(client):
                    await asyncio.sleep(0.5)
            except Exception:
                logging.exception("Worker error; restarting pending work")
                initialize()
                await asyncio.sleep(1)

@asynccontextmanager
async def lifespan(app):
    initialize()
    task = asyncio.create_task(worker())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

app = FastAPI(title="Relay", lifespan=lifespan)

class Event(BaseModel):
    key: str = Field(min_length=1, max_length=100)
    payload: dict

@app.get("/")
def dashboard():
    return FileResponse(Path(__file__).parent / "static" / "index.html")

@app.post("/events", status_code=202)
def submit(event: Event):
    try:
        return enqueue(event.key, event.payload)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc

@app.get("/events")
def events():
    with connection() as db:
        return [dict(r) for r in db.execute("SELECT * FROM events ORDER BY rowid DESC LIMIT 100")]

@app.get("/deliveries")
def deliveries():
    with connection() as db:
        return [dict(r) for r in db.execute("SELECT * FROM deliveries ORDER BY id DESC LIMIT 100")]
