# Phase 7 Verification Record (2026-10-14)

**Executed in this session:**

- `cd backend && python -m pytest -q tests/test_api.py` — **10/10 passed**. Tests cover unauthenticated access, session login/logout, cross-origin rejection, project and role creation, cross-project access enforcement, task dependency cycles, proof-evidence acceptance, actual upload/download/reversion of file bytes, SQLite reopening and persistence, durable approvals with version conflict, settings and log exports, genuine async job queue behavior with a controlled executor, explicit Agent response and an actual OpenAI-compatible HTTP transport through a loopback HTTP server.
- `npm run test:all` — historical Phase 1–6 tests passed, including domain assertions and typed HTTP-adapter contract tests.
- `npm run check:shim` — passed after Phase 7 changes. This is **not** the same as building with real `@types/react` and Vite.
- Real process/network smoke test: `python -m uvicorn app.main:app --host 127.0.0.1 --port 18765`, `httpx` login → create project → fetch overview → fetch OpenAPI; returned valid HTTP status codes and real persistent records.
- FastAPI route registry exported to `backend/openapi.json`: **60 `/api/v1` paths**, **76 HTTP operations**.

**Not yet verified:**

- `npm install`/`npm run build`/browser E2E: local npm cache lacks React types (`ENOTCACHED`) and previous online requests failed DNS. The delivered TypeScript client may still need adjustments in a fully provisioned environment.
- No user-owned MRLC/CCR/A2CM/Strata runtime or live model API endpoint was supplied; the model adapter's HTTP wiring was tested against a controlled local endpoint, **not** a real language model.
- No production stress, multi-user security review, deployment under HTTPS, database migration/backup verification, physical GPU telemetry or checkpoint/recovery E2E.

This is a functioning backend foundation with meaningful integration testing, not a certification of production readiness or complete implementation of the earlier PRD.
