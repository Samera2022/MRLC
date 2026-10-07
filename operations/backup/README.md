# Infra Backup and Restore

`infra.persistence.backup` creates a versioned backup directory containing:

- SQLite database copies made with SQLite's online backup API;
- Artifact files copied with relative paths preserved under their source name;
- `manifest.json` with UTC creation time and SHA-256 checksums.

Secrets, `.env` files, auth files, VCS metadata, and dependency trees are rejected.

Create a backup from the repository root:

```bash
scripts/migrate/backup-infra create .mrlc/backups/$(date -u +%Y%m%dT%H%M%SZ) \
  --database infra .mrlc/infra.sqlite \
  --artifacts worker .mrlc/artifacts
```

Restore into a new, empty instance:

```bash
scripts/migrate/backup-infra restore BACKUP_DIR RESTORE_DIR
```

The restore command verifies every checksum before copying and removes a partial
destination if validation fails. After restore, replay the restored database and
run the contract and recovery suites before reconnecting workers or providers.
