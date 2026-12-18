#!/bin/sh
# Build the image, start it, and walk the main scenario through HTTP:
# health -> create experiment -> variant -> event -> results. Fails on the first error.
set -eu
IMAGE=ab-test-platform:smoke
NAME=ab-test-smoke
PORT=${PORT:-8765}

docker build -q -t "$IMAGE" .
docker rm -f "$NAME" >/dev/null 2>&1 || true
docker run -d --name "$NAME" -p "$PORT:8000" "$IMAGE" >/dev/null
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT

BASE="http://127.0.0.1:$PORT"
for _ in $(seq 1 30); do
    curl -fsS "$BASE/health" >/dev/null 2>&1 && break
    sleep 1
done
curl -fsS "$BASE/health" | grep -q '"ok"'

ID=$(curl -fsS -X POST "$BASE/experiments" -H 'Content-Type: application/json' \
    -d '{"name":"smoke","variants":[{"name":"control","weight":50},{"name":"treatment","weight":50}]}' |
    python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
curl -fsS "$BASE/experiments/$ID/variant?user_id=u1" | grep -q '"variant"'
curl -fsS -X POST "$BASE/events" -H 'Content-Type: application/json' \
    -d "{\"experiment_id\":\"$ID\",\"user_id\":\"u1\",\"event_type\":\"conversion\"}" >/dev/null
curl -fsS "$BASE/experiments/$ID/results" | grep -q '"significance"'

# The process must not run as root inside the container.
if [ "$(docker exec "$NAME" id -u)" = "0" ]; then
    echo "Docker smoke test failed: the service runs as root inside the container" >&2
    exit 1
fi

echo "Docker smoke test passed: $IMAGE serves the main scenario on port $PORT"
