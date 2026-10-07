# G0 Source-to-Target Map

Date: 2026-10-07

| Source capability | Target owner | Migration mode | Authority switch gate | Removal gate |
|---|---|---|---|---|
| Codex and DSH History/Session stores | Infra History and Session Registry | adapt, shadow-read, reconcile | G9 | G10 |
| CCR History/Continuity/worker state | Infra Event, History, Session and Worker stores | migrate reads/writes, then reject legacy writes | G9 | G10 |
| A2CM generic Event/Claim/Evidence persistence | Infra Event, Memory and Evidence | import with provenance; keep domain adapters only | G9 | G10 |
| CCR Provider catalog/routing/streaming/usage | `gateway/ccr` | retain and harden | G3 | not removed |
| Codex Harness lifecycle and tool loop | `adapters/codex` | production adapter | G4 | private protocol stays behind adapter |
| DSH Harness lifecycle and tool loop | `adapters/dsh` | production adapter | G4 | private protocol stays behind adapter |
| DSH/Codex subagent primitives | Runtime Delegation Framework | contract adapter | G5/G6 | legacy workflow writers at G10 |
| Agent-tools MCP prototype | Infra MCP/Skills plus Worker-scoped tools | selective migration | G5/G8 | unused prototypes at G10 |
| CLIProxyAPI provider code | CCR Provider adapters only if selected | source archaeology, not runtime dependency | G3 | exclude from runtime topology |
| Project records in Markdown bank | Infra Project Bank | bootstrap import with immutable provenance | G9 | Markdown becomes evidence/read-only |

## Ownership Rule

Infra is authoritative for Event, History, Session, Task, Project Bank, Memory, Artifact metadata, Lease and Audit. Runtime owns orchestration semantics. CCR owns only model/provider gateway state. Dev and A2CM own product schemas and policies but not duplicated Core stores.

## Cutover Rule

Each migrated writer uses a shared operation ID, reconciliation report, explicit authority switch and rejection test. No legacy writer is removed before restore and rollback evidence exists. Detailed field-level ownership and call graphs are in `02-ownership-and-data-map.md` and `04-legacy-api-inventory.md`.
