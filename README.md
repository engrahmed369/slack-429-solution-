# slack-429-solution

A Python reference architecture for replacing fragile Slack polling scripts with an event-driven, rate-limit-safe worker queue.

## The Problem

Teams often build small Python background scripts over time to connect Slack channels and DMs to external APIs (field-service CRMs, photo storage, supplier portals, and cloud drives). When multiple helpers share one Slack bot token and poll `conversations.history` in tight loops—especially on hosts that pause when idle—every wake-up triggers `HTTP 429 Too Many Requests` bursts, missed messages, and duplicate retries.

## Structure

- `legacy_helpers/`: Baseline polling scripts showing the common failure modes (hardcoded tokens, missing timeouts, silent exceptions, and shared-token 429 bursts).
- `src/` (next commits): Event-driven Slack webhook verification, per-channel Redis queue, idempotency keys, `Retry-After` backoff, and staggered outage catch-up.
