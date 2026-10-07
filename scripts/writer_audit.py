from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path


_WRITE_PATTERN = re.compile(
    r"(?:execute|executemany)\s*\(\s*(['\"])(?:INSERT|UPDATE|DELETE|REPLACE)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class WriterReport:
    authoritative_root: str
    writers: tuple[str, ...]
    legacy_writers: tuple[str, ...]
    approved_non_authoritative: tuple[str, ...]
    status: str


def audit_writers(root: Path, *, roots: tuple[str, ...]) -> WriterReport:
    writers: list[str] = []
    for relative_root in roots:
        scan_root = root / relative_root
        if not scan_root.is_dir():
            continue
        for path in sorted(scan_root.rglob("*.py")):
            if any(part in {"__pycache__", ".pytest_cache", "tests"} for part in path.parts):
                continue
            if _WRITE_PATTERN.search(path.read_text(errors="ignore")):
                writers.append(str(path.relative_to(root)))
    approved = tuple(path for path in writers if path == "adapters/worker_state.py")
    legacy = tuple(path for path in writers if not path.startswith("infra/") and path not in approved)
    return WriterReport(
        authoritative_root="infra",
        writers=tuple(writers),
        legacy_writers=legacy,
        approved_non_authoritative=approved,
        status=("LEGACY_WRITERS_FOUND" if legacy else
                "APPROVED_ADAPTER_WRITERS" if approved else "INFRA_ONLY"),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit formal state writers")
    parser.add_argument("root", type=Path, nargs="?", default=Path(__file__).resolve().parents[1])
    parser.add_argument("--root-scan", action="append", default=["infra", "runtime", "gateway", "adapters", "plugins"])
    args = parser.parse_args()
    report = audit_writers(args.root, roots=tuple(args.root_scan))
    print(json.dumps({
        "authoritative_root": report.authoritative_root,
        "writers": list(report.writers),
        "legacy_writers": list(report.legacy_writers),
        "approved_non_authoritative": list(report.approved_non_authoritative),
        "status": report.status,
    }, indent=2))
    return 0 if report.status != "LEGACY_WRITERS_FOUND" else 1


if __name__ == "__main__":
    raise SystemExit(main())
