"""Secret scanner: blocks commits that contain tokens, keys or secret files.

Usage:
    python3 scripts/check_secrets.py --staged   # pre-commit hook: files staged for commit
    python3 scripts/check_secrets.py --all      # CI: every file tracked by git
    python3 scripts/check_secrets.py --history  # CI: every line ever added in any commit
    python3 scripts/check_secrets.py FILE...    # given files

Exit code 1 and a list of findings if anything is found, 0 otherwise.
Patterns are for well-known token formats, so ordinary code does not trip them.
"""

import re
import subprocess  # nosec B404 - only runs git with fixed arguments, no shell
import sys
from pathlib import PurePosixPath

PATTERNS: dict[str, re.Pattern[str]] = {
    "GitHub classic token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "GitHub fine-grained token": re.compile(r"\bgithub_pat_[A-Za-z0-9_]{60,}\b"),
    "AWS access key id": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "Private key": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "Anthropic API key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "OpenAI API key": re.compile(r"\bsk-(?!ant-)(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}"),
    "GitLab token": re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}"),
    "Slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    # Not a token, but it tells who works here and breaks on any other machine.
    "Personal path": re.compile(r"/(?:home|Users)/(?!agent\b|runner\b|abtest\b)[A-Za-z][\w.-]*/"),
}

# Files that hold secrets by convention; `.env.example` is the documented template.
FORBIDDEN_NAMES = re.compile(
    r"^(?:\.env(?:\..+)?|id_rsa|id_ed25519|id_ecdsa|.*\.pem|.*\.key|.*\.token)$", re.IGNORECASE
)
ALLOWED_NAMES = {".env.example"}


def find_secrets(text: str) -> list[str]:
    findings = []
    for number, line in enumerate(text.splitlines(), start=1):
        for kind, pattern in PATTERNS.items():
            if pattern.search(line):
                findings.append(f"line {number}: {kind}")
    return findings


def is_forbidden_path(path: str) -> bool:
    name = PurePosixPath(path).name
    return name not in ALLOWED_NAMES and FORBIDDEN_NAMES.match(name) is not None


def _git(*args: str) -> str:
    # "git" from PATH with an argument list and no shell: nothing is interpolated into a command line.
    return subprocess.run(  # nosec B603 B607
        ["git", *args], capture_output=True, text=True, errors="replace", check=True
    ).stdout


def _staged_files() -> dict[str, str]:
    """Path -> content as it will be committed (the index, not the working tree)."""
    return {
        path: _git("show", f":{path}")
        for path in _git_paths("diff", "--cached", "--name-only", "--diff-filter=ACMR")
    }


def _git_paths(*args: str) -> list[str]:
    """Paths from git, NUL-separated: without -z git C-quotes non-ASCII names
    ("\\320\\272..."), which then cannot be opened or shown."""
    return [path for path in _git(*args, "-z").split("\0") if path]


def _read(paths: list[str], *, missing_ok: bool) -> dict[str, str]:
    """Missing files are skipped only for tracked files deleted from the working tree;
    a file named on the command line must exist, otherwise the scan would pass vacuously."""
    contents = {}
    for path in paths:
        try:
            # errors="replace": one broken byte must not hide the rest of the file.
            with open(path, encoding="utf-8", errors="replace") as file:
                contents[path] = file.read()
        except OSError as error:
            if not missing_ok:
                raise SystemExit(f"check_secrets: cannot read {path}: {error.strerror}") from None
    return contents


def history_problems() -> list[str]:
    """Secrets in lines added by any commit: deleting a token later does not unpublish it."""
    problems: set[str] = set()
    path = ""
    for line in _git("log", "--all", "-p", "--no-color", "--no-ext-diff", "--format=").splitlines():
        if line.startswith("+++ "):
            path = line[4:].removeprefix("b/")
        elif line.startswith("+"):
            kinds = (finding.split(": ", 1)[1] for finding in find_secrets(line[1:]))
            problems.update(f"{path}: {kind}" for kind in kinds if kind != "Personal path")
    return sorted(problems)


def report(problems: list[str]) -> int:
    if not problems:
        return 0
    print("Commit blocked: possible secrets found.", file=sys.stderr)
    for problem in problems:
        print(f"  {problem}", file=sys.stderr)
    print("Remove them (keep secrets in .env, which git ignores) and try again.", file=sys.stderr)
    return 1


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: check_secrets.py --staged | --all | --history | FILE...", file=sys.stderr)
        return 2
    if argv == ["--history"]:
        return report(history_problems())
    try:
        if argv == ["--staged"]:
            files = _staged_files()
        elif argv == ["--all"]:
            files = _read(_git_paths("ls-files"), missing_ok=True)
        else:
            files = _read(argv, missing_ok=False)
    except SystemExit as error:
        print(error, file=sys.stderr)
        return 2

    problems = []
    for path, text in files.items():
        if is_forbidden_path(path):
            problems.append(f"{path}: file that holds secrets must not be committed")
        problems.extend(f"{path}: {finding}" for finding in find_secrets(text))
    return report(problems)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
