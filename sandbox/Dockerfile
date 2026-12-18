# Sandbox for running the test suite and agent-written code (lessons 10 and 12).
# The repository is mounted read-only at run time; see scripts/sandbox.sh for the flags
# (--network none, --read-only, --cap-drop ALL, no-new-privileges, non-root).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

# git: tests list tracked files (secret scan of the repository).
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system safe.directory '*'

COPY requirements.txt requirements-dev.txt /tmp/req/
RUN pip install --no-cache-dir -r /tmp/req/requirements-dev.txt && rm -rf /tmp/req

RUN useradd --uid 1000 agent
USER agent
WORKDIR /work
