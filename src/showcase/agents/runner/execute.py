"""Run one planned step inside the sandbox and record what happened.

Each step is its own `docker run`. The time limit is enforced inside the
container with coreutils `timeout`, so a project that never exits (a web
server, say) is stopped there and no orphan container is left behind. Python
packages go to /work/.pyuser, on the mounted input folder, so what the install
step put there is still present for the run and test steps. The project itself
sits in /work/repo, so a ``.pyuser`` folder of its own is /work/repo/.pyuser and
can never mix with ours.
"""

from __future__ import annotations

import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from showcase.agents.runner.plan import PlannedStep
from showcase.agents.runner.redact import redact
from showcase.agents.runner.sandbox import SandboxLimits, docker_run_args

Runner = Callable[..., subprocess.CompletedProcess]

TIMEOUT_EXIT = 124  # what coreutils `timeout` returns when it stops the command
TAIL_LINES = 40
STEP_ENV = {
    "PYTHONUSERBASE": "/work/.pyuser",
    "PIP_USER": "1",
    "PATH": "/work/.pyuser/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    # A uid from the host has no home folder in the image, and the root filesystem is
    # read-only, so npm, git and pip would fail writing ~/. Point HOME at the tmpfs.
    "HOME": "/tmp",
    "CI": "1",  # many tools skip prompts and spinners when they see this
    "NO_COLOR": "1",
    # Quieter logs: no "new pip available", npm funding or audit notices, no prompts.
    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    "PIP_NO_INPUT": "1",
    "npm_config_fund": "false",
    "npm_config_audit": "false",
    "npm_config_update_notifier": "false",
}


# Colour and cursor codes (ESC [ ... letter) that npm, pytest and cargo print on a TTY.
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


@dataclass
class StepResult:
    command: str
    kind: str
    status: str  # "ok" | "failed" | "timeout" | "still_running" | "error"
    exit_code: int | None
    seconds: float
    stdout_tail: str
    stderr_tail: str

    def to_dict(self) -> dict:
        return asdict(self)


def tail(text: str | bytes | None, lines: int = TAIL_LINES) -> str:
    """The last ``lines`` lines of a command's output, with secrets masked."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    text = _ANSI.sub("", text or "").replace("\r\n", "\n")
    # A progress bar redraws one line with \r; keep only what the screen last showed.
    shown = [line.rstrip("\r").rsplit("\r", 1)[-1] for line in text.rstrip().split("\n")]
    return redact("\n".join(shown[-lines:]))


def step_args(step: PlannedStep, input_dir: Path, image: str, limits: SandboxLimits,
              timeout_s: int, repo_dir: str = "repo") -> list[str]:
    """The docker command for one step. Only install steps may reach the network."""
    limits = replace(limits, network=limits.network or step.kind == "install")
    script = f"cd /work/{repo_dir} && {step.command}"
    command = ["timeout", "--kill-after=5", str(timeout_s), "bash", "-c", script]
    return docker_run_args(image, input_dir, command, limits, env=STEP_ENV)


def run_step(step: PlannedStep, input_dir: Path, image: str,
             limits: SandboxLimits = SandboxLimits(),  # noqa: B008 - frozen dataclass
             timeout_s: int = 300, runner: Runner = subprocess.run) -> StepResult:
    args = step_args(step, input_dir, image, limits, timeout_s)
    started = time.monotonic()
    try:
        done = runner(args, capture_output=True, text=True, timeout=timeout_s + 60)
    except subprocess.TimeoutExpired as exc:  # backstop: docker itself hung
        return StepResult(step.command, step.kind, "timeout", None,
                          round(time.monotonic() - started, 2),
                          tail(exc.stdout), tail(exc.stderr))
    except OSError as exc:
        return StepResult(step.command, step.kind, "error", None, 0.0, "", str(exc))
    seconds = round(time.monotonic() - started, 2)
    if done.returncode == 0:
        status = "ok"
    elif done.returncode == TIMEOUT_EXIT:
        # A run step that is still going at the limit is usually a server that started fine.
        status = "still_running" if step.kind == "run" else "timeout"
    else:
        status = "failed"
    return StepResult(step.command, step.kind, status, done.returncode, seconds,
                      tail(done.stdout), tail(done.stderr))
