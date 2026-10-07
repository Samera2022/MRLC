# G0 Risk Register

Date: 2026-10-07
Status: active

| Risk | Severity | Owner | Mitigation | Exit evidence |
|---|---|---|---|---|
| Active CCR belongs to Toolkit checkout | high | Gateway | start MRLC CCR, bind acceptance to absolute process path and commit | G3 process and invocation evidence |
| Multiple legacy state writers | critical | Infra/Migration | writer inventory, shadow compare, authority switch, reject old writes | G9/G10 writer scan and negative tests |
| Dirty independent source repositories | high | repository owners | preserve changes, use scoped commits, never reset/clean | clean MRLC diff plus recorded source states |
| Provider accepted request with unknown outcome | critical | Gateway | operation ID, request ID, usage reconciliation, freeze unsafe retry | G2/G3 UNKNOWN fault injection |
| Worker output or result contains secrets | critical | Security | reference-only injection, runtime redaction, static canary scan | G8 negative tests and scan |
| Worker/Runtime crash loses result | high | Runtime/Adapters | persistent logs, fencing, reconcile and Return Package before complete | G4 recovery tests |
| Backup cannot restore a new instance | critical | Infra/Ops | online SQLite backup, artifact manifest, checksums, restore drill | G11 measured RPO/RTO |
| Dev and A2CM duplicate Core | high | Architecture | plugin-only schemas/policies; architecture and writer scans | G7/G10 scans |
| Capacity two is insufficient | medium | Scheduler | measure queue, latency, park and utilization before change | shared-load soak report |
| UI bypasses Policy | critical | UI/Security | all writes through Runtime Policy; no direct database mutation | G8 permission E2E |

The expanded historical register remains in `06-risk-register.md`. Risks are not closed by documentation; only the cited Gate evidence closes them.
