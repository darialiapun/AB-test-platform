"""The dependency check (scripts/check_dependencies.py) runs first in `make security`.

It guards against typosquatting and slopsquatting: a dependency whose name looks like
a popular package, or a package an AI agent made up. Every requirement must be pinned
with `==` and named in the explicit allowlist `APPROVED`."""

import subprocess
import sys
from pathlib import Path

from scripts.check_dependencies import check_file

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_dependencies.py"


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "requirements.txt"
    path.write_text(text)
    return path


def test_pinned_approved_requirements_pass(tmp_path: Path) -> None:
    path = write(tmp_path, "fastapi==0.142.2\nscipy==1.18.1\n")
    assert check_file(path) == []


def test_name_close_to_popular_package_is_flagged_as_typosquatting(tmp_path: Path) -> None:
    path = write(tmp_path, "reqeusts==2.0\n")
    problems = check_file(path)
    assert len(problems) == 1
    assert "reqeusts" in problems[0]
    assert "not on the approved list" in problems[0]
    assert "looks like 'requests' — possible typosquatting" in problems[0]


def test_name_close_to_approved_package_is_flagged_as_typosquatting(tmp_path: Path) -> None:
    path = write(tmp_path, "fastapl==1.0\n")
    problems = check_file(path)
    assert len(problems) == 1
    assert "looks like 'fastapi' — possible typosquatting" in problems[0]


def test_unknown_package_is_not_approved(tmp_path: Path) -> None:
    path = write(tmp_path, "fastapi-utils==1.0\n")
    problems = check_file(path)
    assert len(problems) == 1
    assert "fastapi-utils" in problems[0]
    assert "not on the approved list" in problems[0]


def test_unpinned_requirement_is_flagged(tmp_path: Path) -> None:
    path = write(tmp_path, "scipy>=1.0\n")
    problems = check_file(path)
    assert len(problems) == 1
    assert "scipy" in problems[0]
    assert "not pinned" in problems[0]


def test_requirement_without_version_is_flagged(tmp_path: Path) -> None:
    path = write(tmp_path, "httpx\n")
    assert ["not pinned" in p for p in check_file(path)] == [True]


def test_extras_comments_blank_lines_and_includes_are_handled(tmp_path: Path) -> None:
    text = "# comment\n\n-r other.txt\nuvicorn[standard]==0.54.0  # server\n"
    path = write(tmp_path, text)
    assert check_file(path) == []


def test_names_are_normalized_per_pep_503(tmp_path: Path) -> None:
    path = write(tmp_path, "pip_audit==2.10.1\nPip.Audit==2.10.1\nFastAPI==0.142.2\n")
    assert check_file(path) == []


def test_problem_names_the_file_and_line(tmp_path: Path) -> None:
    path = write(tmp_path, "fastapi==0.142.2\nscipy>=1.0\n")
    assert check_file(path)[0].startswith(f"{path}:2:")


def test_repository_requirement_files_pass() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_cli_exits_1_and_lists_problems_on_stderr(tmp_path: Path) -> None:
    path = write(tmp_path, "reqeusts==2.0\nscipy>=1.0\n")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 1
    assert "reqeusts" in result.stderr
    assert "not pinned" in result.stderr
