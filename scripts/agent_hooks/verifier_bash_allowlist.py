"""PreToolUse hook for the verifier role (.claude/agents/verifier.md).

Allowlist: the verifier may only run the checks and read-only git commands.
Anything else is blocked, so it cannot "fix" code or tests to make them pass.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hook_input import bash_command, block  # noqa: E402

SAFE_ARGS = r"[\w./:=,\-\s]*"
ALLOWED = [
    r"make (test|test-perf)",
    rf"python3 -m pytest{SAFE_ARGS}",
    rf"git (diff|status|log|show){SAFE_ARGS}",
]
SHELL_METACHARS = re.compile(r"[;&|<>`$()\\'\"]")

command = bash_command()
if SHELL_METACHARS.search(command):
    block("verifier", "no command chaining, redirection or substitution; run one check at a time.")
if "--output" in command:
    block("verifier", "git --output writes files.")
if not any(re.fullmatch(pattern, command) for pattern in ALLOWED):
    block(
        "verifier",
        "only `make test`, `make test-perf`, `python3 -m pytest ...` and "
        "`git diff|status|log|show` are allowed. Report problems instead of fixing them.",
    )
sys.exit(0)
