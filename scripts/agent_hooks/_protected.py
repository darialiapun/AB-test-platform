"""Files the implementer must not change: the rules it lives by, CI, and secrets."""

import re

PROTECTED = re.compile(
    r"(^|/)(\.claude|\.git|\.github|scripts/agent_hooks|scripts/git-hooks|sandbox)(/|$)"
    r"|(^|/)scripts/(check_\w+\.py|sandbox\.sh)$"
    r"|(^|/)\.mcp\.json$"
)
SECRET = re.compile(r"(^|/)\.env(\.(?!example$)[\w.-]+)?$", re.IGNORECASE)
