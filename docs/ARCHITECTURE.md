# Architecture and walkthrough

## Request and live-delivery path

```mermaid
flowchart LR
  U[React fan client] -->|HTTP + Bearer JWT| A[FastAPI routes]
  U <-->|WebSocket| H[Bounded per-client queues]
  S[Ball simulator] --> C[Cricket rules]
  A --> C
  C -->|Atomic transaction| D[(SQLite WAL)]
  D -->|Commit then publish| H
  A --> D
  C -->|Batched queue| I[AI commentary & priority scheduler]
  I -->|Validated commentary| D
  I --> H
  A -->|Priority 0/1: Moderation & Q&A| I
```

A single simulator writes every 2.5 seconds by default. Each ball gets a monotonically increasing sequence, and ball storage, scoreboard update, completed-over prediction scoring and innings transitions are committed in one transaction. Only after commit is the ball published. A client never sees an uncommitted delivery.

## Reconnection
1. Client remembers the highest applied `seq`.
2. It reconnects to `/ws?matchId=demo&since=lastSeq`.
3. Server captures a high-water mark and registers a queue inside the same lock that serializes deliveries.
4. Server streams older rows in bounded pages up to the high-water mark.
5. New live messages accumulated in the queue are delivered in order afterwards.
6. React ignores duplicates and reconnects again if it sees a gap. The read-only REST replay endpoint is also available.
A slow client has a bounded 512-message queue; overflow closes that connection and allows a fresh replay from the last cursor. The producer does not wait on network writes.

## Prediction locking and scoring
- Innings and overs are **1-based**. The scorecard's cricket overs notation is separate (e.g. 2.3 = 15 legal balls).
- Before the first delivery of an over, that over is open. Once any delivery is recorded, even an illegal wide/no-ball, the over is locked and the next over is offered.
- The prediction key is match + demo cycle + innings + over + user. Uniqueness is enforced in the database.
- All runs (including extras) count for the over's bucket. A completed over scores 10 for exact; 3 for an adjacent bucket; 0 otherwise. A prediction for an unplayed or incomplete over is void if the innings ends.
- Leaderboard scores across demo cycles, and user history records the cycle.

## Grounding AI
- Cricket arithmetic and stats are derived only from committed state and delivery events.
- The AI adapter batches asynchronous commentary deliveries (`AI_BATCH_SIZE=6`, `AI_BATCH_WINDOW=15.0`s) into a single OpenAI-compatible request with three server-verified commentary variants per ball, accepting only valid zero-based indices (`0`, `1`, or `2`). Validated lines are stored and broadcast as `commentary` events without delaying `ball` delivery.
- A shared sliding-window rate limiter (`SharedRateLimiter`) enforces configurable RPM/RPD budgets (`AI_RPM_LIMIT`, `AI_RPD_LIMIT`) and reserves capacity (`AI_RESERVED_RPM`, `AI_RESERVED_RPD`) for interactive requests across three priority tiers: Chat Moderation (`0`) > Grounded Q&A (`1`) > Background Commentary/Summaries (`2`). Upstream `429` responses (including daily quota exhaustion) trigger non-blocking background cooldowns.
- Q&A passes a dictionary of verified answers to the LLM and accepts only a supported fact key or UNKNOWN. The returned answer is the server's exact fact string. No free-form numbers from the model are trusted.
- Innings summary: three facts computed from the completed innings, optionally ranked by the LLM.
- Chat: local lexical guard plus provider moderation when enabled. Invalid/unavailable provider verdicts fail closed with HTTP 503. Abuse returns 422.
- When no API key is configured, commentary, Q&A and summary use deterministic verified templates; moderation uses the local guard only. This is explicitly shown as demo mode. Provider outages fall back to factual commentary/Q&A; chat moderation fails closed.

## What breaks first at 100,000 fans?
A single worker's socket queue count, outbound bandwidth, memory, connection limits and SQLite read/write contention become bottlenecks. Production scaling would require:
- PostgreSQL for shared durable data and transactional constraints.
- A single elected simulation writer (distributed lock / dedicated job), a transactional outbox and Redis Streams or Kafka for recovery, plus Redis pub/sub for low-latency notifications.
- Multiple stateless WebSocket gateways with shared cursor replay, heartbeat, load balancer support, origin/rate limits, metrics and backpressure.
- AI job queue with concurrency limits, model quotas and caching; rate-limit Q&A by user/IP.
- Partition/compact old delivery payloads while keeping an archival replay source.
These multi-instance changes are a design plan, not features claimed implemented in the single-instance project.

## Security and deployment boundaries
JWT uses HS256 and expiration, with user roles re-read from storage. Passwords use salted scrypt. Signup cannot elevate its role. Admin configuration is environment-only (`seed_admin()` syncs rotated passwords on restart). A production host should enforce TLS, secure secrets, backups, login throttling, Q&A quotas, observability and a content moderation policy. Browser authentication is stored locally for the demo; for a hardened web product consider secure HttpOnly cookie sessions alongside the required Bearer-token API.

See also: [Backend Engineering Guide](BACKEND.md) · [Frontend Engineering Guide](FRONTEND.md) · [Docker & Deployment Guide](DEPLOYMENT.md)
