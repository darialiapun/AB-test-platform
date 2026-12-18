"""Secret scanner: blocks commits that contain tokens, keys or secret files.

Usage:
    python3 scripts/check_secrets.py --staged   # pre-commit hook: files staged for commit
    python3 scripts/check_secrets.py --all      # CI: every file tracked by git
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
    "Slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
}

# Files that hold secrets by convention; `.env.example` is the documented template.
FORBIDDEN_NAMES = re.compile(r"^(?:\.env(?:\..+)?|id_rsa|id_ed25519|id_ecdsa|.*\.pem|.*\.key)$")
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
            with open(path, encoding="utf-8") as file:
                contents[path] = file.read()
        except UnicodeDecodeError:
            contents[path] = ""  # binary: only the file name is checked
        except OSError as error:
            if not missing_ok:
                raise SystemExit(f"check_secrets: cannot read {path}: {error.strerror}") from None
    return contents


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: check_secrets.py --staged | --all | FILE...", file=sys.stderr)
        return 2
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

    if problems:
        print("Commit blocked: possible secrets found.", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("Remove them (keep secrets in .env, which git ignores) and try again.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
