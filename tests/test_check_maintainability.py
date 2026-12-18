"""The maintainability-index gate (scripts/check_maintainability.py) fails make check
when any file under app/, demo/ or scripts/ drops below the MI threshold."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_maintainability.py"


def run_gate(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=ROOT)


def test_trivially_simple_file_passes(tmp_path: Path) -> None:
    simple = tmp_path / "simple.py"
    simple.write_text("def add(a, b):\n    return a + b\n")

    result = run_gate(str(tmp_path))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "simple.py" in result.stdout


def test_file_below_threshold_fails_and_is_named(tmp_path: Path) -> None:
    simple = tmp_path / "simple.py"
    simple.write_text("def add(a, b):\n    return a + b\n")

    # MI is capped at 100, so a threshold of 101 is unreachable for any file.
    result = run_gate("--min", "101", str(tmp_path))

    assert result.returncode == 1, result.stdout + result.stderr
    assert "simple.py" in result.stdout
    assert "below" in result.stdout


def test_repository_passes_default_threshold() -> None:
    result = run_gate()

    assert result.returncode == 0, result.stdout + result.stderr
    assert "app/significance.py" in result.stdout


def test_nothing_to_measure_is_an_error_not_a_pass(tmp_path: Path) -> None:
    # A mistyped directory must not turn the gate into "OK: 0 files".
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "no_such_dir")], capture_output=True, text=True
    )
    assert result.returncode == 2
    assert "no Python files" in result.stderr
