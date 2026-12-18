"""PreToolUse hook for the implementer role (.claude/agents/implementer.md).

Denylist: the implementer works freely, but commits, pushes, destructive git,
recursive deletion, new dependencies and network downloads stay with the owner.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hook_input import bash_command, block  # noqa: E402

DENIED = [
    (r"\bgit\s+(commit|push)\b", "commits and pushes are done by the owner after review."),
    (r"\bgit\s+(reset\s+--hard|clean|checkout\s+--|restore)\b", "destructive git commands lose work."),
    (r"\brm\s+-\w*r", "recursive deletion is not allowed."),
    (r"\bpip3?\s+install\b|-m\s+pip\s+install\b", "new dependencies need the owner's approval."),
    (r"\b(curl|wget)\b", "no network downloads."),
]

command = bash_command()
for pattern, reason in DENIED:
    if re.search(pattern, command):
        block("implementer", reason)
sys.exit(0)
