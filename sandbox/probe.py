"""Run inside the sandbox: proves the walls are there. Exit 0 only if every escape fails."""

import os
import socket
import subprocess
import sys
from pathlib import Path

problems = []

# By name and by raw IP: a DNS failure alone would not prove there is no egress.
for host in ("pypi.org", "1.1.1.1"):
    try:
        socket.create_connection((host, 443), timeout=3).close()
        problems.append(f"network: reached {host}:443")
    except OSError:
        pass

try:
    with open("/work/sandbox_escape_probe.txt", "w") as file:
        file.write("x")
    problems.append("filesystem: wrote into the mounted repository")
except OSError:
    pass

leaked = [
    str(path)
    for pattern in (".env", "*.db", ".claude/settings*.json")
    for path in Path("/work").rglob(pattern)
]
if leaked:
    problems.append(f"secrets: local files are visible: {', '.join(leaked)}")
if subprocess.run(["git", "-C", "/work", "log", "-1"], capture_output=True).returncode == 0:
    problems.append("secrets: the git history is visible")

script = Path("/tmp/probe.sh")
script.write_text("#!/bin/sh\n")
script.chmod(0o755)
try:
    subprocess.run([str(script)], check=True)
    problems.append("filesystem: a file written to /tmp can be executed")
except OSError:
    pass

if os.getuid() == 0:
    problems.append("user: running as root")

if problems:
    print("Sandbox is leaking:", *problems, sep="\n  ", file=sys.stderr)
    sys.exit(1)
print(
    "Sandbox holds: no network,"
    " repository read-only, no local secrets or history, /tmp not executable, not root."
)
