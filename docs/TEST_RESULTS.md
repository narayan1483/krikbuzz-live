# Verification

## Final Local Verification (Post-Batching, Priority Limiter & Stability Fixes)

- **Backend automated suite (`unittest discover -s tests -v`):** **16 tests passed** (3 consecutive runs). Covers auth/roles, admin password rotation sync, cricket rules, scorecard, delivery sequence replay, WebSocket live/reconnect with AnyIO task groups, prediction lock/deduplication/scoring, chat moderation and rate limit, grounded Q&A/refusal, batched commentary grounding/partial fallback, shared RPM quota reservation, priority waiter wake-up (`Moderation > Q&A`), and non-blocking simulation batching.
- **Frontend automated suite (`node --test src/*.test.js`):** **2 tests passed** (sequence merge/deduplication and HTTP/WebSocket chat deduplication).
- **Production frontend build (`npm run build`):** Succeeded (`vite build && node scripts/pwa.mjs`), emitting `frontend/dist` with PWA service worker (`sw.js`) and manifest.
- **Playwright E2E (isolated local Chrome, `1440px` desktop & `390px` mobile):**
  - Verified both Vite dev server (`http://127.0.0.1:5173`) and FastAPI production bundle (`http://127.0.0.1:8000`) live streaming (`LIVE` badge, advancing `seq`).
  - Verified zero horizontal overflow across all 5 desktop tabs and `390px` mobile viewport, mobile hamburger menu toggle (`aria-expanded`), accessibility attributes (`lang`, `h1`, button/input labels), `Escape` modal close, fan signup & reload persistence, prediction lock & history, lexical abuse `422` alert, Ask the Match grounded Q&A & refusal, Admin login & `Simulate` action (`200 OK`, `Delivery generated` toast), and `LIVE` → `OFFLINE` → `LIVE` reconnect recovery with 0 unexpected console/page/HTTP errors.
- **Live Gemini AI observations:**
  - Verified live `llm` responses on `gemini-3.5-flash-lite` for ball commentary, grounded Q&A, chat moderation (`201` allow and `422` block), and innings summaries prior to exhausting the free-tier key's 500-RPD daily cap (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`).
  - Verified batched commentary (`[2, 0]`) against live `gemini-3.1-flash-lite` and `gemini-3-flash-preview` (`HTTP 200`).
  - Verified `SharedRateLimiter` detects daily `429` exhaustion cleanly, pauses background enrichment, falls back to `offline`/`verified` templates, and fails closed (`503`) on live LLM chat moderation.

Final local 50-client fan-out benchmark (`http://127.0.0.1:8000`, SQLite WAL + `PRAGMA synchronous=NORMAL`, single Uvicorn worker, same-machine clock):

```json
{
  "clients": 50,
  "balls_per_client": 4,
  "total_deliveries": 200,
  "mean_ms": 21.22,
  "max_ms": 29.55,
  "all_sequences_identical": true,
  "under_one_second": true
}
```
Reconnect replay: **PASS**.

*(Note: On Windows, `http://localhost:8000` resolves IPv6 `::1` before `127.0.0.1` when Uvicorn binds `127.0.0.1`, causing ~1s connection fallback delays in `load_test.py`. Target `http://127.0.0.1:8000` locally and re-run `scripts/load_test.py` against your public deployed HTTPS URL.)*
