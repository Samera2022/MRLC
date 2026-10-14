# MRLC Backend v0.7 — running the real service

This is a **real HTTP backend**, not the old browser-only mock. It provides SQLite persistence, password sessions, project/role/agent/task/chat/artifact/approval management, business guards, an SSE event feed, and an optional OpenAI-compatible inference worker. It does **not** claim full historical MRLC/CCR/A2CM orchestration compatibility.

## 1. Install

Prerequisites: Python 3.11+ and Node.js 20+ for the separate React frontend.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. Configure and launch the backend

Set strong independent secrets; they live **only** on the backend, never in `VITE_*`.

```bash
export MRLC_ADMIN_PASSWORD='REPLACE_WITH_RANDOM_PASSWORD_AT_LEAST_12_CHARS'
export MRLC_SESSION_SECRET='REPLACE_WITH_DIFFERENT_RANDOM_SECRET_AT_LEAST_32_CHARS'
export MRLC_DB_PATH='./var/mrlc.sqlite3'
export MRLC_ARTIFACT_DIR='./var/artifacts'
export MRLC_ALLOWED_ORIGIN='http://localhost:5173'
./run-local.sh
```

This listens on **127.0.0.1:8080**, not the public network. Credentials are not printed in the console. Do not serve it remotely without HTTPS and a trusted reverse proxy.

## 3. Launch the frontend

From the project root (different terminal):

```bash
npm install
npm run dev
```

Open `http://localhost:5173`. The Vite proxy sends `/api` to `127.0.0.1:8080`; the login page stores only a signed **HttpOnly, SameSite=Strict** session cookie. Frontend default is `VITE_DATA_SOURCE=http`, and a server failure does not silently downgrade to Mock. The optional `VITE_DATA_SOURCE=mock` is explicitly for offline UI testing.

After a production frontend build, a single-process same-origin deployment is possible:

```bash
# From backend/ with the backend environment already configured:
export MRLC_STATIC_DIR='../dist'
./run-local.sh
```

The backend mounts built static assets as `/`. This does not merge business logic into the frontend: all actual operations still execute on the server.

## 4. Real model execution (optional)

```bash
export MRLC_MODEL_BASE_URL='http://127.0.0.1:1234/v1'
export MRLC_MODEL_ID='YOUR_EXACT_COMPATIBLE_MODEL_ID'
export MRLC_MODEL_API_KEY='PROVIDER_SECRET_IF_REQUIRED'
export MRLC_MAX_CONCURRENT_JOBS=2
```

Use the actual **OpenAI-compatible** `/v1/chat/completions` endpoint of a system you are permitted to access. Confirm URL, model ID and authorization manually. No specific CCR, Strata, or other runtime is assumed to support this contract.

Workflow: create project → active role template with permission `tasks.execute` → assign an idle agent of that role to the project → create task → press **执行任务（后端）** (or `POST /api/v1/tasks/{id}/dispatch`) → backend queues the job → model output stored as a real Markdown Artifact → task enters Review → attach evidence to each acceptance criterion and accept on the server.

For chat, assign a role with `messages.reply`; send a message, then explicitly choose **请求 Agent 回复（后端）**. Sending chat text alone does **not** secretly spend inference credits. Each agent request gets only its channel history and user-authorized evidence; global context is not crawled automatically.

The worker reports actual transport failure as Failed. Slots are **logical in-flight job leases**, not verified physical GPUs; pause/resume/release of provider computation is not advertised as supported. Agent Park blocks while an execution is queued or active because no model context checkpoint API is integrated.

## 5. Development and testing

```bash
cd backend
python -m pytest -q tests/test_api.py
```

`openapi.json` is exported directly from the live FastAPI route registry; see `BACKEND_API.md` in the project root for request/response examples. The test suite exercises **actual ASGI HTTP requests and SQLite persistence**, plus a loopback test HTTP model-provider endpoint; it does not invoke paid inference.

## Security and operational limitations

- Single administrator identity only. This is not production multi-user RBAC, SSO or a team-access solution.
- Password lives in the server environment. Sessions use signed HttpOnly cookies with a 12-hour lifetime. Mutations reject unapproved foreign browser origins.
- The SQLite schema uses initial `CREATE TABLE IF NOT EXISTS`; migrations, backup jobs, restore drills, retention policies and network HA are still necessary for production.
- Every accepted business mutation writes durable audit data and SSE events. Audit data is not cryptographically tamper-proof against administrators with DB access.
- Approval records do not automatically grant untyped arbitrary provider, filesystem or system privileges. Execution adapters must separately enforce their own policies.
- A configured provider is not automatically a healthy provider; no false GPU telemetry, uptime or token spend is generated.
- Context checkpoints, actual GPU scheduling, provider usage accounting and CCR/A2CM cross-repo integration are **not yet implemented**.
