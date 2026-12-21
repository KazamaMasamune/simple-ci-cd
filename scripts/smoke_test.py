"""Verify the real application and mock receiver over HTTP."""
import json
import time
import urllib.request
import uuid

BASE = "http://127.0.0.1:8000"

def request(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as response:
        return json.load(response)


def main():
    for _ in range(30):
        try:
            request("/events")
            break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Relay failed to start")

    key = str(uuid.uuid4())
    event = request("/events", {"key": key, "payload": {"event": "smoke.test"}})
    for _ in range(30):
        result = next((e for e in request("/events") if e["id"] == event["id"]), None)
        if result and result["status"] == "delivered":
            assert result["attempts"] == 3, result
            history = [d for d in request("/deliveries") if d["event_id"] == event["id"]]
            assert [d["code"] for d in reversed(history)] == [503, 503, 200], history
            print("PASS: event recovered from two HTTP 503 failures")
            break
        if result and result["status"] == "failed":
            raise RuntimeError(str(result))
        time.sleep(1)
    else:
        raise RuntimeError("Delivery timeout")


if __name__ == "__main__":
    main()
