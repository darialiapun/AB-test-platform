"""PreToolUse hook for the verifier role (.claude/agents/verifier.md).

Allowlist: the verifier may only run the checks and read-only git commands.
Anything else is blocked, so it cannot "fix" code or tests to make them pass.
Options are allowlisted too: pytest and git both have options that write files.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hook_input import block, tool_input  # noqa: E402

ROLE = "verifier"
MAKE_TARGETS = {
    "test",
    "test-perf",
    "test-ui",
    "test-determinism",
    "check",
    "lint",
    "typecheck",
    "mi",
    "security",
}
# One line, no chaining, redirection, substitution or quoting.
PLAIN_COMMAND = re.compile(r"[\w./:=,@^~\[\]\- ]+", re.ASCII)

PYTEST_FLAGS = re.compile(r"-[qvxs]+|-r\w+|--reverse|--lf|--tb=(short|long|line|no|auto)")
PYTEST_FLAGS_WITH_VALUE = {"-k", "-m"}
TEST_PATH = re.compile(r"tests(/[\w./\-]+)?(::[\w\[\]\-.:]+)?")

GIT_COMMANDS = {"diff", "status", "log", "show"}
GIT_FLAGS = re.compile(
    r"--|-s|-p|-w|-\d+|-U\d+|-n\d+|--stat|--numstat|--short|--oneline|--name-only|--name-status|--cached|--staged|--patch"
)


def pytest_problem(args: list[str]) -> str | None:
    rest = iter(args)
    for arg in rest:
        if arg in PYTEST_FLAGS_WITH_VALUE:
            next(rest, None)
        elif arg.startswith("-"):
            if not PYTEST_FLAGS.fullmatch(arg):
                return f"pytest option {arg} is not on the allowlist (some options write files)."
        elif ".." in arg or not TEST_PATH.fullmatch(arg):
            return f"only tests under tests/ may be run, not {arg}."
    return None


def git_problem(args: list[str]) -> str | None:
    if not args or args[0] not in GIT_COMMANDS:
        return "only git diff, status, log and show are allowed."
    for arg in args[1:]:
        if arg.startswith("-") and not GIT_FLAGS.fullmatch(arg):
            return f"git option {arg} is not on the allowlist (some options write files)."
    return None


def problem(command: str) -> str | None:
    if not PLAIN_COMMAND.fullmatch(command):
        return "no command chaining, redirection, substitution or line breaks; run one check at a time."
    match command.split():
        case ["make", target] if target in MAKE_TARGETS:
            return None
        case ["python3", "-m", "pytest", *args]:
            return pytest_problem(args)
        case ["git", *args]:
            return git_problem(args)
    return (
        "only the checks (make test, make check, python3 -m pytest ...) and git diff|status|log|show "
        "are allowed. Report problems instead of fixing them."
    )


reason = problem(tool_input(ROLE, "command"))
if reason:
    block(ROLE, reason)
