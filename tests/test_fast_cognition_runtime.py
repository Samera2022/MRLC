from __future__ import annotations

from dataclasses import dataclass

from gateway.ccr.providers.openai_compatible import ProviderRequest, ProviderResponse
from infra.scheduler import Scheduler
from runtime.fast_cognition import FastCognitionService


@dataclass
class _Provider:
    calls: list[ProviderRequest]

    def invoke(self, request: ProviderRequest) -> ProviderResponse:
        self.calls.append(request)
        return ProviderResponse(
            request.invocation_id,
            "provider-1",
            request.model,
            "candidate",
            None,
            "stop",
            5,
            2,
            7,
        )


def test_fast_cognition_uses_slot_and_returns_candidate_only() -> None:
    scheduler = Scheduler(capacity=2)
    provider = _Provider([])
    service = FastCognitionService(scheduler, provider, model="strata/local-176b")

    result = service.invoke(
        project_id="prj_one",
        parent_session_id="ses_parent",
        invocation_id="inv_fast",
        prompt="classify",
        now=10,
    )

    assert result.candidate_only is True
    assert result.content == "candidate"
    assert result.resource_domain == "local_176b"
    assert result.fencing_token == 1
    assert result.usage_total == 7
    assert scheduler.slot_state(result.session_id) == "NONE"
    assert scheduler.task_state(result.session_id) == "COMPLETED"
    assert len(provider.calls) == 1
