#!/bin/sh
# Run a command in the agent sandbox: no network, no Linux capabilities, no privilege
# escalation, non-root, writable /tmp only, limited CPU, memory and processes.
#   sh scripts/sandbox.sh python3 -m pytest -m "not perf and not ui"
#
# The container sees a read-only COPY of the files git would commit, not the working directory:
# .env, the local database, the git history and agent settings never get inside.
set -eu
cd "$(dirname "$0")/.."   # repository root, whatever the caller's directory
IMAGE=ab-test-sandbox

COPY=$(mktemp -d)
trap 'rm -rf "$COPY"' EXIT INT TERM
git ls-files -z --cached --others --exclude-standard |
    python3 -c '
import pathlib, shutil, sys
for name in filter(None, sys.stdin.read().split("\0")):
    if pathlib.Path(name).is_file():  # a tracked file may be deleted from the working tree
        target = pathlib.Path(sys.argv[1], name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(name, target)
' "$COPY"
# Some tests list tracked files: a fresh repository has the same files and no history.
git -C "$COPY" init -q
git -C "$COPY" add -A
chmod -R a+rX "$COPY"

docker build -q -t "$IMAGE" -f sandbox/Dockerfile . >/dev/null
docker run --rm \
    --network none \
    --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=512m \
    --cap-drop ALL --security-opt no-new-privileges \
    --memory 2g --memory-swap 2g --cpus 2 --pids-limit 256 \
    -e AB_TEST_DB_PATH=/tmp/ab_test.db \
    -v "$COPY":/work:ro -w /work \
    "$IMAGE" "$@"
