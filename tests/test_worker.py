import hashlib
import hmac
import unittest

from src.config import Settings
from src.redis_store import RedisIdempotencyStore
from src.queue_worker import (
    ChannelQueueWorker,
    IdempotencyStore,
    JobEvent,
    RateLimitError,
    staggered_catchup,
)
from src.slack_dm_orders import parse_dm_order_approval, verify_slack_signature


class TestSlack429Solution(unittest.TestCase):
    def test_config_fails_fast_when_secrets_missing(self):
        with self.assertRaises(RuntimeError):
            Settings.from_env({})

    def test_dedupe_prevents_duplicate_events(self):
        handled = []
        worker = ChannelQueueWorker(IdempotencyStore(), handler=handled.append)
        evt = JobEvent("C_JOB1", "1700000.001", "supplier_order", {"sku": "PART-12"})

        self.assertTrue(worker.enqueue(evt))
        self.assertFalse(worker.enqueue(evt))
        self.assertEqual(worker.process_channel("C_JOB1"), 1)
        self.assertEqual(len(handled), 1)

    def test_429_exponential_backoff_and_retry_after(self):
        attempts = {"count": 0}
        sleeps = []

        def flaky_handler(evt: JobEvent):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise RateLimitError(retry_after=2.5)
            if attempts["count"] == 2:
                raise RateLimitError(retry_after=None)

        worker = ChannelQueueWorker(
            IdempotencyStore(),
            handler=flaky_handler,
            sleep_fn=sleeps.append,
            max_retries=3,
        )
        worker.enqueue(JobEvent("C_JOB2", "1700000.002", "photo_sync", {}))
        worker.process_channel("C_JOB2")

        self.assertEqual(attempts["count"], 3)
        self.assertEqual(sleeps, [2.5, 2.0])

    def test_staggered_catchup_adds_delay_between_channels(self):
        sleeps = []
        worker = ChannelQueueWorker(IdempotencyStore(), handler=lambda e: None)
        channels = ["C1", "C2", "C3"]

        def fake_fetch(ch: str) -> list[JobEvent]:
            return [JobEvent(ch, "100.1", "closeout", {})]

        count = staggered_catchup(
            channels,
            fetch_missed=fake_fetch,
            worker=worker,
            sleep_fn=sleeps.append,
            min_delay=0.5,
            max_delay=0.5,
        )
        self.assertEqual(count, 3)
        self.assertEqual(sleeps, [0.5, 0.5])

    def test_slack_signature_and_dm_approval(self):
        secret = "test_signing_secret"
        ts = "1700000000"
        body = b'{"type":"event_callback"}'
        digest = hmac.new(secret.encode(), f"v0:{ts}:".encode() + body, hashlib.sha256).hexdigest()

        self.assertTrue(verify_slack_signature(secret, ts, body, f"v0={digest}", now=1700000010))
        self.assertFalse(verify_slack_signature(secret, ts, body, "v0=bad", now=1700000010))

        managers = frozenset({"U_MGR1"})
        self.assertEqual(
            parse_dm_order_approval("U_MGR1", "approve order PO-4419", managers),
            {"approved_by": "U_MGR1", "order_ref": "PO-4419"},
        )
        self.assertIsNone(parse_dm_order_approval("U_TECH9", "approve order PO-4419", managers))

    def test_redis_idempotency_store_uses_nx_and_ttl(self):
        class FakeRedis:
            def __init__(self):
                self.keys = {}

            def set(self, name, value, nx=False, ex=None):
                if nx and name in self.keys:
                    return None
                self.keys[name] = (value, ex)
                return True

        store = RedisIdempotencyStore(FakeRedis(), ttl_seconds=3600)
        self.assertTrue(store.claim("evt:C1:100.1:order"))
        self.assertFalse(store.claim("evt:C1:100.1:order"))


if __name__ == "__main__":
    unittest.main()
