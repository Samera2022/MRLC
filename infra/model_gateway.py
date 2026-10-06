from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModelRequest:
    capability: str
    mode: str
    project_id: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class ModelResult:
    project_id: str
    model: str
    mode: str
    invocation_id: str


class ModelGateway:
    def __init__(self, routes: dict[str, list[str]]) -> None:
        self._routes = {capability: tuple(models) for capability, models in routes.items()}
        self.project_state_writes: list[object] = []

    def invoke(self, request: ModelRequest) -> ModelResult:
        try:
            model = self._routes[request.capability][0]
        except (KeyError, IndexError) as error:
            raise RuntimeError(f"no route for capability: {request.capability}") from error
        return ModelResult(request.project_id, model, request.mode, request.idempotency_key)

