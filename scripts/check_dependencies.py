"""Dependency check against typosquatting and slopsquatting.

A typosquat is a package whose name looks like a popular one (`reqeusts`); a slopsquat is
a package name an AI agent made up and someone then registered. Both get in through a
requirements file, so every requirement must be:

1. pinned with `==` (what was reviewed is what gets installed);
2. named in the explicit allowlist `APPROVED` below.

Adding a dependency means editing `APPROVED` on purpose, in the same commit.

Usage:
    python3 scripts/check_dependencies.py            # requirements.txt and requirements-dev.txt
    python3 scripts/check_dependencies.py FILE...    # given files

Exit code 1 and a list of problems on stderr if anything is found, 0 otherwise.
"""

import re
import sys
from pathlib import Path

# Direct dependencies of the project, PEP 503-normalized. Edit consciously.
APPROVED = frozenset(
    {
        "fastapi",
        "uvicorn",
        "pytest",
        "httpx",
        "scipy",
        "statsmodels",
        "ruff",
        "mypy",
        "hypothesis",
        "mutmut",
        "bandit",
        "pip-audit",
        "radon",
    }
)

# Very popular packages that typosquatters imitate, beyond the ones we use.
POPULAR = frozenset({"requests", "numpy", "pandas", "django", "flask", "urllib3", "setuptools", "pydantic"})

MAX_TYPO_DISTANCE = 2

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILES = (ROOT / "requirements.txt", ROOT / "requirements-dev.txt")

# name, optional [extras], then the rest (version specifier, markers).
REQUIREMENT = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(.*)$")
PINNED = re.compile(r"^==\s*[^\s,;=<>!~*]+$")


def normalize(name: str) -> str:
    """PEP 503: lowercase, runs of `-`, `_`, `.` become a single `-`."""
    return re.sub(r"[-_.]+", "-", name).lower()


def edit_distance(a: str, b: str) -> int:
    """Damerau-Levenshtein distance (optimal string alignment): insert, delete,
    substitute, or swap two adjacent characters - each costs 1."""
    rows = len(a) + 1
    cols = len(b) + 1
    d = [[0] * cols for _ in range(rows)]
    for i in range(rows):
        d[i][0] = i
    for j in range(cols):
        d[0][j] = j
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def lookalike(name: str) -> str | None:
    """The approved or popular package `name` is suspiciously close to, if any."""
    best: tuple[int, str] | None = None
    for known in sorted(APPROVED | POPULAR):
        distance = edit_distance(name, known)
        if 0 < distance <= MAX_TYPO_DISTANCE and (best is None or distance < best[0]):
            best = (distance, known)
    return best[1] if best else None


def check_line(line: str) -> list[str]:
    """Problems with one requirements line; empty for comments, blanks and `-r` includes."""
    line = line.split(" #", 1)[0].split("\t#", 1)[0].strip()
    if not line or line.startswith("#") or line.startswith(("-r ", "--requirement")):
        return []
    match = REQUIREMENT.match(line)
    if match is None:
        return [f"cannot parse requirement {line!r}"]
    raw_name, rest = match.groups()
    name = normalize(raw_name)
    specifier = rest.split(";", 1)[0].strip()

    problems = []
    if not PINNED.match(specifier):
        problems.append(f"{name}: not pinned with '==' ({specifier or 'no version'})")
    if name not in APPROVED:
        message = f"{name}: not on the approved list (scripts/check_dependencies.py APPROVED)"
        similar = lookalike(name)
        if similar is not None:
            message += f"; looks like '{similar}' — possible typosquatting"
        problems.append(message)
    return problems


def check_file(path: Path) -> list[str]:
    problems = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        problems.extend(f"{path}:{number}: {problem}" for problem in check_line(line))
    return problems


def main(argv: list[str]) -> int:
    paths = [Path(arg) for arg in argv] or list(DEFAULT_FILES)
    problems = [problem for path in paths for problem in check_file(path)]
    if problems:
        print("Dependency check failed:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 1
    print(f"Dependency check passed: {len(paths)} file(s), all pinned and approved.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
