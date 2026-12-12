# slack-429-solution

A Python reference architecture for replacing fragile Slack polling scripts with an event-driven, rate-limit-safe worker queue.

## Why Slack 429 Bursts Happen

Small teams often accumulate Python background scripts to sync Slack channels and DMs with external APIs (field-service CRMs, photo storage, supplier portals, and cloud drives). When multiple helpers share one Slack bot token and poll `conversations.history` in tight loops—especially on hosts that pause when idle—every wake-up produces `HTTP 429 Too Many Requests` bursts, missed events, and duplicate retries.

## Architecture

1. **Ingress (`src/app.py` + `src/slack_dm_orders.py`):** Receives Slack Events API webhooks, verifies `X-Slack-Signature` using HMAC-SHA256 with a 5-minute replay window, and checks manager allowlists for DM order approvals.
2. **Queue and Backoff (`src/queue_worker.py` + `src/redis_store.py`):** Partitions events by `channel_id` for per-conversation FIFO order, claims `(channel_id, event_ts, event_type)` atomically via Redis `SET NX EX`, backs off using `Retry-After` on `429` responses, and replays outages with staggered channel delays.
3. **Operations (`deploy/slack-worker.service`):** Runs as a non-root user under `systemd` with `Restart=always` and secrets loaded from a `chmod 600 .env` file.

## Repository Layout

- `legacy_helpers/`: 11 simulated polling scripts illustrating the baseline failure modes.
- `src/config.py`: Fail-fast environment variable loader.
- `src/app.py`: FastAPI webhook receiver (`/slack/events` and `/healthz`).
- `src/queue_worker.py`: Per-channel FIFO queue, exponential backoff, and staggered catch-up.
- `src/redis_store.py`: Atomic Redis `SET NX EX` deduplication store.
- `src/slack_dm_orders.py`: Slack HMAC-SHA256 signature verification and DM approval parser.
- `deploy/slack-worker.service`: `systemd` unit file for always-on Ubuntu hosting.
- `tests/test_worker.py`: Unit tests covering config validation, dedupe, 429 backoff, catch-up jitter, and Slack verification.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
```

Run the unit test suite (standard library only, no external services required):

```bash
python3 -m unittest discover -s tests -v
```

Run the FastAPI webhook receiver locally:

```bash
uvicorn src.app:build_default_app --factory --host 127.0.0.1 --port 8000
```

## License

MIT License. Copyright (c) 2026 Shahzad Ahmed | 369 AI Ventures LLC (https://369aiventures.com).
