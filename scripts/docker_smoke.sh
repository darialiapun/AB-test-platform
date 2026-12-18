#!/bin/sh
# Build the image, start it, and walk the main scenario through HTTP:
# health -> create experiment -> variant -> event -> results. Fails on the first error.
set -eu
IMAGE=ab-test-platform:smoke
NAME=ab-test-smoke
PORT=${PORT:-8765}

docker build -q -t "$IMAGE" .
docker rm -f "$NAME" >/dev/null 2>&1 || true
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT
fail() { echo "Docker smoke test failed: $1" >&2; docker logs "$NAME" >&2 2>&1 || true; exit 1; }
docker run -d --name "$NAME" -p "127.0.0.1:$PORT:8000" "$IMAGE" >/dev/null

BASE="http://127.0.0.1:$PORT"
for _ in $(seq 1 30); do
    curl -fsS "$BASE/health" >/dev/null 2>&1 && break
    sleep 1
done
curl -fsS "$BASE/health" | grep -q '"ok"' || fail "service did not become healthy"

ID=$(curl -fsS -X POST "$BASE/experiments" -H 'Content-Type: application/json' \
    -d '{"name":"smoke","variants":[{"name":"control","weight":50},{"name":"treatment","weight":50}]}' |
    python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
curl -fsS "$BASE/experiments/$ID/variant?user_id=u1" | grep -q '"variant"'
curl -fsS -X POST "$BASE/events" -H 'Content-Type: application/json' \
    -d "{\"experiment_id\":\"$ID\",\"user_id\":\"u1\",\"event_type\":\"conversion\"}" >/dev/null
curl -fsS "$BASE/experiments/$ID/results" |
    python3 -c 'import json,sys; sys.exit(json.load(sys.stdin)["significance"] is None)' ||
    fail "results have no significance block"

# The process must not run as root: check the uid of PID 1 (uvicorn), not of an exec shell.
if [ "$(docker exec "$NAME" sh -c 'stat -c %u /proc/1')" = "0" ]; then
    fail "the service runs as root inside the container"
fi

# Again the way Railway starts it: the host picks PORT, the container starts as root
# and /data is a disk owned by root. The service must still write its database, not as root.
docker rm -f "$NAME" >/dev/null
docker run -d --name "$NAME" --user 0 -e PORT=9000 --tmpfs /data:mode=755 \
    -p "127.0.0.1:$PORT:9000" "$IMAGE" >/dev/null
for _ in $(seq 1 30); do
    curl -fsS "$BASE/health" >/dev/null 2>&1 && break
    sleep 1
done
curl -fsS "$BASE/health" | grep -q '"ok"' || fail "hosting mode: no answer on the port from PORT"
curl -fsS -X POST "$BASE/experiments" -H 'Content-Type: application/json' \
    -d '{"name":"smoke","variants":[{"name":"control","weight":50},{"name":"treatment","weight":50}]}' \
    >/dev/null || fail "hosting mode: cannot write to a disk owned by root"
if [ "$(docker exec "$NAME" sh -c 'stat -c %u /proc/1')" = "0" ]; then
    fail "hosting mode: the service runs as root"
fi

echo "Docker smoke test passed: $IMAGE serves the main scenario on port $PORT"
