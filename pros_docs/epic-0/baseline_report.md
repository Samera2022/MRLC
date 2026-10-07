# G0 Baseline Report

Date: 2026-10-07
Status: verified discovery baseline

## Release Components

| Component | Source | Owner | Start | Data dependencies | Verification |
|---|---|---|---|---|---|
| Infra Core | `infra/` | MRLC Infra | `scripts/start-infra` | SQLite and Artifact paths | root pytest, HTTP contracts, recovery tests |
| Agent Runtime | `runtime/`, `infra/runtime.py`, `infra/scheduler.py` | MRLC Runtime | loaded by Infra/control plane | Infra Task, Session, Lease, Event | runtime, scheduler and delegation tests |
| CCR Gateway | `Router/claude-code-router`, `gateway/ccr/` | Gateway | `scripts/start-ccr` | provider configuration and credential references | CCR health, model and real invocation evidence |
| Codex Worker | `Harness/codex`, `adapters/codex/` | Worker Adapter | `scripts/start-codex` | CCR, worktree, WorkerRunStore | shared contract and real task evidence |
| DSH Worker | `Harness/deepseek-harness`, `adapters/dsh/` | Worker Adapter | `scripts/start-dsh` | CCR, Infra history/continuity, WorkerRunStore | shared contract and real task evidence |
| Dev Plugin | `plugins/dev/`, `infra/dev_plugin.py` | Dev product line | Runtime profile | shared Infra/Runtime/Git/Test | plugin and future E2E-01 through E2E-04 |
| A2CM Plugin | `plugins/a2cm/`, `infra/a2cm_plugin.py` | A2CM product line | Runtime profile | shared Infra Memory/Event/Evidence | plugin and future E2E-05 through E2E-07 |
| Control Plane | `ui/`, future unified CLI/API | MRLC UI | not yet complete | Infra read APIs and Policy writes | G8 UI/API E2E |

## Repository State

The root is on `feat/epic-0-infra-foundation`. Codex, DSH, agent-tools, CCR, CLIProxyAPI, and A2CM are independent repositories or migration sources. Existing dirty source worktrees are preserved and are not cleaned or reset by MRLC automation. CLIProxyAPI is a migration source only and is not a production runtime component.

## Runtime Baseline

On 2026-10-07, ports 3456 and 3457 were served by the older Toolkit CCR checkout, not the MRLC checkout. Both health endpoints returned HTTP 200. No MRLC Infra process was listening before the controlled startup test. This path mismatch is a G3/G9 integration risk, not an unknown discovery item.

## Configuration and Credentials

Secrets remain external references and are excluded from committed configuration, events, artifacts, logs, and backup sets. A previously configured CCR has demonstrated real Provider traffic, but final G3 evidence must be reproduced from the MRLC checkout and capture request, usage, route, fallback, and reconciliation data.

## Tests and Evidence

Root validation uses `python3 -m pytest -q`, `scripts/verify-structure`, and `scripts/verify-completion`. Source repositories retain their own commands from `AGENTS.md`. Detailed inventory, ownership, traces, legacy APIs, dataset design, and risks remain in `01` through `06` documents in this directory.
