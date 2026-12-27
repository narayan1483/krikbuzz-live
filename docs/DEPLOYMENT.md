# Docker & Public Deployment Guide

Krikbuzz Live ships with a multi-stage [Dockerfile](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/Dockerfile) and [compose.yaml](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/compose.yaml) configured for single-instance persistent deployment with WebSocket support.

## Container Architecture (`Dockerfile`)

1. **Stage 1 (`node:22-alpine`):** Installs frontend dependencies (`npm ci`) and builds the production Vite + PWA bundle (`npm run build` → `/web/dist`).
2. **Stage 2 (`python:3.12-slim`):**
   - Installs `backend/requirements.txt` (`fastapi`, `uvicorn[standard]`, `httpx[socks]`, `PyJWT`, `python-dotenv`, `websockets`).
   - Copies `backend/app` and the built `frontend/dist`.
   - Creates non-root `appuser` (UID `10001`) and `/app/data`.
   - Configures a container `HEALTHCHECK` polling `http://127.0.0.1:${PORT:-8000}/api/health`.
   - Launches `uvicorn app.main:app --app-dir /app/backend --host 0.0.0.0 --port ${PORT:-8000} --workers 1`.

> **Critical Constraint:** Because SQLite WAL and the in-process WebSocket `Hub` live inside one Python process, always run **1 container replica and `--workers 1`**.

---

## Local Docker Compose

1. Copy `.env.example` to `.env` and populate secrets (`JWT_SECRET`, `AI_API_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`).
2. Build and start:
   ```bash
   docker compose up --build
   ```
3. Open **http://localhost:8000**. The named Docker volume `match_data` mounts at `/app/data` so match history, users, predictions, and chat persist across container restarts.

*(Note: During final verification on this Windows workstation, Docker CLI v29.6.2 was present, but the local Docker daemon was not running, so `docker compose up --build` has not been executed on this machine yet.)*

---

## Public Cloud Deployment Checklist (Render / Railway / Fly.io / VPS)

1. **Push Clean Repository:** Ensure `.env`, `.venv/`, `data/`, `*.db*`, `frontend/node_modules/`, and `frontend/dist/` are excluded (already enforced by [.gitignore](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/.gitignore) and [.dockerignore](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/.dockerignore)).
2. **Create Docker Web Service:** Point the provider to the root [Dockerfile](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/Dockerfile). Keep instance count fixed at **1 always-on replica** (disable autoscaling and scale-to-zero so the simulator and WebSocket hub stay active).
3. **Attach Persistent Disk:** Mount a persistent volume at **`/app/data`** and set `DB_PATH=/app/data/krikbuzz.db`. *(If your host mounts volumes as `root` with restricted permissions, verify `appuser` UID `10001` can write to `/app/data`.)*
4. **Configure Environment Secrets:**
   - `JWT_SECRET`: random 32+ byte secret.
   - `ADMIN_EMAIL` & `ADMIN_PASSWORD`: unique admin credentials (password >= 12 characters).
   - `AI_API_KEY`: valid Gemini/OpenAI-compatible key (rotate any key previously shared during testing).
   - `AI_BASE_URL`: `https://generativelanguage.googleapis.com/v1beta/openai`
   - `AI_MODEL`: `gemini-3.5-flash-lite`
   - `AI_RPM_LIMIT`, `AI_RESERVED_RPM`, `AI_RPD_LIMIT`, `AI_RESERVED_RPD`, `AI_BATCH_SIZE`, `AI_BATCH_WINDOW`: tune according to your API tier (set `AI_RPD_LIMIT=0` on paid unlimited-RPD plans).
   - `CORS_ORIGINS`: set to your deployed HTTPS origin (not strictly needed when serving SPA from the same FastAPI origin, but good hygiene).
5. **Verify WebSockets & Reverse Proxy:** Ensure HTTPS and `Upgrade` / `Connection: upgrade` WebSocket proxying (`wss://`) are enabled on your host/load balancer (Nginx/Caddy/cloud ingress).
6. **Post-Deploy Verification:**
   - Check `GET https://<your-domain>/api/health` → `{"status":"ok"}`.
   - Check `GET https://<your-domain>/api/config` → `{"aiMode":"llm", ...}`.
   - Test signup, predictions, chat moderation, Ask the Match, and admin `/simulate` in desktop and mobile browsers.
   - Run the 50-client load & reconnect test against the live public URL:
     ```bash
     python scripts/load_test.py --url https://<your-domain> --clients 50 --samples 4
     ```
