"""Local mock receiver: fail twice, then accept each event."""
from fastapi import FastAPI, Header, HTTPException

app = FastAPI(title="Relay demo receiver")
attempts = {}
accepted = set()

@app.post("/webhook")
def receive(payload: dict, idempotency_key: str = Header(...)):
    if idempotency_key in accepted:
        return {"status": "already accepted"}
    count = attempts.get(idempotency_key, 0) + 1
    attempts[idempotency_key] = count
    if count <= 2:
        raise HTTPException(503, "Simulated temporary outage")
    accepted.add(idempotency_key)
    return {"status": "accepted"}
