# Scheduler restart

## Detection

Monitor controller health drops while persisted active slots remain. Record the project, trace, component version, and first observed timestamp.

## Impact

Stop dependent state transitions and expose the degraded state in the unified control plane. Preserve already committed Events and Artifacts.

## Forbidden Actions

Do not delete state, reset the database, bypass fencing, retry UNKNOWN work, or write directly around Infra/Runtime policy.

## Diagnosis

Correlate health, Event sequence, audit entries, persisted ownership, component versions, and the last verified checkpoint.

## Recovery

Restart the scheduler against the same state database and run watchdog reconciliation. Keep the recovery operation idempotent and project-scoped.

## Verification

Run the drill command, inspect authoritative state, and confirm replay or reconciliation produces no duplicate business effect.

## Rollback

If verification fails, return traffic to the last verified authority point and preserve new Events for controlled forward import.

## Escalation

Escalate when recovery would cross project boundaries, require R3/R4 authority, exceed RPO/RTO, or destroy unreconciled evidence.

## Evidence

Save command output, timestamps, versions, trace ids, state before and after recovery, and the resulting evidence manifest reference.

## Drill

```bash
python3 -m pytest -q tests/test_scheduler.py::test_scheduler_state_survives_controller_restart
```
