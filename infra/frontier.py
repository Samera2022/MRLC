from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from uuid import uuid4


class FrontierMode(StrEnum):
    CONSULT = "CONSULT"
    DELEGATE = "DELEGATE"


@dataclass(frozen=True, slots=True)
class FrontierPolicy:
    allow_delegation: bool
    budget: int
    max_depth: int = 1


@dataclass(frozen=True, slots=True)
class FrontierRequest:
    project_id: str
    parent_task_id: str
    owner_session_id: str
    capability: str
    mode: FrontierMode
    budget: int
    depth: int = 0


@dataclass(frozen=True, slots=True)
class FrontierResult:
    request_id: str
    project_id: str
    mode: FrontierMode
    owner_session_id: str
    task_owner_session_id: str
    child_session_id: str | None
    advice: str | None
    return_contract: str | None
    review_state: str
    budget_used: int


class FrontierService:
    def __init__(self, policy: FrontierPolicy) -> None:
        self.policy = policy
        self._requests: dict[str, FrontierResult] = {}

    def execute(self, request: FrontierRequest) -> FrontierResult:
        if request.mode is FrontierMode.CONSULT:
            result = FrontierResult(
                request_id=f"inv_{uuid4().hex}",
                project_id=request.project_id,
                mode=request.mode,
                owner_session_id=request.owner_session_id,
                task_owner_session_id=request.owner_session_id,
                child_session_id=None,
                advice=f"Advice for {request.capability}",
                return_contract=None,
                review_state="ADVICE_RETURNED",
                budget_used=request.budget,
            )
            self._requests[result.request_id] = result
            return result

        if not self.policy.allow_delegation:
            raise PermissionError("frontier delegation disabled")
        if request.depth >= self.policy.max_depth:
            raise PermissionError("frontier delegation depth exceeded")
        if request.budget > self.policy.budget:
            raise RuntimeError("frontier delegation budget exceeded")
        result = FrontierResult(
            request_id=f"inv_{uuid4().hex}",
            project_id=request.project_id,
            mode=request.mode,
            owner_session_id=request.owner_session_id,
            task_owner_session_id=request.owner_session_id,
            child_session_id=f"ses_{uuid4().hex}",
            advice=None,
            return_contract="artifact,tests,risks",
            review_state="WAIT_OWNER_REVIEW",
            budget_used=request.budget,
        )
        self._requests[result.request_id] = result
        return result

    def review(self, request_id: str, reviewer_session_id: str, decision: str, completed: bool) -> FrontierResult:
        try:
            result = self._requests[request_id]
        except KeyError as error:
            raise KeyError(f"unknown frontier request: {request_id}") from error
        if reviewer_session_id != result.owner_session_id:
            raise PermissionError("only owner can review frontier delegation")
        if result.mode is not FrontierMode.DELEGATE:
            raise ValueError("consult result does not require delegation review")
        if not completed:
            raise ValueError("delegation result is not completed")
        if decision not in {"ACCEPT", "REWORK", "REJECT"}:
            raise ValueError(f"unsupported review decision: {decision}")
        state = {"ACCEPT": "ACCEPTED", "REWORK": "REWORK", "REJECT": "REJECTED"}[decision]
        updated = replace(result, review_state=state)
        self._requests[request_id] = updated
        return updated

