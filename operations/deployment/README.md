# Deployment Entry Points

The repository-level startup wrappers live in `scripts/`:

- `scripts/start-infra`
- `scripts/start-codex`
- `scripts/start-dsh`

Production deployment definitions and environment-specific process managers
belong here. Credentials must be supplied through the environment or a local
ignored configuration file.
