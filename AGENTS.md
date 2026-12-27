# Project development guide

This project implements the Krikbuzz Live assessment. Read README.md and docs/ARCHITECTURE.md first.

- Keep all required /api routes and /ws contract intact.
- Maintain a strictly increasing delivery seq across match cycles. Never publish before persistence.
- Register reconnect subscription and replay high-water mark atomically; preserve chronological delivery order.
- Count only legal balls for overs; all runs including extras for scoring.
- Enforce roles, prediction locks, uniqueness and chat limits on the server, not the UI.
- AI must not invent statistics. Keep provider keys server-side and validate model selections against verified facts.
- Never commit .env, data, node_modules or credentials.
- Run backend contract tests, frontend tests/build and 50-client local load tests after relevant changes.
- Do not claim live deployment or provider operation unless actually verified.
