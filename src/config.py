"""Fail-fast environment configuration loader."""
from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    slack_bot_token: str
    slack_signing_secret: str
    redis_url: str
    approved_manager_ids: frozenset[str]
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        source = env if env is not None else os.environ
        token = source.get("SLACK_BOT_TOKEN", "").strip()
        secret = source.get("SLACK_SIGNING_SECRET", "").strip()
        if not token or not secret:
            raise RuntimeError("Missing required SLACK_BOT_TOKEN or SLACK_SIGNING_SECRET")

        managers_raw = source.get("APPROVED_MANAGER_IDS", "")
        managers = frozenset(m.strip() for m in managers_raw.split(",") if m.strip())
        return cls(
            slack_bot_token=token,
            slack_signing_secret=secret,
            redis_url=source.get("REDIS_URL", "redis://127.0.0.1:6379/0"),
            approved_manager_ids=managers,
            log_level=source.get("LOG_LEVEL", "INFO"),
        )
