"""Notices when an edit weakens existing tests: fewer tests or checks, more switches that turn them off.

It counts, it does not understand: a changed expected number or a wider tolerance passes. Those are
left to the verifier and the owner, who read the diff."""

import os
import re

TESTS = re.compile(r"(^|/)tests(/|$)")
TEST = re.compile(r"^\s*(async\s+)?def test_", re.MULTILINE)
ALWAYS_TRUE = r"(assert\s+(True|1)\b(?!\s*[=!<>+])|^\s*assert\b.*\bor\s+True\b)"
CHECK = re.compile(
    rf"^(?!\s*#)(?!\s*{ALWAYS_TRUE})(\s*assert\b|.*\b(expect|raises|assert_\w+)\()", re.MULTILINE
)
SWITCHED_OFF = re.compile(
    rf"\b(skip|skipif|xfail|importorskip)\b|type:\s*ignore|pragma:\s*no cover|{ALWAYS_TRUE}", re.MULTILINE
)
CHANGES_FILES = {"rm", "mv", "cp", "tee", "truncate", "dd", "unlink", "ln"}
WITH_IN_PLACE = {"sed", "gsed", "perl", "ruby"}

REASON = (
    "this weakens an existing test ({}). Fix the code instead; if the test itself is wrong, "
    "report it to the owner."
)


def _count(pattern: re.Pattern[str], text: str) -> int:
    return sum(1 for _ in pattern.finditer(text))


def weakening(before: str, after: str) -> str | None:
    if _count(TEST, after) < _count(TEST, before):
        return REASON.format("fewer tests")
    if _count(CHECK, after) < _count(CHECK, before):
        return REASON.format("fewer checks")
    if _count(SWITCHED_OFF, after) > _count(SWITCHED_OFF, before):
        return REASON.format("a check is switched off")
    return None


def shell_weakening(tokens: list[str]) -> str | None:
    """Existing tests are edited with Edit and Write, where the change can be compared."""
    program = os.path.basename(tokens[0])
    in_place = program in WITH_IN_PLACE and any(re.match(r"-\w*i|--in-place", token) for token in tokens[1:])
    changed = tokens[1:] if program in CHANGES_FILES or in_place else []
    changed += [target for sign, target in zip(tokens, tokens[1:], strict=False) if ">" in sign]
    if any(TESTS.search(os.path.normpath(path)) for path in changed):
        return REASON.format("files in tests/ are changed only with Edit and Write")
    return None
