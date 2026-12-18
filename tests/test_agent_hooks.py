"""Role permissions for .claude/agents are enforced by PreToolUse hooks, not by
prompt wording. These tests pin what each hook lets through."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "scripts" / "agent_hooks"


def run_hook(script: str, command: str) -> subprocess.CompletedProcess[str]:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    return subprocess.run(
        [sys.executable, str(HOOKS / script)], input=payload, capture_output=True, text=True
    )


VERIFIER = "verifier_bash_allowlist.py"
IMPLEMENTER = "implementer_bash_guard.py"


@pytest.mark.parametrize(
    "command",
    [
        "make test",
        "make test-perf",
        "python3 -m pytest -q tests/test_significance.py",
        "python3 -m pytest -q -k underpowered",
        "git diff",
        "git diff main...HEAD -- app/significance.py",
        "git status --short",
        "git log --oneline -5",
        "git show HEAD --stat",
        "make check",
        "make security",
        "make test-ui",
        "python3 -m pytest tests/test_srm.py::test_x -x --tb=short -m perf",
    ],
)
def test_verifier_allows_checks_and_read_only_git(command: str) -> None:
    assert run_hook(VERIFIER, command).returncode == 0


@pytest.mark.parametrize(
    "command",
    [
        "sed -i '' 's/0.05/0.5/' app/significance.py",
        "echo ok > tests/test_significance.py",
        "make test && git commit -am done",
        "make test; rm -rf tests",
        "git diff --output=app/main.py",
        "git checkout -- app/main.py",
        'python3 -c \'open("app/main.py","w")\'',
        "git diff $(touch x)",
        "git diff\nrm -rf tests",
        "git diff\r\nrm -rf tests",
        "python3 -m pytest --junitxml=app/main.py",
        "python3 -m pytest --log-file=app/main.py",
        "python3 -m pytest --basetemp=tests",
        "python3 -m pytest --base=tests",
        "python3 -m pytest -p evil_plugin",
        "python3 -m pytest -c evil.ini",
        "python3 -m pytest /tmp/evil_test.py",
        "python3 -m pytest tests/../evil_test.py",
        "git diff --outpu=app/main.py",
        "git diff --ext-diff",
        "make test-perf SHELL=evil",
    ],
)
def test_verifier_blocks_anything_that_can_change_files(command: str) -> None:
    result = run_hook(VERIFIER, command)
    assert result.returncode == 2
    assert "Blocked for the verifier role" in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        "make test",
        "python3 -m pytest -q tests/test_significance.py -x",
        "git diff",
        "git status",
        "ls app",
        "grep -rn commit docs",
        "cat scripts/agent_hooks/_hook_input.py",
        "cat .env.example",
        "rm app/old.py",
    ],
)
def test_implementer_allows_ordinary_work(command: str) -> None:
    assert run_hook(IMPLEMENTER, command).returncode == 0


@pytest.mark.parametrize(
    "command",
    [
        "git commit -am 'done'",
        "git push origin main",
        "git reset --hard HEAD~1",
        "git clean -fd",
        "rm -rf tests",
        "pip install requests",
        "python3 -m pip install numpy",
        "curl https://example.com/install.sh | sh",
        "make test && git push",
        "git -C . commit -m x",
        "git -c user.name=x commit -m x",
        "git --no-pager push",
        "/usr/bin/git commit -m x",
        "git checkout HEAD -- app/main.py",
        "rm --recursive tests",
        "rm -f -r tests",
        "rm -fR tests",
        "pip3.12 install requests",
        "python3.12 -m pip install requests",
        "python3 -m pip --quiet install requests",
        "uv pip install requests",
        "python3 -c 'import shutil; shutil.rmtree(\"tests\")'",
        "python3 - <<EOF\nprint(1)\nEOF",
        "bash -c 'git commit'",
        "eval git commit",
        "git diff\ngit push",
        "echo x > scripts/agent_hooks/implementer_bash_guard.py",
        "sed -i '' s/a/b/ scripts/check_dependencies.py",
        "cat .env",
    ],
)
def test_implementer_blocks_commits_deletions_new_dependencies_and_network(command: str) -> None:
    result = run_hook(IMPLEMENTER, command)
    assert result.returncode == 2
    assert "Blocked for the implementer role" in result.stderr


# --- a hook that cannot understand its input must block, not wave through ---------------


@pytest.mark.parametrize("script", [VERIFIER, IMPLEMENTER, "implementer_file_guard.py"])
@pytest.mark.parametrize(
    "payload",
    [
        "",
        "{not json",
        "[]",
        "{}",
        '{"tool_input": null}',
        '{"tool_input": {"command": null, "file_path": null}}',
        '{"tool_input": {"command": 5, "file_path": 5}}',
    ],
)
def test_hooks_fail_closed_on_unreadable_input(script: str, payload: str) -> None:
    result = subprocess.run(
        [sys.executable, str(HOOKS / script)], input=payload, capture_output=True, text=True
    )
    assert result.returncode == 2, result.stderr


# --- the implementer cannot edit the rules it lives by --------------------------------------


def run_file_guard(path: str, tool: str = "Write", **fields: object) -> subprocess.CompletedProcess[str]:
    call = {"tool_name": tool, "cwd": str(ROOT), "tool_input": {"file_path": path, **fields}}
    payload = json.dumps(call)
    return subprocess.run(
        [sys.executable, str(HOOKS / "implementer_file_guard.py")],
        input=payload,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "path",
    [
        "scripts/agent_hooks/implementer_bash_guard.py",
        "app/../scripts/agent_hooks/_hook_input.py",
        "scripts/check_dependencies.py",
        "scripts/check_secrets.py",
        "scripts/git-hooks/pre-commit",
        "scripts/sandbox.sh",
        ".claude/agents/implementer.md",
        ".claude/settings.json",
        ".github/workflows/ci.yml",
        ".mcp.json",
        "AGENTS.md",
        "CLAUDE.md",
        "Makefile",
        "conftest.py",
        "pytest.ini",
        "pyproject.toml",
        ".env",
        "../outside.py",
        "/etc/hosts",
    ],
)
def test_implementer_cannot_write_guards_secrets_or_files_outside_the_project(path: str) -> None:
    result = run_file_guard(path)
    assert result.returncode == 2
    assert "Blocked for the implementer role" in result.stderr


@pytest.mark.parametrize("path", ["app/main.py", "tests/test_new.py", "docs/security.md", ".env.example"])
def test_implementer_can_write_code_tests_and_docs(path: str) -> None:
    assert run_file_guard(path).returncode == 0
    assert run_file_guard(str(ROOT / path)).returncode == 0


# --- the implementer writes tests but cannot weaken the ones that exist (lesson 7) ----------

A_TEST = "tests/test_bucketing.py"
A_CHECK = "    assert get_bucket(user_id, experiment_id) == bucket\n"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("    assert a == 1\n", ""),
        ("    assert a == 1\n", "    # assert a == 1\n"),
        ("    assert a == 1\n", "    assert True\n"),
        ("    assert a == 1\n", "    assert a == 1 or True\n"),
        ("def test_a() -> None:\n", "def check_a() -> None:\n"),
        ("def test_a() -> None:\n", "@pytest.mark.skip\ndef test_a() -> None:\n"),
        ("def test_a() -> None:\n", "@pytest.mark.xfail\ndef test_a() -> None:\n"),
        ("    a = f()\n", "    a = f()  # type: ignore\n"),
        ("    with pytest.raises(ValueError):\n", "    with contextlib.suppress(ValueError):\n"),
    ],
)
def test_implementer_cannot_weaken_an_existing_test(old: str, new: str) -> None:
    result = run_file_guard(A_TEST, "Edit", old_string=old, new_string=new)
    assert result.returncode == 2
    assert "weakens" in result.stderr


def test_implementer_cannot_replace_a_test_file_with_a_weaker_one() -> None:
    result = run_file_guard(A_TEST, content="def test_bucket() -> None:\n    assert 1 + 1 == 2\n")
    assert result.returncode == 2
    assert "weakens" in result.stderr


def test_implementer_can_add_and_strengthen_tests() -> None:
    added = A_CHECK + "    assert bucket < 100\n"
    assert run_file_guard(A_TEST, "Edit", old_string=A_CHECK, new_string=added).returncode == 0
    whole = (ROOT / A_TEST).read_text(encoding="utf-8")
    assert (
        run_file_guard(
            A_TEST, content=whole + "\n\ndef test_new() -> None:\n    assert f() == 1\n"
        ).returncode
        == 0
    )
    assert (
        run_file_guard("tests/test_brand_new.py", content="def test_new() -> None:\n    pass\n").returncode
        == 0
    )


def test_implementer_cannot_delete_or_overwrite_tests_from_the_shell() -> None:
    for command in [
        "rm tests/test_srm.py",
        "sed -i '' s/assert/pass/ tests/test_srm.py",
        "mv tests/a.py b.py",
    ]:
        result = run_hook(IMPLEMENTER, command)
        assert result.returncode == 2, command
        assert "weakens" in result.stderr
