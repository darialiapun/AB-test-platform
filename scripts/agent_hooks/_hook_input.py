import json
import sys


def bash_command() -> str:
    """Command of the Bash tool call from the PreToolUse hook input on stdin."""
    data = json.load(sys.stdin)
    return (data.get("tool_input") or {}).get("command", "").strip()


def block(role: str, reason: str) -> None:
    print(f"Blocked for the {role} role: {reason}", file=sys.stderr)
    sys.exit(2)
