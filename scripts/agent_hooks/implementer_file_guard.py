"""PreToolUse hook for Read, Edit and Write of the implementer role (.claude/agents/implementer.md).

The implementer may not edit its own hooks, the security checks, CI or agent settings (that would be
an escape from its trust boundary), nor anything outside the project, and may not touch .env at all.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from _hook_input import block, tool_call, tool_input  # noqa: E402
from _protected import PROTECTED, SECRET  # noqa: E402

ROLE = "implementer"
ROOT = Path(__file__).resolve().parents[2]

call = tool_call(ROLE)
# resolve(): `app/../scripts/...` and symlinks are judged by where they really lead.
target = (ROOT / tool_input(ROLE, "file_path", call)).resolve()

if SECRET.search(target.as_posix()):
    block(ROLE, ".env holds secrets: do not read or change it, use .env.example.")
if call.get("tool_name") != "Read":
    if not target.is_relative_to(ROOT):
        block(ROLE, "only files inside the project may be changed.")
    if PROTECTED.search(target.relative_to(ROOT).as_posix()):
        block(ROLE, "hooks, security checks, CI and agent settings are changed by the owner.")
