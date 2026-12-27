# Krikbuzz Live

**Krikbuzz Live** is an always-live, mobile-first cricket match centre built with **React 19 + Vite**, **FastAPI**, **native WebSockets**, **SQLite (WAL)**, **JWT authentication**, and **fact-grounded AI enrichment**. Built for the India AI Open Round 2 full-stack assessment, it delivers deterministic ball-by-ball cricket simulation with strictly ordered cursor replay, next-over fan predictions, moderated live chat, and hallucination-resistant match Q&A.

> **Disclaimer:** This is a simulated cricket exhibition (`matchId = "demo"`) between two fictional teams (**Bangalore Bolts** and **Mumbai Waves**). It does not redistribute real-world sports feeds.

| Desktop Match Centre (`1440px`) | Mobile Match Centre (`390px`) |
|---|---|
| ![Desktop dashboard](docs/preview/desktop.png) | ![Mobile dashboard](docs/preview/mobile.png) |

---

## Key Engineering Highlights

- **Strict Ordered Delivery & Zero Uncommitted Reads:** Every ball is assigned a monotonically increasing global `seq` across match cycles. Ball persistence, scoreboard mutation, prediction scoring, and innings transitions execute inside a single SQLite transaction before publishing to connected WebSockets.
- **Race-Free Reconnection & Backpressure:** WebSocket clients subscribe under the write lock with an atomic high-water mark (`barrier`), stream missed balls in bounded 256-row pages, and then drain live events from bounded per-client queues (`maxsize=512`). Slow clients close cleanly (`1013`) and resume from their last applied `seq`.
- **Quota-Aware AI Batching & Priority Scheduling:** Ball simulation runs at a fixed `2.5s` interval (`24` balls/min) without waiting on LLM calls. Asynchronous commentary enrichment batches deliveries (`AI_BATCH_SIZE=6`, `AI_BATCH_WINDOW=15.0s`), reducing background LLM volume to `4` RPM while a shared sliding-window rate limiter (`SharedRateLimiter`) reserves RPM/RPD budget for **Chat Moderation (Priority 0)** and **Grounded Q&A (Priority 1)** ahead of **Background Enrichment (Priority 2)**.
- **Hallucination-Resistant Grounded AI:** The LLM never generates free-form statistics. Commentary selects only an index (`0`, `1`, or `2`) from server-built factual variants; Q&A classifies questions into verified fact keys or `UNKNOWN`; innings summaries rank three computed factual highlights.
- **Offline-Resilient PWA Frontend:** Caches the scorecard and recent deliveries in `localStorage` (`krikbuzz-offline-v1`), caches static assets via a content-hashed Service Worker (`sw.js`), detects browser `online`/`offline` transitions immediately, and supports keyboard navigation and responsive desktop/mobile layouts.

---

## Documentation Index

| Document | Coverage |
|---|---|
| [Architecture & Walkthrough](docs/ARCHITECTURE.md) | End-to-end data flow, ordered WebSocket replay, prediction state machine, AI grounding, and 100k-fan scaling plan |
| [Backend Engineering Guide](docs/BACKEND.md) | Module breakdown (`main`, `auth`, `cricket`, `db`, `service`, `ai`, `config`), SQLite schema, security, and error contracts |
| [Frontend Engineering Guide](docs/FRONTEND.md) | React component tree, `useMatch` live/offline hook, state deduplication, responsive breakpoints, accessibility, and PWA |
| [Docker & Deployment Guide](docs/DEPLOYMENT.md) | Multi-stage `Dockerfile`, `compose.yaml`, persistent `/app/data` storage, WSS reverse-proxy config, and cloud checklist |
| [Test & Benchmark Evidence](docs/TEST_RESULTS.md) | Automated unit/contract suites, Playwright desktop/mobile E2E checks, Gemini integration observations, and 50-client WS results |
| [Submission Checklist](docs/SUBMISSION_CHECKLIST.md) | Current completion status for code, tests, Git hygiene, and live hosting |

---

## Quick Start (Local Without Docker)

### Prerequisites
- **Python 3.11+** (verified on `3.12.4`)
- **Node.js 20+** and **npm** (verified on `v24.14.1` / `11.11.0`)

### Option A: One-Command Windows Startup
1. Copy `.env.example` to `.env`:
   ```powershell
   copy .env.example .env
   ```
2. Run [run-local.bat](run-local.bat) (or `bash run-local.sh` on macOS/Linux). It creates `.venv`, installs [backend/requirements.txt](backend/requirements.txt), builds [frontend](frontend) if `frontend/dist/index.html` is missing, initializes SQLite, and starts FastAPI on port `8000`.
3. Open **http://127.0.0.1:8000** (API docs at **http://127.0.0.1:8000/docs**).

### Option B: Development Mode (Hot Reload)

**Terminal 1 — Backend (`http://127.0.0.1:8000`):**
```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend (`http://localhost:5173`, proxies `/api` and `/ws`):**
```powershell
cd frontend
npm ci
npm run dev
```

To update the production bundle served directly by FastAPI:
```powershell
cd frontend
npm run build
```

---

## Environment Configuration (`.env`)

Without `AI_API_KEY`, the app runs in **Verified demo** mode using deterministic factual templates and local lexical chat filtering. Never commit `.env` or secrets.

| Variable | Default | Purpose |
|---|---|---|
| `JWT_SECRET` | Auto-generated in SQLite `settings` | HS256 signing secret (set 32+ random bytes in production) |
| `ADMIN_EMAIL` | *(empty)* | Seeds/syncs an `admin` user on startup when paired with `ADMIN_PASSWORD` |
| `ADMIN_PASSWORD` | *(empty)* | Admin password (minimum 12 characters; synced on restart if changed) |
| `AI_API_KEY` | *(empty)* | OpenAI-compatible API key (`GEMINI_API_KEY` also accepted as fallback) |
| `AI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` | OpenAI-compatible chat completions base URL |
| `AI_MODEL` | `gemini-3.5-flash-lite` | Model ID (`gemini-2.5-flash-lite` is deprecated for new keys) |
| `AI_TIMEOUT` | `8` | HTTP timeout in seconds for LLM calls |
| `AI_RPM_LIMIT` / `AI_RESERVED_RPM` | `12` / `5` | Shared 60s RPM cap and slots reserved for moderation & Q&A |
| `AI_RPD_LIMIT` / `AI_RESERVED_RPD` | `450` / `150` | Shared 24h RPD cap (`0` disables) and daily interactive reserve |
| `AI_BATCH_SIZE` / `AI_BATCH_WINDOW` | `6` / `15.0` | Commentary batch size and max flush wait in seconds |
| `MATCH_OVERS` | `5` | Overs per innings (`2`–`20`) |
| `BALL_INTERVAL` | `2.5` | Simulator interval in seconds (`0.1`–`3.0`) |
| `AUTO_SIMULATE` | `true` | Enables background ball simulator loop |
| `DB_PATH` | `./data/krikbuzz.db` | SQLite database file path (`/app/data/krikbuzz.db` in Docker) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed CORS origins |

---

## API & WebSocket Contract

Public read endpoints require no token. Protected endpoints require `Authorization: Bearer <token>`. Signup always assigns `role: "fan"`.

| Method | Endpoint | Behavior |
|---|---|---|
| `GET` | `/api/health` | Returns `{"status":"ok"}` |
| `POST` | `/api/auth/signup` | Validates email/password/name, creates fan, returns `{token, user}` (`201`) |
| `POST` | `/api/auth/login` | Verifies scrypt hash, returns `{token, user}` (`200` / `401`) |
| `GET` | `/api/auth/me` | Returns authenticated user profile (`200` / `401`) |
| `GET` | `/api/config` | Returns `{aiMode, autoSimulate, ballInterval}` |
| `GET` | `/api/matches` | Returns `{"matches":[...]}` |
| `GET` | `/api/matches/demo` | Returns current match snapshot and `predictionTarget` |
| `GET` | `/api/matches/demo/balls?since=0` | Returns `{"balls":[...]}` after `since` in ascending `seq` order (`limit` returns newest first) |
| `WS` | `/ws?matchId=demo&since=0` | Replays missed balls then streams `ball`, `commentary`, `chat`, `leaderboard`, `innings_summary` |
| `POST` | `/api/matches/demo/predictions` | Fan JWT; `{innings, over, bucket}` (`0-5`, `6-10`, `11+`); `201` or `409` if locked/duplicate |
| `GET` | `/api/matches/demo/predictions` | Fan JWT; returns authenticated user's prediction history |
| `GET` | `/api/matches/demo/leaderboard` | Returns ranked cumulative leaderboard across demo cycles |
| `GET` | `/api/matches/demo/chat` | Returns last 100 chat messages |
| `POST` | `/api/matches/demo/chat` | JWT; 5 attempts/10s (`429`), abuse (`422`), unavailable moderation (`503`), valid (`201`) |
| `POST` | `/api/matches/demo/ask` | `{question}` → `{answer, source, asOfSeq}` (`llm` or `verified`) |
| `GET` | `/api/matches/demo/summaries` | Returns recent innings highlight summaries |
| `POST` | `/api/matches/demo/simulate` | Admin JWT (`401`/`403` otherwise); optional `{result}` for deterministic ball |

---

## Testing & Benchmark Results

Run all automated suites from project root:

```powershell
cd backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ..\frontend
npm ci
npm test
npm run build
```

Run the 50-client WebSocket fan-out and reconnect benchmark against a running instance:

```powershell
.\.venv\Scripts\python.exe scripts\load_test.py --url http://127.0.0.1:8000 --clients 50 --samples 4
```

| Check | Result |
|---|---|
| Backend suite ([test_contract.py](backend/tests/test_contract.py)) | **16/16 passed** (auth, admin password sync, cricket rules, replay, WS, predictions, chat, AI batching & priority limiter) |
| Frontend suite ([api.test.js](frontend/src/api.test.js)) & Vite build | **2/2 passed**; `frontend/dist` + `sw.js` built cleanly |
| Playwright E2E (`1440px` desktop & `390px` mobile) | **Passed** across Vite (`5173`) & FastAPI (`8000`); 0 unexpected console/page/HTTP errors |
| 50-client WebSocket load test (`http://127.0.0.1:8000`) | **Passed** — `200` deliveries, `mean_ms: 21.22`, `max_ms: 29.55`, `all_sequences_identical: true`, `Reconnect replay: PASS` |

> **Windows `localhost` note:** When Uvicorn binds `127.0.0.1`, Windows resolves `localhost` to IPv6 `::1` first before falling back to `127.0.0.1`. Target `http://127.0.0.1:8000` locally or run against your public HTTPS URL.

---

## Docker & Known Limitations

- **Docker deployment:** See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). Run `docker compose up --build` locally, or deploy [Dockerfile](Dockerfile) as **1 replica with `--workers 1`** and a persistent volume at `/app/data` (`DB_PATH=/app/data/krikbuzz.db`).
- **Known limitations:** Single-instance SQLite WAL + in-process `Hub` (no multi-instance Redis/PostgreSQL horizontal scaling); free-tier Gemini daily RPD limits (`500/day` per model) pause background enrichment and fail closed (`503`) on LLM chat moderation if exhausted; cricket rules focus on core deliveries (runs, dots, wickets, wides, 1-run no-balls); voice input and in-app wicket notifications depend on browser permissions while open.
