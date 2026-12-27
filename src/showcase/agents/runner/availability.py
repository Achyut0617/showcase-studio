"""Can we run anything for real? Docker installed, its daemon up, the sandbox image built."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

DEFAULT_IMAGE = "showcase-sandbox:base"
_CHECK_TIMEOUT = 20


@dataclass(frozen=True)
class Readiness:
    ok: bool
    reason: str  # why not, or "ready"
    fix: str = ""  # one command or step that would make it ready


def _access_issue(stderr: str) -> Readiness | None:
    """Keep local paths and endpoints out of run reports and video captions."""
    for line in stderr.lower().splitlines():
        if "permission denied" not in line and "access is denied" not in line:
            continue
        if "config.json" in line or "loading config file" in line:
            return Readiness(False, "Docker cannot read its CLI configuration",
                             "check access to Docker's config.json and retry docker info")
        return Readiness(False, "access to Docker was denied",
                         "check Docker permissions for this account and retry docker info")
    return None


def sandbox_ready(image: str = DEFAULT_IMAGE,
                  which: Callable[[str], str | None] = shutil.which,
                  runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                  ) -> Readiness:
    """Check, cheapest first, that a sandboxed run is possible. Never raises."""
    if not which("docker"):
        return Readiness(False, "docker is not installed",
                         "install Docker Desktop (Windows/macOS) or docker.io (Linux)")
    checks = (
        (["docker", "info", "--format", "{{.ServerVersion}}"],
         "the Docker daemon is not running",
         "start Docker Desktop, or: sudo systemctl start docker"),
        (["docker", "image", "inspect", image],
         f"the sandbox image {image} is not built", "make sandbox"),
    )
    for args, reason, fix in checks:
        try:
            done = runner(args, capture_output=True, text=True, errors="replace",
                          timeout=_CHECK_TIMEOUT)
        except subprocess.TimeoutExpired:
            probe = "docker info" if args[1] == "info" else "docker image inspect"
            return Readiness(False, f"{probe} timed out after {_CHECK_TIMEOUT}s",
                             "wait for Docker to respond to docker info and try again")
        except OSError:
            return Readiness(False, "could not start the Docker CLI",
                             "check that docker --version runs from this account")
        if done.returncode != 0:
            return _access_issue(done.stderr or "") or Readiness(False, reason, fix)
    return Readiness(True, "ready")
