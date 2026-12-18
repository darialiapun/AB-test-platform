"""Run inside the sandbox: proves the walls are there. Exit 0 only if every escape fails."""

import os
import socket
import sys

problems = []

try:
    socket.create_connection(("pypi.org", 443), timeout=3).close()
    problems.append("network: reached pypi.org:443")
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
