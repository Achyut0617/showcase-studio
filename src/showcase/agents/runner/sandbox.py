"""Build the locked-down `docker run` command that untrusted projects run inside."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_MEMORY = re.compile(r"[1-9][0-9]*[bkmg]?", re.IGNORECASE)


@dataclass(frozen=True)
class SandboxLimits:
    cpus: float = 2.0
    memory: str = "4g"
    pids: int = 256
    network: bool = False
    read_only: bool = True  # root filesystem; /tmp stays writable as a tmpfs
    tmp_size: str = "512m"  # size of the writable /tmp tmpfs

    def __post_init__(self) -> None:
        # Catch typos here: docker would otherwise fail late, or treat 0 as "no limit".
        if not self.cpus > 0:
            raise ValueError(f"cpus must be positive, got {self.cpus!r}")
        if self.pids < 1:
            raise ValueError(f"pids must be at least 1, got {self.pids!r}")
        if not _MEMORY.fullmatch(str(self.memory)):
            raise ValueError(f"memory must look like 512m or 4g, got {self.memory!r}")
        if not _MEMORY.fullmatch(str(self.tmp_size)):
            raise ValueError(f"tmp_size must look like 512m or 2g, got {self.tmp_size!r}")


def docker_run_args(
    image: str,
    input_dir: Path,
    command: list[str],
    limits: SandboxLimits = SandboxLimits(),  # noqa: B008 - frozen dataclass, safe default
    env: dict[str, str] | None = None,
) -> list[str]:
    """Return the argument list (never a shell string) for one sandboxed run.

    Only the job's input folder is mounted, at /work. Network is off unless
    ``limits.network`` is True. The container runs as the non-root ``runner``
    user with every capability dropped, on a read-only root filesystem
    unless ``limits.read_only`` is False. Only the variables in ``env`` are
    passed in; the host environment never leaks into the container.
    """
    args = ["docker", "run", "--rm"]
    if not limits.network:
        args += ["--network", "none"]
    if limits.read_only:
        args += ["--read-only", "--tmpfs", f"/tmp:rw,size={limits.tmp_size}"]
    for name, value in (env or {}).items():
        if not _ENV_NAME.fullmatch(name):
            raise ValueError(f"invalid environment variable name {name!r}")
        args += ["-e", f"{name}={value}"]
    args += [
        "--memory", limits.memory,
        "--cpus", str(limits.cpus),
        "--pids-limit", str(limits.pids),
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--user", "runner",
        "-v", f"{Path(input_dir).resolve()}:/work",
        "-w", "/work",
        image,
        *command,
    ]
    return args
