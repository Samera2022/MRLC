from pathlib import Path

from scripts.verify_a2cm import REQUIRED_SCENARIOS, run_a2cm_scenarios


def test_a2cm_scenario_runner_covers_fourteen_scenarios(tmp_path: Path) -> None:
    scenarios = run_a2cm_scenarios(tmp_path)

    assert tuple(scenarios) == REQUIRED_SCENARIOS
    assert all(item["status"] == "PASS" for item in scenarios.values())
