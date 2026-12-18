#!/bin/sh
# Start the service on $PORT (8000 by default), never as root.
# A hosting disk is mounted at /data as root: when the container is started as root,
# hand /data over to the service user, then drop root for good.
set -eu
if [ "$(id -u)" = "0" ]; then
    chown -R abtest /data
    exec setpriv --reuid=abtest --regid=abtest --init-groups --no-new-privs "$0"
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
