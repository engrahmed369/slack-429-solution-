"""FastAPI webhook receiver for Slack Events API."""
import json
import logging
from fastapi import FastAPI, Header, HTTPException, Request

from src.config import Settings
from src.queue_worker import ChannelQueueWorker, IdempotencyStore, JobEvent
from src.slack_dm_orders import parse_dm_order_approval, verify_slack_signature

logger = logging.getLogger("slack_429_solution.app")


def create_app(settings: Settings, worker: ChannelQueueWorker) -> FastAPI:
    app = FastAPI(title="slack-429-solution", version="1.0.0")

    @app.get("/healthz")
    def healthcheck() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/slack/events")
    async def slack_events(
        request: Request,
        x_slack_request_timestamp: str = Header(default=""),
        x_slack_signature: str = Header(default=""),
    ) -> dict[str, str]:
        raw_body = await request.body()
        if not verify_slack_signature(
            signing_secret=settings.slack_signing_secret,
            timestamp=x_slack_request_timestamp,
            raw_body=raw_body,
            signature=x_slack_signature,
        ):
            raise HTTPException(status_code=401, detail="Invalid Slack signature")

        payload = json.loads(raw_body.decode("utf-8"))
        if payload.get("type") == "url_verification":
            return {"challenge": str(payload.get("challenge", ""))}

        event = payload.get("event") or {}
        channel_id = str(event.get("channel", "")).strip()
        event_ts = str(event.get("ts", "")).strip()
        event_type = str(event.get("type", "message")).strip()
        if not channel_id or not event_ts:
            return {"status": "ignored"}

        if event.get("channel_type") == "im":
            approval = parse_dm_order_approval(
                user_id=str(event.get("user", "")),
                text=str(event.get("text", "")),
                approved_managers=settings.approved_manager_ids,
            )
            if approval is not None:
                event_type = "dm_order_approval"
                event = {**event, **approval}

        job = JobEvent(
            channel_id=channel_id,
            event_ts=event_ts,
            event_type=event_type,
            payload=event,
        )
        enqueued = worker.enqueue(job)
        return {"status": "queued" if enqueued else "duplicate"}

    return app


def build_default_app() -> FastAPI:
    settings = Settings.from_env()
    worker = ChannelQueueWorker(
        dedupe=IdempotencyStore(),
        handler=lambda evt: logger.info("Processed %s", evt.idempotency_key),
    )
    return create_app(settings, worker)
