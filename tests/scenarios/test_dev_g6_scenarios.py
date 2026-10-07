from pathlib import Path

from scripts.verify_dev import REQUIRED_SCENARIOS, run_dev_scenarios, validate_dev_gate


ROOT = Path(__file__).parents[2]


def passing_scenarios() -> dict[str, dict[str, object]]:
    return {
        scenario: {"status": "PASS", "evidence": [f"art-{index}"]}
        for index, scenario in enumerate(REQUIRED_SCENARIOS, start=1)
    }


def test_dev_gate_requires_all_thirteen_scenarios_and_both_workers(tmp_path: Path) -> None:
    live_workers = {
        "codex": {"status": "PASS", "artifact": "codex.json"},
        "dsh": {"status": "PASS", "artifact": "dsh.json"},
    }

    result = validate_dev_gate(
        scenarios=passing_scenarios(),
        live_workers=live_workers,
        core_coding_logic=(),
    )

    assert result["status"] == "PASS"
    assert result["scenario_count"] == 13


def test_dev_gate_rejects_partial_scenario_matrix() -> None:
    scenarios = passing_scenarios()
    scenarios.pop("pm_rework")

    result = validate_dev_gate(
        scenarios=scenarios,
        live_workers={
            "codex": {"status": "PASS", "artifact": "codex.json"},
            "dsh": {"status": "PASS", "artifact": "dsh.json"},
        },
        core_coding_logic=(),
    )

    assert result["status"] == "FAIL"
    assert "pm_rework" in result["failures"]


def test_dev_gate_rejects_coding_logic_in_runtime_core() -> None:
    result = validate_dev_gate(
        scenarios=passing_scenarios(),
        live_workers={
            "codex": {"status": "PASS", "artifact": "codex.json"},
            "dsh": {"status": "PASS", "artifact": "dsh.json"},
        },
        core_coding_logic=("runtime/core/coding_task.py",),
    )

    assert result["status"] == "FAIL"
    assert "runtime core contains coding-specific logic" in result["failures"]


def test_local_dev_scenario_runner_executes_complete_matrix(tmp_path: Path) -> None:
    scenarios = run_dev_scenarios(ROOT, tmp_path)

    assert tuple(scenarios) == REQUIRED_SCENARIOS
    assert all(item["status"] == "PASS" for item in scenarios.values())
    assert all(item["evidence"] for item in scenarios.values())
