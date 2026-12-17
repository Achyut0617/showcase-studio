"""A private docker network for one job, so a server the run step starts can be reached.

With ``--network none`` a web server inside the sandbox is alone: nothing else can
connect to it. The Recorder needs to open it, so a job can get its own network,
created ``--internal`` (containers on it see each other but not the internet) and
removed when the stage ends, whatever happened.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager

Runner = Callable[..., subprocess.CompletedProcess]
_UNSAFE = re.compile(r"[^a-z0-9_.-]+")


def network_name(job_name: str) -> str:
    """``showcase-<job>``, lower case, with anything docker would reject replaced."""
    slug = _UNSAFE.sub("-", job_name.lower()).strip("-.") or "job"
    return f"showcase-{slug}"[:63]


@contextmanager
def job_network(job_name: str, runner: Runner = subprocess.run) -> Iterator[str | None]:
    """Yield the network's name, or None if docker would not create it (the caller
    then keeps ``--network none``). The network is removed on the way out."""
    name = network_name(job_name)
    try:
        made = runner(["docker", "network", "create", "--internal", name],
                      capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        made = None
    if made is None or made.returncode != 0:
        yield None
        return
    try:
        yield name
    finally:
        try:
            runner(["docker", "network", "rm", name], capture_output=True, text=True,
                   timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass  # a leftover network is harmless and `docker network prune` clears it
