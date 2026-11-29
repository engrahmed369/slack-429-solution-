"""Slack Events API signature verification and authorized DM order parser."""
import hashlib
import hmac
import time


def verify_slack_signature(
    signing_secret: str,
    timestamp: str,
    raw_body: bytes,
    signature: str,
    now: float | None = None,
    max_age_seconds: int = 300,
) -> bool:
    if not timestamp or not signature or not signature.startswith("v0="):
        return False
    try:
        req_ts = int(timestamp)
    except ValueError:
        return False

    current = int(now if now is not None else time.time())
    if abs(current - req_ts) > max_age_seconds:
        return False

    basestring = f"v0:{timestamp}:".encode("utf-8") + raw_body
    digest = hmac.new(signing_secret.encode("utf-8"), basestring, hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"v0={digest}", signature)


def parse_dm_order_approval(
    user_id: str,
    text: str,
    approved_managers: frozenset[str],
) -> dict | None:
    if user_id not in approved_managers:
        return None
    cleaned = text.strip()
    if not cleaned.upper().startswith("APPROVE ORDER "):
        return None
    order_ref = cleaned[len("APPROVE ORDER "):].strip()
    if not order_ref:
        return None
    return {"approved_by": user_id, "order_ref": order_ref}
