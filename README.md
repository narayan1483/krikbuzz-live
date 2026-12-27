# Krikbuzz Live

An original, mobile-first live cricket match centre built for the India AI Open Round 2 full-stack challenge. React + Vite frontend, FastAPI REST and WebSocket backend, persistent SQLite (WAL), JWT authentication, simulated cricket, and grounded AI integration.

**This is an always-live simulated exhibition, not a real-world cricket feed or an official sports service.** Two fictional teams play automatically; the match ID is always `demo` and new cycles keep the global ball sequence increasing.

| Desktop (`1440px`) | Mobile (`390px`) |
|---|---|
| ![Desktop dashboard](docs/preview/desktop.png) | ![Mobile dashboard](docs/preview/mobile.png) |

## 1. Setup & Run Locally (Without Docker)

### Prerequisites
- Python 3.11+ (verified on Python 3.12.4)
- Node.js 20+ and npm (verified on Node v24.14.1, npm 11.11.0)

### Quick start (Windows)
1. Copy `.env.example` to `.env`. For basic local demo (`Verified demo` mode), no API key is needed.
2. Double-click `run-local.bat` or run it in a terminal. It creates `.venv`, installs backend dependencies, builds the frontend if needed, and starts FastAPI.
3. Open **http://127.0.0.1:8000** (or **http://localhost:8000**). API docs: **http://127.0.0.1:8000/docs**.

### Enable live AI and admin
Open your local `.env` file and configure your own values (never commit `.env` or secrets):

```dotenv
AI_API_KEY=YOUR_OWN_PROVIDER_KEY
AI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
AI_MODEL=gemini-3.5-flash-lite
AI_TIMEOUT=8
AI_RPM_LIMIT=12
AI_RESERVED_RPM=5
AI_RPD_LIMIT=450
AI_RESERVED_RPD=150
AI_BATCH_SIZE=6
AI_BATCH_WINDOW=15.0
ADMIN_EMAIL=your-admin-email@example.com
ADMIN_PASSWORD=choose-your-own-long-password
```

- `AI_API_KEY` uses any OpenAI-compatible chat completions endpoint (Gemini's OpenAI-compatible endpoint is the default). Without it, the UI operates transparently in **Verified demo** mode with deterministic grounded answers and local lexical chat filtering.
- `AI_BATCH_SIZE` and `AI_BATCH_WINDOW` batch asynchronous ball commentary enrichment into a single LLM call (default `6` balls / `15.0`s = `4` RPM at `BALL_INTERVAL=2.5`), while `SharedRateLimiter` reserves `AI_RESERVED_RPM` and `AI_RESERVED_RPD` capacity so chat moderation (priority `0`) and grounded Q&A (priority `1`) take precedence over background commentary/summaries (priority `2`).
- `ADMIN_EMAIL` and `ADMIN_PASSWORD` (minimum 12 characters) seed/sync the single admin account on startup. Regular fan accounts can be created directly in the UI. Restart the backend after changing `.env`.

### Development mode (hot reload)

Terminal 1 (backend, from project root):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

Terminal 2 (frontend):

```powershell
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` and `/ws` traffic to `http://127.0.0.1:8000`. On macOS/Linux, run `bash run-local.sh` for the built UI. To rebuild the production bundle: `cd frontend && npm run build`.

## 2. Features & Architecture

| Requirement | Implementation |
|---|---|
| M1 | Signup/login, salted scrypt passwords, HS256 JWT, server-enforced `fan`/`admin` roles, admin password sync on restart |
| M2 | Persistent global `seq`, 2.5-second simulator, two innings, legal-ball overs, runs, extras, wickets, run rate |
| M3 | Native WebSocket fan-out, AnyIO structured task groups, bounded per-client queues (512), atomic cursor replay + REST replay, offline network detection |
| M4 | Next-over buckets `0-5` / `6-10` / `11+`, locked on first delivery (even wides/no-balls), DB uniqueness, `+10`/`+3` points, live leaderboard |
| M5 | Fan chat, 5 attempts per 10 seconds, local lexical guard + priority-0 LLM moderation (`422` abuse, `429` rate limit, `503` fail-closed if provider unavailable) |
| M6 | Non-blocking batched commentary enrichment (`AI_BATCH_SIZE=6`), priority-1 grounded Ask the Match Q&A and strict refusal for unsupported/injection queries |
| M7 | Responsive sports UI (`1440px` desktop & `390px` mobile), loading/empty/error states, keyboard `Escape` modal close, `aria-expanded` / `aria-current` controls |
| G2 | Three factual innings highlights, optionally AI-ranked |
| Bonus | Offline PWA scorecard (`sw.js` + `manifest.webmanifest`), browser speech recognition input, in-app/browser wicket alerts while open |

The optional Redis two-instance feature (G1), distributed PostgreSQL, and background Web Push are **not implemented**. See [Architecture and walkthrough](docs/ARCHITECTURE.md) for details on ordered replay, grounded AI, batched priority scheduling, and horizontal scaling paths.

## 3. API Contract

Base URL uses the deployed origin. Public read endpoints require no token; protected endpoints use `Authorization: Bearer <token>`. Signup always creates a `fan`.

| Method | Endpoint | Input / output |
|---|---|---|
| GET | `/api/health` | `{"status":"ok"}` |
| POST | `/api/auth/signup` | `email`, `password`, `name` → `token` + `user` (`201`) |
| POST | `/api/auth/login` | `email`, `password` → `token` + `user` |
| GET | `/api/matches` | `{"matches":[...]}` |
| GET | `/api/matches/demo/balls?since=0` | `{"balls":[...]}` every ball after `seq` in ascending order |
| WS | `/ws?matchId=demo&since=0` | Messages with `type="ball"` and strictly increasing `seq`; also `chat`, `leaderboard`, `commentary`, `innings_summary` |
| POST | `/api/matches/demo/predictions` | `innings`, `over`, `bucket` (`"0-5" \| "6-10" \| "11+"`); fan Bearer token |
| GET | `/api/matches/demo/leaderboard` | `{"leaderboard":[...]}` |
| POST | `/api/matches/demo/chat` | `{"text":"..."}`; Bearer token; `422` abusive, `429` rate limit, `503` moderation unavailable |
| POST | `/api/matches/demo/ask` | `{"question":"..."}` → `{"answer":"...", "source":"...", "asOfSeq":...}` |
| POST | `/api/matches/demo/simulate` | Admin only; optional `{"result":"6"}` for deterministic test delivery |

Additional routes: `GET /api/matches/demo`, `GET /api/matches/demo/balls?limit=50` (recent list, newest first), `GET /api/matches/demo/chat`, `GET /api/matches/demo/predictions` (own history), `GET /api/matches/demo/summaries`, `GET /api/auth/me`, and `GET /api/config`.

Cricket overs are 1-based in the prediction API; `scoreboard.overs` uses cricket notation (e.g., `1.3` = 9 legal balls). The simulator models ordinary runs, dots, wickets, wides, and no-balls (1 extra) and does not implement every professional cricket law.

## 4. Project Structure

```text
krikbuzz-live/
  backend/
    app/
      main.py        # API routes, AnyIO WebSocket task group, lifespan
      auth.py        # scrypt hashing, JWT auth, role checks, admin sync
      cricket.py     # deterministic simulator and cricket scoring rules
      db.py          # SQLite WAL schema, PRAGMA synchronous=NORMAL, transactions
      service.py     # event hub, batched commentary worker, predictions, chat, replay
      ai.py          # verified facts, batched commentary, SharedRateLimiter, priority scheduler
      config.py      # environment configuration
    tests/           # 16 unit, contract, and AI guardrail tests
    requirements.txt
  frontend/
    src/             # React UI, useMatch WebSocket/offline hook, API client, CSS
    public/          # PWA manifest and icon
    scripts/         # service worker build script (pwa.mjs)
  docs/              # architecture, test evidence, submission checklist, UI previews
  scripts/load_test.py
  Dockerfile
  compose.yaml
  run-local.bat
  run-local.sh
  .env.example
```

## 5. Verification & Performance Results

Run all automated suites from project root:

```powershell
cd backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ..\frontend
npm ci
npm test
npm run build
```

Run the 50-concurrent-client WebSocket benchmark against a running server:

```powershell
.\.venv\Scripts\python.exe scripts\load_test.py --url http://127.0.0.1:8000 --clients 50 --samples 4
```

*(Windows note: when Uvicorn binds `127.0.0.1`, targeting `http://localhost:8000` can trigger IPv6 `::1` fallback delays on Windows; target `http://127.0.0.1:8000` locally or run against your public HTTPS origin.)*

Observed final verification results (see [test evidence](docs/TEST_RESULTS.md)):
- **Backend automated suite:** **16/16 passed** (`unittest discover -s tests -v`), including auth/roles, admin password rotation sync, cricket rules, replay, WebSocket delivery/reconnect, predictions, chat rate limit/moderation, batched commentary grounding, and priority-based RPM quota reservation.
- **Frontend automated suite & build:** **2/2 passed** (`node --test src/*.test.js`), production bundle built cleanly (`npm run build`).
- **50-client WebSocket benchmark (`http://127.0.0.1:8000`):** 200 deliveries (`50` clients × `4` balls), `mean_ms: 21.22`, `max_ms: 29.55`, `all_sequences_identical: true`, `under_one_second: true`, `Reconnect replay: PASS`.
- **Playwright E2E (`1440px` desktop & `390px` mobile):** Verified Vite (`5173`) and FastAPI (`8000`) live streaming, zero horizontal overflow across all 5 desktop tabs and mobile viewport, mobile menu toggle, keyboard modal close, accessibility labels, fan signup & reload persistence, prediction locking/history, Ask the Match grounded Q&A/refusal, Admin login & `Simulate` action, and `LIVE` → `OFFLINE` → `LIVE` reconnect recovery with 0 unexpected console/page/HTTP errors.

## 6. Docker & Public Deployment

### Local Docker Compose
Copy `.env.example` to `.env`, set secrets (`JWT_SECRET`, `AI_API_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`), and run:

```bash
docker compose up --build
```

[compose.yaml](compose.yaml) builds [Dockerfile](Dockerfile) (`node:22-alpine` frontend build + `python:3.12-slim` runtime), attaches a named persistent volume at `/app/data` (`DB_PATH=/app/data/krikbuzz.db`), configures a container `HEALTHCHECK` on `/api/health`, and runs Uvicorn with `--workers 1` (`uvicorn[standard]` with WebSocket support).

### Public Deployment Checklist
- Push project sources to GitHub (verify `.env`, `.venv/`, `data/`, `*.db*`, `frontend/node_modules/`, and `frontend/dist/` are ignored).
- Create a Docker web service on a host supporting **WebSocket upgrades**, **HTTPS/WSS**, and **persistent disk storage** (e.g., Render, Railway, Fly.io, or a VPS).
- Keep **1 container replica and `--workers 1`** (required by SQLite + the in-process WebSocket `Hub`).
- Mount a persistent disk at `/app/data` and set `DB_PATH=/app/data/krikbuzz.db`.
- Configure host environment variables: strong 32+ byte `JWT_SECRET`, `AI_API_KEY`, `AI_MODEL=gemini-3.5-flash-lite`, `AI_RPM_LIMIT`, `AI_RPD_LIMIT`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` (12+ chars).
- Verify `/api/health`, `/api/config`, WebSocket `wss://` live updates, signup, predictions, chat, and `scripts/load_test.py --url https://<your-live-domain> --clients 50 --samples 4` against the live URL.

## 7. Known Limitations

- **Single-instance architecture:** SQLite WAL + in-process `Hub` cannot scale horizontally across multiple replicas or Uvicorn workers without migrating to PostgreSQL + Redis Streams/PubSub.
- **Free-tier LLM quota bounds:** Gemini free-tier keys enforce per-minute (`15 RPM`) and per-day (`500 RPD`) limits per model. Batched commentary (`AI_BATCH_SIZE=6`) and `SharedRateLimiter` protect interactive moderation/Q&A budgets, but 24/7 continuous simulation can still exhaust a 500-RPD free-tier daily cap (pausing background enrichment and failing closed with `HTTP 503` on LLM chat moderation until quota resets or a higher-tier key is configured).
- **Simulated rules & browser features:** Cricket simulation models core outcomes (runs, dots, wickets, wides, 1-run no-balls) rather than all MCC laws. Browser speech recognition depends on browser support/mic permissions, and wicket alerts operate only while the app tab is open.
- **Local Docker verification:** Docker CLI is present on this machine, but the local Docker daemon was not running during final verification, and no public cloud deployment has been provisioned yet.
