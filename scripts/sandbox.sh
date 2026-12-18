#!/bin/sh
# Run a command in the agent sandbox: no network, repository read-only,
# no Linux capabilities, no privilege escalation, non-root, writable /tmp only.
#   sh scripts/sandbox.sh python3 -m pytest -m "not perf"
set -eu
cd "$(dirname "$0")/.."   # repository root, whatever the caller's directory
IMAGE=ab-test-sandbox
NETWORK=${SANDBOX_NETWORK:-none}   # the probe's red run sets this to "bridge"

docker build -q -t "$IMAGE" -f sandbox/Dockerfile . >/dev/null
exec docker run --rm \
    --network "$NETWORK" \
    --read-only --tmpfs /tmp:rw,size=512m \
    --cap-drop ALL --security-opt no-new-privileges \
    --memory 2g --pids-limit 256 \
    -v "$(pwd)":/work:ro -w /work \
    "$IMAGE" "$@"
