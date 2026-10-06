# Completion Evidence

This directory stores machine-verifiable evidence for PRD v2.0 Gates G0-G12.
Evidence must identify the test or scenario, commit, environment, trace, and
result. A directory existing here does not imply that its gate has passed.

The single acceptance entrypoint is `./scripts/verify-completion
--environment acceptance`. It intentionally returns a non-zero status when the
manifest is missing or any gate/evidence is partial, blocked, or invalid.
