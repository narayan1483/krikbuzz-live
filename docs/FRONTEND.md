# Frontend Engineering Guide

The frontend is a React 19 single-page application built with Vite 6, using self-hosted `@fontsource/dm-sans` and `@fontsource/manrope` fonts, `lucide-react` icons, and zero heavy runtime state libraries.

## Source Modules

| File | Responsibility |
|---|---|
| [src/main.jsx](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/frontend/src/main.jsx) | Root `App` state, views (`ScoreHero`, `Batting`, `Commentary`, `Prediction`, `Leaderboard`, `FanChat`, `AskMatch`, `AuthModal`), toast alerts, browser `Notification` wicket alerts, and Service Worker registration in production. |
| [src/useMatch.js](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/frontend/src/useMatch.js) | Real-time match state hook: hydrates from `localStorage`, fetches REST snapshot/balls/config, manages WebSocket cursor synchronization, detects sequence gaps, handles `online`/`offline` browser events, and runs exponential reconnect backoff. |
| [src/api.js](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/frontend/src/api.js) | `api()` fetch helper (Bearer JWT injection, FastAPI error normalization), `wsUrl()`, `mergeBalls()` seq deduplication, `addChat()` ID deduplication, and safe `localStorage` wrappers. |
| [src/styles.css](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/frontend/src/styles.css) | Complete responsive design system with breakpoints at `1500px`, `1060px`, `820px`, and `560px`, plus `prefers-reduced-motion` support. |
| [scripts/pwa.mjs](file:///c:/Users/tech/Downloads/Krikbuzz_Live_FullStack/krikbuzz-live/frontend/scripts/pwa.mjs) | Post-build script generating `dist/sw.js` with a SHA-256 content-hashed cache key for offline shell/asset serving while bypassing `/api/` and `/ws`. |

---

## Real-Time Sync & Reconnect State Machine

1. **Instant Offline Hydration:** `useMatch` initializes `match` and `balls` from `localStorage['krikbuzz-offline-v1']` so previously cached scorecards render immediately even when offline.
2. **Initial REST Catch-Up:** Fetches `/api/matches/demo`, `/api/matches/demo/balls?limit=50`, and `/api/config` in parallel, setting `cursor.current` to the highest observed `seq`.
3. **Ordered WebSocket Stream:** Opens `/ws?matchId=demo&since=<cursor>`:
   - Duplicate deliveries (`m.seq <= cursor.current`) are ignored.
   - Any sequence gap (`m.seq !== cursor.current + 1`) closes the socket immediately so the reconnect loop replays missed balls from `cursor.current`.
   - `commentary` events patch matching `seq` rows in place (`commentary` + `commentarySource`); `chat`, `leaderboard`, and `innings_summary` events merge cleanly without duplicates.
4. **Immediate Offline Transition & Recovery:**
   - When the browser emits `'offline'`, `useMatch` closes the open socket (`readyState <= WebSocket.OPEN`), transitioning the status indicator to `OFFLINE` and displaying the `.network-notice` banner.
   - While `navigator.onLine === false`, `connect()` stays paused instead of burning backoff attempts; when `'online'` fires, `recover()` immediately reconnects from `cursor.current` and refreshes chat, leaderboard, and summaries.

---

## Responsive Layout, Accessibility & UX Details

- **Desktop (`1440px`) & Tablet (`<=1060px`, `<=820px`):** Two-column `.layout` (`1.85fr` main column + `1fr` sticky-ordered side rail) collapsing to a single-column main stack + two-column side grid below `820px`.
- **Mobile (`<=560px`):** Compact header (`62px`), hamburger menu drawer (`.mobile-menu` with `aria-expanded`), single-column stacked cards, and zero horizontal overflow across tabs.
- **Accessibility:** Semantic landmarks (`header`, `nav`, `main`, `aside`, `footer`), `role="dialog"` with `Escape` dismissal, `role="alert"` inline error banners, `aria-live="polite"` Q&A answer region, `aria-current="page"` on active navigation/match tabs, `aria-pressed` on prediction bucket buttons, labeled inputs/buttons, and `focus-visible` outlines.
- **Error Handling:** `AskMatch` preserves the user's typed question if `/ask` fails; chat/prediction/auth surfaces return actionable server error details (`401`, `409`, `422`, `429`, `503`) cleanly without crashing the UI.
