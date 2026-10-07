# Infra Verification Report

Date: 2026-10-07

## Cross-process slice

The `scripts/verify-infra/cross-process` entrypoint starts two independent
Python processes against one SQLite database. The first process creates a
Project. The second creates and binds a Session and creates a Task. The parent
process then reads the persisted Event Store twice and compares the two
sequence-ordered ReplayState projections.

Observed result:

- `PROJECT_CREATED`, `SESSION_CREATED`, `SESSION_BOUND`, `TASK_CREATED`
- two writer processes
- deterministic replay: `true`
- persistent store: SQLite
- Replay projection families: Project, Session, Task, Delegation, Lease, Project Bank, Artifact, Memory

Evidence: `completion-evidence/integration/g1-cross-process-infra.json`.

## Snapshot and restore slice

The `scripts/verify-infra/snapshot-restore` entrypoint creates a real SQLite
Infra database with two events and one Return Package artifact, creates a
checksum-verified backup, restores it into a new instance, and compares the
source and restored ReplayState projections.

Observed result:

- RPO: `2` persisted events
- restored files: `2` (database and artifact)
- Replay equality: `true`
- local restore RTO: `0.001429s`

Evidence: `completion-evidence/recovery/g1-snapshot-restore.json`.
The measurement is a local slice only; it does not claim the PRD production
scale or G11 RTO target.

## Regression commands

```text
python3 -m pytest -q                         # 165 passed
scripts/verify-structure                      # 102 directories
scripts/verify-infra/writer-audit             # APPROVED_ADAPTER_WRITERS
scripts/verify-infra/cross-process --db ...   # PASS
```

The replay path now validates the event stream by default. It rejects
cross-project input, incomplete Delegation creation, review before child
completion, completed Tasks without evidence references, and non-monotonic
fencing tokens.

The Infra `/health` endpoint exposes fixed `api_version`, `contract_version`,
`schema_version`, and `profile_version` values matching the cross-repository
contract registry.

## Remaining G1 boundary

This report closes the cross-process and replay-invariant slices. G1 remains
`IN_PROGRESS` until the complete Infra functional matrix, production-scale
snapshot/restore measurements, and the approved WorkerRunStore metadata
cutover have evidence.
