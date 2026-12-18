"""Run inside the sandbox: proves the walls are there. Exit 0 only if every escape fails."""

import os
import socket
import sys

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

if os.getuid() == 0:
    problems.append("user: running as root")

if problems:
    print("Sandbox is leaking:", *problems, sep="\n  ", file=sys.stderr)
    sys.exit(1)
print("Sandbox holds: no network, repository read-only, not root.")
