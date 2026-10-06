from pathlib import Path
import runpy


def test_prd_directory_skeleton_exists() -> None:
    script = Path(__file__).parents[1] / "scripts" / "verify-structure"
    namespace = runpy.run_path(str(script))
    assert namespace["main"]() == 0
