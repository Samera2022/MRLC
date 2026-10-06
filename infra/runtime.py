from __future__ import annotations

from dataclasses import dataclass, replace
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class RoleDefinition:
    role_id: str
    capabilities: frozenset[str]
    permissions: frozenset[str]


@dataclass(frozen=True, slots=True)
class Profile:
    profile_id: str
    roles: dict[str, RoleDefinition]


@dataclass(frozen=True, slots=True)
class DelegationSpec:
    project_id: str
    parent_task_id: str
    owner_session_id: str
    executor_session_id: str
    relation_type: str
    return_contract: str


@dataclass(frozen=True, slots=True)
class Delegation:
    relation_id: str
    project_id: str
    parent_task_id: str
    owner_session_id: str
    executor_session_id: str
    relation_type: str
    return_contract: str
    state: str
    result: str | None = None


@dataclass(frozen=True, slots=True)
class AgentToolRequest:
    project_id: str
    requester_session_id: str
    capability: str
    input: dict[str, object]


@dataclass(frozen=True, slots=True)
class AgentToolResult:
    project_id: str
    capability: str
    output: dict[str, object]


class Runtime:
    def __init__(self, profile: Profile) -> None:
        self.profile = profile
        self._delegations: dict[str, Delegation] = {}
        self.project_state_writes: list[object] = []

    def delegate(self, spec: DelegationSpec) -> Delegation:
        if not spec.return_contract.strip():
            raise ValueError("delegation requires a return contract")
        owner = self.profile.roles.get("owner")
        if owner is None or "delegate" not in owner.permissions:
            raise PermissionError("owner lacks delegate authority")
        relation = Delegation(
            relation_id=f"rel_{uuid4().hex}",
            project_id=spec.project_id,
            parent_task_id=spec.parent_task_id,
            owner_session_id=spec.owner_session_id,
            executor_session_id=spec.executor_session_id,
            relation_type=spec.relation_type,
            return_contract=spec.return_contract,
            state="OPEN",
        )
        self._delegations[relation.relation_id] = relation
        return relation

    def complete(self, relation_id: str, result: str) -> Delegation:
        relation = self._get(relation_id)
        updated = replace(relation, state="WAIT_OWNER_REVIEW", result=result)
        self._delegations[relation_id] = updated
        return updated

    def review(self, relation_id: str, reviewer_session_id: str, decision: str) -> Delegation:
        relation = self._get(relation_id)
        if reviewer_session_id != relation.owner_session_id:
            raise PermissionError("only owner can review delegation")
        if relation.state != "WAIT_OWNER_REVIEW":
            raise ValueError("delegation is not ready for review")
        if not relation.result or relation.return_contract not in relation.result:
            raise ValueError("return contract is not satisfied")
        if decision not in {"ACCEPT", "REWORK"}:
            raise ValueError(f"unsupported review decision: {decision}")
        updated = replace(relation, state="ACCEPTED" if decision == "ACCEPT" else "REWORK")
        self._delegations[relation_id] = updated
        return updated

    def invoke_agent_tool(self, request: AgentToolRequest) -> AgentToolResult:
        return AgentToolResult(request.project_id, request.capability, {"accepted": True})

    def _get(self, relation_id: str) -> Delegation:
        try:
            return self._delegations[relation_id]
        except KeyError as error:
            raise KeyError(f"unknown delegation: {relation_id}") from error
