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


def _failed_probe(probe: str, stderr: str, image: str) -> Readiness:
    """Keep local paths and endpoints out of run reports and video captions."""
    error = stderr.lower()
    if probe == "docker image inspect" and ("no such image" in error or "no such object" in error):
        if image == DEFAULT_IMAGE:
            return Readiness(False, f"the sandbox image {image} is not built", "make sandbox")
        return Readiness(False, "the configured sandbox image is missing",
                         "build the custom image locally or check SHOWCASE_SANDBOX_IMAGE")
    for line in error.splitlines():
        if "permission denied" not in line and "access is denied" not in line:
            continue
        if "config.json" in line or "loading config file" in line:
            return Readiness(False, "Docker cannot read its CLI configuration",
                             "check access to Docker's config.json and retry docker info")
        return Readiness(False, "access to Docker was denied",
                         "check Docker permissions for this account and retry docker info")
    if probe == "docker image inspect":
        return Readiness(False, "Docker could not inspect the sandbox image",
                         "check docker info and run docker image inspect for the configured image")
    return Readiness(False, "cannot reach the Docker daemon",
                     "check the Docker context and start Docker Desktop or the Docker service")


def sandbox_ready(image: str = DEFAULT_IMAGE,
                  which: Callable[[str], str | None] = shutil.which,
                  runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                  ) -> Readiness:
    """Check, cheapest first, that a sandboxed run is possible. Never raises."""
    if not which("docker"):
        return Readiness(False, "docker is not installed",
                         "install Docker Desktop (Windows/macOS) or docker.io (Linux)")
    checks = (
        ("docker info", ["docker", "info", "--format", "{{.ServerVersion}}"]),
        ("docker image inspect", ["docker", "image", "inspect", image]),
    )
    for probe, args in checks:
        try:
            done = runner(args, capture_output=True, text=True, errors="replace",
                          timeout=_CHECK_TIMEOUT)
        except subprocess.TimeoutExpired:
            return Readiness(False, f"{probe} timed out after {_CHECK_TIMEOUT}s",
                             "wait for Docker to respond to docker info and try again")
        except OSError:
            return Readiness(False, "could not start the Docker CLI",
                             "check that docker --version runs from this account")
        if done.returncode != 0:
            return _failed_probe(probe, done.stderr or "", image)
    return Readiness(True, "ready")
