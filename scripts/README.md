# MRLC Scripts

These are the workspace-level build and runtime entrypoints for MRLC.

## Quick Start

From the MRLC repository root:

```bash
scripts/binf
scripts/bccr && scripts/ccr
scripts/bcxa && scripts/cxa
scripts/bdsh && scripts/dsh --port 3081
scripts/start-platform --worker cxa
```

The canonical runtime names are `ccr` (CCR Model Gateway on port `3456`),
`cxa` (Codex Worker), `dsh` (DeepSeek Harness) and `inf` (Infra service). The
corresponding build names are `bccr`, `bcxa`, `bdsh` and `binf`.
`start-platform` is retained as the orchestration entrypoint and accepts
`--worker cxa|dsh|none`. CCR's persisted Server configuration owns the model
gateway listener, whose official MRLC port is `3456`; `MRLC_CCR_WEB_PORT` only
changes the management Web listener.

These source entrypoints do not imply that external Provider authentication or
full cross-repository E2E has passed. `Router/CLIProxyAPI/` remains a migration
and reference source only; it is not part of the MRLC runtime topology.

### Codex (CXA)

```bash
scripts/bcxa             # Build and install Codex
scripts/cxa              # Run Codex without daemon mode
scripts/cxa safe         # Run without YOLO defaults
```

The MRLC launcher uses no-daemon mode so each Worker session remains isolated.

### Claude Code Router (CCR)

```bash
scripts/bccr             # Build CCR assets and CLI
scripts/ccr              # Run CCR
```

### DeepSeek Harness (DSH)

```bash
scripts/bdsh             # Build DSH
scripts/dsh              # Run DSH Web runtime
```

### Infra

```bash
scripts/binf             # Compile Python Infra/runtime packages
scripts/inf              # Run Infra
```

## Completion verification

```bash
./scripts/verify-foundation
CCR_API_KEY=... ./scripts/verify-provider
./scripts/verify-workers
./scripts/verify-runtime
./scripts/verify-completion --environment acceptance
```

`verify-foundation` reruns the persistent Infra and consistency suites and
regenerates formal G1/G2 evidence only when every sub-check passes.
`verify-provider` performs real CCR and Strata calls plus controlled Provider
faults, reconciliation, budget, fallback, Frontier, and cancellation checks.
`verify-workers` validates the recorded real Codex/DSH runs and reruns the
shared production Adapter contract and recovery suites before emitting G4.
`verify-runtime` performs a real Strata Fast Cognition slot call and aggregates
Scheduler, Review, WAIT_USER, Rollover, Frontier, and recovery evidence for G5.

`scripts/mrlc` is the unified control-plane CLI. It creates and observes
projects, sessions, and tasks through authoritative Domain Services, exports
permission audit state, renders redacted debug traces, and routes priority
changes through the shared Risk Policy.

`scripts/verify-control-plane` runs the G8 control-plane, security, alert, and
Runbook drill aggregation. Passing local aggregation remains distinct from a
complete G8 product-line E2E pass.

`scripts/verify-cutover` validates the machine-readable source-to-target map,
runs the C0-C6 cutover state-machine drill, verifies migration idempotency and
quarantine, audits formal writers, and scans the target tree for legacy bypasses.

The verifier reads `completion-evidence/manifest.json`, checks every G0-G12
and R-001-R-036 entry, validates referenced evidence files and optional
SHA-256 digests, and exits non-zero until the evidence supports `COMPLETE`.
