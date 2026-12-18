"""PreToolUse hook for the Bash tool of the implementer role (.claude/agents/implementer.md).

The implementer works freely, but commits, pushes, destructive git, recursive deletion,
new dependencies, network downloads and the guards themselves stay with the owner.

A denylist over shell text cannot be complete; it stops mistakes and the obvious ways around.
Code that nobody has read yet belongs in `make sandbox-test`, not here.
"""

import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hook_input import block, tool_input  # noqa: E402
from _protected import PROTECTED, SECRET  # noqa: E402
from _test_guard import shell_weakening  # noqa: E402

ROLE = "implementer"
GIT_OWNER_ONLY = {
    "commit",
    "push",
    "reset",
    "clean",
    "restore",
    "rebase",
    "merge",
    "config",
    "am",
    "apply",
    "rm",
    "mv",
}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
READ_ONLY = {"cat", "head", "tail", "less", "grep", "rg", "ls", "wc", "diff", "git", "make"}
SHELLS = {"sh", "bash", "zsh", "dash", "eval", "exec", "source", ".", "xargs", "env", "sudo"}
INLINE_CODE = "run code from a file under tests/ or scripts/, not inline: inline code cannot be checked."


def words(command: str) -> list[list[str]]:
    """The command split into simple commands, each a list of words."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    parts: list[list[str]] = [[]]
    for token in lexer:
        if re.fullmatch(r"[;&|()]+", token):
            parts.append([])
        else:
            parts[-1].append(token)
    return [part for part in parts if part]


def git_problem(args: list[str]) -> str | None:
    rest = iter(args)
    for arg in rest:
        if arg in GIT_OPTIONS_WITH_VALUE:
            next(rest, None)
        elif not arg.startswith("-"):
            if arg in GIT_OWNER_ONLY or (arg == "checkout" and "--" in args):
                return f"git {arg} is done by the owner after review."
            return None
    return None


def python_problem(args: list[str]) -> str | None:
    if "pip" in args and "install" in args:
        return "new dependencies need the owner's approval."
    if any(arg == "-" or re.fullmatch(r"-[A-Za-z]*c", arg) or "<<" in arg for arg in args[:2]):
        return INLINE_CODE
    return None


def simple_command_problem(tokens: list[str]) -> str | None:
    while tokens and re.fullmatch(r"\w+=.*", tokens[0]):  # FOO=1 command
        tokens = tokens[1:]
    if not tokens:
        return None
    program, args = os.path.basename(tokens[0]), tokens[1:]
    if program == "git":
        return git_problem(args)
    if program == "rm" and any(a == "--recursive" or re.fullmatch(r"-\w*[rR]\w*", a) for a in args):
        return "recursive deletion is not allowed."
    if re.fullmatch(r"python[\d.]*", program):
        return python_problem(args)
    if re.fullmatch(r"(pip[\d.]*|uv|pipx|poetry|conda|brew|npm)", program):
        return "new dependencies need the owner's approval."
    if program in {"curl", "wget", "nc", "ssh", "scp"}:
        return "no network downloads."
    if program in SHELLS:
        return INLINE_CODE
    return None


def protected_files_problem(tokens: list[str]) -> str | None:
    if any(SECRET.search(token) for token in tokens):
        return ".env holds secrets: do not read or change it, use .env.example."
    writes = os.path.basename(tokens[0]) not in READ_ONLY or any(">" in token for token in tokens)
    if writes and any(PROTECTED.search(os.path.normpath(token)) for token in tokens):
        return "hooks, security checks, CI and agent settings are changed by the owner."
    return None


command = tool_input(ROLE, "command")
try:
    simple_commands = words(command)
except ValueError:
    block(ROLE, "the command has unbalanced quotes, so it cannot be checked.")
if "`" in command or "$(" in command:
    block(ROLE, "no command substitution: the hook cannot see what it would run.")
for simple in simple_commands:
    reason = simple_command_problem(simple) or protected_files_problem(simple) or shell_weakening(simple)
    if reason:
        block(ROLE, reason)
