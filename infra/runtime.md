# Runtime Foundation

`infra/runtime.py` contains the first framework-only Runtime slice. Roles,
profiles, delegation relations, return contracts, owner review, and agent-tool
invocations are represented independently from models and harnesses.

The current implementation is intentionally in-memory. Persistence and event
emission are follow-up integration work; the public state transitions are kept
explicit so they can be mapped to append-only Runtime Events.
