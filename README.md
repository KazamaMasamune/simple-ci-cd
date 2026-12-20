# Relay — Reliable Webhook Delivery Engine

A local Python backend project demonstrating durable event storage, asynchronous HTTP delivery, bounded retries and idempotent event submission. No AWS, credentials or paid APIs required.

## Run locally

Requires Python 3.11+.

```sh
git clone https://github.com/KazamaMasamune/simple-ci-cd.git
cd simple-ci-cd
git switch relay-webhook-engine
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn mock_service:app --port 8001
```

In a second terminal, activate the same environment and run:

```sh
uvicorn app:app --port 8000
```

Open http://127.0.0.1:8000. Click **Queue event**. The local mock receiver returns HTTP 503 twice and then HTTP 200. The dashboard displays the automatic retry history. Swagger: http://127.0.0.1:8000/docs.

## Architecture

```mermaid
flowchart LR
    A[Dashboard / API client] --> B[FastAPI]
    B --> C[(SQLite event queue)]
    C --> D[Async delivery worker]
    D --> E[Local mock receiver]
    D --> C
```

- POST /events: queue a payload with an idempotency key; conflicting reuse returns 409.
- GET /events: latest event states.
- GET /deliveries: latest attempt history.
- Retries: network errors, 408, 429 and 5xx; maximum three attempts with exponential delay.
- Other HTTP errors fail immediately. In-flight work is recovered on process restart.
- Fixed loopback receiver prevents accepting arbitrary network destinations.

## Tests

```sh
python -m pytest -q
```

Tests use temporary SQLite databases and mocked HTTP responses. CI runs on pushes and pull requests.

## Docker (optional, Linux host networking)

```sh
docker build -t relay .
docker run --rm --network host relay
```

Run the mock receiver on the host first. On macOS, use the two-terminal setup above unless Docker host networking is explicitly supported and enabled.

## Scope and limitations

Educational local-only prototype, not production infrastructure. One worker/process only. At-least-once delivery: a crash between HTTP delivery and persistence can cause redelivery; receivers must deduplicate by the event ID. The mock receiver's deduplication is in memory and resets on restart. No authentication, distributed locking, TLS, or production data. Dashboard counters describe the latest 100 records. No external company systems or code are used.
