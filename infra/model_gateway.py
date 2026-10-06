from __future__ import annotations

from dataclasses import dataclass
import sqlite3
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ModelRequest:
    capability: str
    mode: str
    project_id: str
    idempotency_key: str
    estimated_cost: int = 0


@dataclass(frozen=True, slots=True)
class ModelResult:
    project_id: str
    model: str
    mode: str
    invocation_id: str
    fallback_reason: str | None = None


class ModelGateway:
    def __init__(
        self,
        routes: dict[str, list[str]],
        *,
        unavailable_models: set[str] | None = None,
        hard_budget: int | None = None,
        database_path: str | Path | None = None,
    ) -> None:
        self._routes = {capability: tuple(models) for capability, models in routes.items()}
        self._unavailable_models = unavailable_models or set()
        self._hard_budget = hard_budget
        self._database_path = str(database_path) if database_path is not None else None
        self.project_state_writes: list[object] = []
        if self._database_path is not None:
            self._initialize_persistence()

    def invoke(self, request: ModelRequest) -> ModelResult:
        existing = self._load(request.idempotency_key)
        if existing is not None:
            return existing
        if self._hard_budget is not None and request.estimated_cost > self._hard_budget:
            raise RuntimeError("budget rejected before invocation")
        try:
            candidates = self._routes[request.capability]
        except (KeyError, IndexError) as error:
            raise RuntimeError(f"no route for capability: {request.capability}") from error
        model = next((candidate for candidate in candidates if candidate not in self._unavailable_models), None)
        if model is None:
            raise RuntimeError(f"no available model for capability: {request.capability}")
        fallback_reason = None
        if candidates[0] != model:
            fallback_reason = f"{candidates[0]} unavailable"
        result = ModelResult(request.project_id, model, request.mode, request.idempotency_key, fallback_reason)
        self._persist(request.idempotency_key, result)
        return result

    def _connect(self) -> sqlite3.Connection:
        if self._database_path is None:
            raise RuntimeError("gateway persistence is not configured")
        connection = sqlite3.connect(self._database_path, timeout=30.0)
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def _initialize_persistence(self) -> None:
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS gateway_invocations ("
                "idempotency_key TEXT PRIMARY KEY, project_id TEXT NOT NULL, model TEXT NOT NULL, "
                "mode TEXT NOT NULL, invocation_id TEXT NOT NULL, fallback_reason TEXT)"
            )

    def _persist(self, key: str, result: ModelResult) -> None:
        if self._database_path is None:
            return
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO gateway_invocations VALUES (?, ?, ?, ?, ?, ?)",
                (key, result.project_id, result.model, result.mode, result.invocation_id, result.fallback_reason),
            )

    def _load(self, key: str) -> ModelResult | None:
        if self._database_path is None:
            return None
        with self._connect() as connection:
            row = connection.execute(
                "SELECT project_id, model, mode, invocation_id, fallback_reason "
                "FROM gateway_invocations WHERE idempotency_key = ?", (key,)
            ).fetchone()
        if row is None:
            return None
        return ModelResult(str(row[0]), str(row[1]), str(row[2]), str(row[3]), None if row[4] is None else str(row[4]))
