# Deployment Entry Points

The repository-level startup wrappers live in `scripts/`:

- `scripts/start-infra`
- `scripts/start-cli-proxy`
- `scripts/start-ccr`
- `scripts/start-codex`
- `scripts/start-dsh`
- `scripts/start-platform`

`start-platform` supervises the local service chain and optionally attaches one
foreground Worker with `--worker codex` or `--worker dsh`. Inspect the exact
plan without starting processes by using `--dry-run --worker none`.

Production deployment definitions and environment-specific process managers
belong here. Credentials must be supplied through the environment or a local
ignored configuration file.
