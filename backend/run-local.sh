#!/usr/bin/env bash
set -euo pipefail
: "${MRLC_ADMIN_PASSWORD:?Set MRLC_ADMIN_PASSWORD (at least 12 characters)}"
: "${MRLC_SESSION_SECRET:?Set MRLC_SESSION_SECRET (at least 32 characters)}"
exec python -m uvicorn app.main:app --host "${MRLC_HOST:-127.0.0.1}" --port "${MRLC_PORT:-8080}"
