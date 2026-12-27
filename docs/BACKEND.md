# Backend Engineering Guide

The backend is a modular FastAPI + SQLite (WAL) application under `backend/app/`, designed around a single asyncio writer lock (`service.lock`), transactional persistence before broadcast, and non-blocking AI enrichment.

## Module Breakdown

| File | Responsibility |
|---|---|
| [config.py](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/backend/app/config.py) | Loads `.env` from project root/backend, normalizes bounds (`BALL_INTERVAL`, `OVERS`, `AI_RPM_LIMIT`, `AI_RESERVED_RPM`, `AI_RPD_LIMIT`, `AI_RESERVED_RPD`, `AI_BATCH_SIZE`, `AI_BATCH_WINDOW`), and resolves `DB_PATH` and `FRONTEND_DIST`. |
| [db.py](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/backend/app/db.py) | Initializes WAL mode, schema tables, indexes, auto-generated `jwt_secret`, and per-connection pragmas (`foreign_keys=ON`, `busy_timeout=10000`, `synchronous=NORMAL`). |
| [auth.py](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/backend/app/auth.py) | Salted `scrypt` password hashing (`n=2**14, r=8, p=1, dklen=64`), constant-time `hmac.compare_digest` verification, HS256 JWT issuance/decoding (`exp=86400`), `fan`/`admin` dependencies, and `seed_admin()` password sync on restart. |
| [cricket.py](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/backend/app/cricket.py) | Pure deterministic cricket state machine: two teams (`BLR`, `MUM`), 1-based innings/overs, legal vs illegal balls (`WD`, `NB`), strike rotation, 10-wicket/overs/chase termination, cycle rollover with strictly increasing `seq`, and prediction bucket scoring (`10`/`3`/`0`). |
| [service.py](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/backend/app/service.py) | Bounded per-client `Hub` (`Queue(maxsize=512)`), atomic `simulate()` transactions, paginated `replay_page()` reads, prediction locking, chat rate limiting (5 attempts/10s), leaderboard aggregation, and `enqueue_commentary()` batch worker. |
| [ai.py](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/backend/app/ai.py) | `SharedRateLimiter` with priority heap (`Moderation=0`, `Q&A=1`, `Background=2`), OpenAI-compatible HTTP client (`httpx`), `commentary_batch()`, grounded `facts()` + regex/LLM `answer()`, fail-closed `moderate()`, and `innings_summary()`. |
| [main.py](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/backend/app/main.py) | FastAPI app lifespan (DB init, admin seed, simulator task, graceful shutdown), Pydantic request validation, REST endpoints, AnyIO `create_task_group()` WebSocket handler, and static SPA/PWA serving. |

---

## SQLite Schema & Transaction Guarantees

Defined in [db.py](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/backend/app/db.py#L8-L44):

- `settings(key, value)` — persists auto-generated `jwt_secret` when `JWT_SECRET` is omitted from `.env`.
- `users(id, email, name, password_hash, role, created_at)` — `email` is `UNIQUE COLLATE NOCASE`; `role` is constrained to `('fan', 'admin')`.
- `matches(id, state)` — stores serialized JSON match state for `id='demo'`.
- `balls(match_id, seq, cycle, innings, over_no, payload)` — `PRIMARY KEY(match_id, seq)` guarantees monotonically ordered immutable delivery records; indexed on `(match_id, cycle, innings, over_no)`.
- `predictions(id, match_id, user_id, cycle, innings, over_no, bucket, points, actual_runs, created_at)` — `UNIQUE(match_id, user_id, cycle, innings, over_no)` enforces one prediction per user per over at the database layer.
- `chat(id, match_id, user_id, text, created_at)` and `chat_attempts(user_id, ts)` — stores approved messages and rolling 10-second attempt timestamps.
- `summaries(match_id, cycle, innings, payload)` — stores innings highlight summaries keyed by `(match_id, cycle, innings)`.

`PRAGMA synchronous=NORMAL` is applied per connection alongside `PRAGMA journal_mode=WAL`, reducing NTFS flush stalls while preserving crash safety in WAL mode.

---

## Batched AI & Priority Rate Limiter

```text
  simulate() ──▶ commit & publish "ball" immediately (never blocks)
       │
       └──▶ enqueue_commentary() ──▶ [6 balls OR 15s] ──▶ commentary_batch() (Priority 2)
                                                                    │
  POST /chat  ──▶ moderate()  (Priority 0) ─────────────────────────┼──▶ SharedRateLimiter
  POST /ask   ──▶ answer()    (Priority 1) ─────────────────────────┘    (RPM=12, RPD=450,
                                                                          reserved=5 RPM / 150 RPD)
```

1. **Priority Tiers:** `PRIORITY_MODERATION (0)` wakes ahead of `PRIORITY_QA (1)` in a heap (`heapq`) when slots free; `PRIORITY_BACKGROUND (2)` never blocks and skips immediately if background budget is exhausted or a `429` cooldown is active.
2. **Quota Protection:** At `BALL_INTERVAL=2.5s`, batching 6 balls per request reduces commentary traffic from `24` RPM to `4` RPM (`<= AI_RPM_LIMIT - AI_RESERVED_RPM = 7` RPM), preserving `5` RPM and `150` RPD for live user requests.
3. **Strict Grounding:** `commentary_batch()` parses a JSON array of integer indices and discards any out-of-range, non-integer, or boolean value per item (`offline` fallback), guaranteeing the LLM can never inject unverified numbers.

---

## Security Controls

- **Password Storage:** `scrypt` with 16-byte per-user random salt and constant-time comparison; unknown login emails execute a dummy `hash_password()` call to mitigate timing enumeration.
- **Role Enforcement:** `POST /api/auth/signup` ignores any client-supplied `role` field and always writes `'fan'`. Admin endpoints (`POST /api/matches/demo/simulate`) verify `admin_user` against the live DB row on every request.
- **Fail-Closed Moderation:** When `AI_API_KEY` is configured and the LLM moderation check returns anything other than `"ALLOW"` or `"BLOCK"` (e.g., upstream `429`/`503`/timeout), `POST /api/matches/demo/chat` returns `HTTP 503` rather than silently permitting unmoderated messages.
- **Prompt Injection Defense:** User questions and chat texts are passed as JSON data payloads with explicit untrusted-data instructions, and `answer()` blocks prompt-injection / out-of-scope patterns before model invocation.
