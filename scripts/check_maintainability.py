"""Maintainability-index gate: radon MI for every .py file under app/, demo/, scripts/.

Prints "file  MI  rank" sorted from the least maintainable file up and exits 1
if any file is below the threshold. Paths given on the command line replace
the default directories (tests use this to check a temporary file).
"""

import argparse
import sys
from pathlib import Path

from radon.metrics import mi_rank, mi_visit

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIRS = ("app", "demo", "scripts")

# radon ranks MI as A (>= 20), B (10-19) and C (< 10). The gate holds every file
# at rank A: a drop to B is the first sign a module has become hard to change.
# Today's minimum is app/significance.py at ~33, so the gate has headroom.
MIN_MI = 20.0


def collect_files(roots: list[Path]) -> list[Path]:
    files: list[Path] = []
    for root in roots:
        candidates = [root] if root.is_file() else sorted(root.rglob("*.py"))
        for path in candidates:
            # Empty package markers carry no code; radon would score them 100.
            if path.name == "__init__.py" and not path.read_text().strip():
                continue
            files.append(path)
    return files


def measure(files: list[Path]) -> list[tuple[Path, float]]:
    scores = [(path, float(mi_visit(path.read_text(), multi=True))) for path in files]
    return sorted(scores, key=lambda item: item[1])


def display(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min", type=float, default=MIN_MI, dest="min_mi", help="lowest allowed MI")
    parser.add_argument("paths", nargs="*", type=Path, help="files or dirs (default: app demo scripts)")
    args = parser.parse_args(argv)

    roots = args.paths or [ROOT / name for name in DEFAULT_DIRS]
    files = collect_files(roots)
    if not files:
        print(f"no Python files under {' '.join(map(str, roots))}", file=sys.stderr)
        return 2
    scores = measure(files)

    width = max([len(display(path)) for path, _ in scores] + [4])
    print(f"{'file':<{width}}  {'MI':>6}  rank")
    for path, mi in scores:
        print(f"{display(path):<{width}}  {mi:>6.1f}  {mi_rank(mi)}")

    failing = [(path, mi) for path, mi in scores if mi < args.min_mi]
    for path, mi in failing:
        print(f"FAIL: {display(path)} MI {mi:.1f} is below {args.min_mi:g}")
    if failing:
        return 1
    print(f"OK: {len(scores)} files, all MI >= {args.min_mi:g}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
