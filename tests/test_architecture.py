"""Rules about the repository itself that no other check enforces (lessons 7 and 12)."""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_ci_actions_are_pinned_by_commit() -> None:
    uses = [
        line.split("uses:")[1].split("#")[0].strip()
        for path in (ROOT / ".github" / "workflows").glob("*.yml")
        for line in path.read_text(encoding="utf-8").splitlines()
        if "uses:" in line
    ]
    assert uses
    assert [action for action in uses if not re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action)] == []


@pytest.mark.parametrize("dockerfile", ["Dockerfile", "sandbox/Dockerfile"])
def test_images_have_a_fixed_version_and_do_not_run_as_root(dockerfile: str) -> None:
    lines = (ROOT / dockerfile).read_text(encoding="utf-8").splitlines()
    images = [line.split()[1] for line in lines if line.startswith("FROM ")]
    users = [line.split()[1] for line in lines if line.startswith("USER ")]
    assert images and all(":" in image and not image.endswith(":latest") for image in images)
    assert users and users[-1] not in {"root", "0"}


# --- UI tests keep their three layers (lesson 11) ------------------------------------------

UI = ROOT / "tests" / "ui"


def test_only_the_controller_knows_the_browser_library() -> None:
    users = [
        p.name
        for p in sorted(UI.glob("*.py"))
        if re.search(r"^(from|import) playwright", p.read_text(encoding="utf-8"), re.M)
    ]
    assert users == ["controller.py"]


def test_every_action_of_a_ui_test_is_inside_a_named_step() -> None:
    loose = []
    for test in ast.parse((UI / "test_dashboard_ui.py").read_text(encoding="utf-8")).body:
        if not isinstance(test, ast.FunctionDef):
            continue
        steps = [line for line in test.body if isinstance(line, ast.With)]
        assert steps, test.name
        rest = [line for line in test.body if line not in steps]
        loose += [
            f"{test.name}:{line.lineno}"
            for line in rest
            if any(isinstance(n, ast.Call) for n in ast.walk(line))
        ]
        for block in steps:
            assert ast.unparse(block.items[0]).startswith("step("), f"{test.name}:{block.lineno}"
            assert len(block.body) == 1, f"{test.name}:{block.lineno}: one step, one call"
    assert loose == []


# --- tests that cannot fail -----------------------------------------------------------------


def _checks_something(test: ast.FunctionDef) -> bool:
    for node in ast.walk(test):
        if isinstance(node, ast.Assert) and not isinstance(node.test, ast.Constant):
            return True
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name in {"raises", "expect", "call_and_validate"} or name.startswith(
                ("assert_", "_assert", "check_")
            ):
                return True
    return False


def _switches_off(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr in {"skip", "skipif", "xfail", "importorskip"}
        and ast.unparse(node.value) in {"pytest", "pytest.mark"}
    )


def test_no_test_is_switched_off_or_empty() -> None:
    problems = []
    for path in sorted((ROOT / "tests").rglob("test_*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if _switches_off(node):
                problems.append(f"{path.name}: {ast.unparse(node)}")
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                problems += [] if _checks_something(node) else [f"{path.name}: {node.name} checks nothing"]
    assert problems == []
