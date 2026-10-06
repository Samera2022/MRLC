# Toolkit Scripts

This directory contains workspace-level scripts for building and running various tools in the Toolkit project.

## Quick Start

### MRLC platform entrypoints

From the MRLC repository root:

```bash
scripts/start-infra --port 8787
scripts/start-ccr
scripts/start-codex
scripts/start-dsh --port 3081
scripts/start-platform --worker codex
```

`start-infra` launches the current Infra bootstrap service on `127.0.0.1:8787`
by default. `start-ccr` launches the only formal Model/Provider Gateway.
`start-codex` delegates to the Codex source `justfile`, while `start-dsh`
launches the DeepSeek Harness development Web runtime. `start-platform` keeps
the service chain together and can attach one foreground Worker. Use
`start-platform --dry-run --worker none` to inspect the launch plan. These are
source entrypoints; they do not imply that external Provider authentication or
full cross-repository E2E has passed.

`Router/CLIProxyAPI/` is retained only as a migration/reference source. It is
not part of the MRLC runtime topology and has no official root launcher.

### Codex (CXA)

```bash
# Build and run (daemon mode - recommended)
bcxa             # Build and install
cxa              # Run interactive CLI with daemon
cxa agents       # Browse all agent sessions
```

**Daemon mode** is the default and recommended for daily development:
- ✅ Multiple terminals share one daemon
- ✅ No duplicate "Worked for Xs" messages
- ✅ Supports `agents` command
- ✅ Better resource management

**No-daemon mode** (for special cases):
```bash
bcxand           # Build no-daemon version
cxand            # Run without daemon
# or
cxa --no-daemon  # Explicit flag
```

### Claude Code Router (CCR)

```bash
ccr              # Run CCR
bccr             # Build CCR
```

### DeepSeek Harness (DSH)

```bash
dsh              # Run DSH
bdsh             # Build DSH
```

## Script Comparison

| Script | Daemon | Install Path | Use Case |
|--------|--------|--------------|----------|
| `cxa` / `bcxa` | ✅ Enabled | `~/.local/share/cxa/` | **Default**: Daily development |
| `cxand` / `bcxand` | ❌ Disabled | `~/.local/share/cxand/` | Special: Debugging, isolation |

## Common Issues

### Multiple "Worked for Xs" Messages (FIXED)

**Old problem**: Multiple independent processes caused duplicate messages.

**Solution**: Use `cxa` (daemon mode) - multiple terminals share one daemon process.

```bash
# Just use cxa normally
cxa

# In another terminal
cxa agents  # Connects to the same daemon
```

## Documentation

- `pros_docs/cxa-daemon-fix.md` - Daemon mode restoration details
- `pros_docs/toolkit-scripts-guide.md` - Complete usage guide
- `AGENTS.md` § 8 - Development quick reference

### Completion verification

```bash
./scripts/verify-completion --environment acceptance
```

The verifier reads `completion-evidence/manifest.json`, checks every G0-G12
and R-001-R-036 entry, validates referenced evidence files and optional SHA-256
digests, and exits non-zero until the evidence supports `COMPLETE`.
