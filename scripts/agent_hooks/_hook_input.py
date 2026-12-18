"""Shared by the PreToolUse hooks: reads the tool call from stdin and blocks with exit code 2.

Fail closed: Claude Code treats any exit code other than 2 as "go on", so input the hook
cannot read has to end in block(), never in a traceback (exit code 1)."""

import json
import sys
from typing import Any, NoReturn


def block(role: str, reason: str) -> NoReturn:
    print(f"Blocked for the {role} role: {reason}", file=sys.stderr)
    sys.exit(2)


def tool_call(role: str) -> dict[str, Any]:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        block(role, "the hook could not read the tool call.")
    if not isinstance(data, dict):
        block(role, "the hook could not read the tool call.")
    return data


def tool_input(role: str, field: str, data: dict[str, Any] | None = None) -> str:
    """A non-empty string field of `tool_input`; anything else is blocked."""
    values = (tool_call(role) if data is None else data).get("tool_input")
    value = values.get(field) if isinstance(values, dict) else None
    if not isinstance(value, str) or not value.strip():
        block(role, f"the tool call has no readable '{field}'.")
    return value.strip()
