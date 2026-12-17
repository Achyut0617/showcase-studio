"""The run stage: try the project for real in the sandbox and write run_report.json.

If the project cannot be run here (no Docker, no image, nothing to run, or the
run failed), the report says ``simulated: true`` and why. That flag travels to
every later stage, so a demo built from predicted output is labelled as such
and never shown as real.
"""

from __future__ import annotations

import json
import os
from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime

from showcase.agents.docs.writer import load_analysis
from showcase.agents.runner.availability import DEFAULT_IMAGE, sandbox_ready
from showcase.agents.runner.execute import run_step
from showcase.agents.runner.network import job_network
from showcase.agents.runner.plan import plan_run
from showcase.agents.runner.sandbox import SandboxLimits, sandbox_user
from showcase.core.job import Job

RUN_REPORT = "run_report.json"
WORKED = {"ok", "still_running"}


def _verdict(results: list[dict]) -> tuple[bool, str]:
    """(worked, reason): it worked if the run step started, or failing that the tests passed."""
    runs = [r for r in results if r["kind"] == "run"]
    tests = [r for r in results if r["kind"] == "test"]
    if runs:
        if all(r["status"] in WORKED for r in runs):
            return True, "the project started in the sandbox"
        return False, f"`{runs[0]['command']}` did not start ({runs[0]['status']})"
    if tests and all(r["status"] == "ok" for r in tests):
        return True, "no run command, but the tests passed in the sandbox"
    if tests:
        return False, f"`{tests[0]['command']}` did not pass ({tests[0]['status']})"
    return False, "no manifest says how to run this project"


def _timeout_from_env() -> int:
    """SHOWCASE_RUN_TIMEOUT in whole seconds; a typo fails here, not mid-run."""
    raw = (os.environ.get("SHOWCASE_RUN_TIMEOUT") or "300").strip()
    try:
        seconds = int(raw)
    except ValueError:
        raise ValueError(f"SHOWCASE_RUN_TIMEOUT must be whole seconds, got {raw!r}") from None
    if not 1 <= seconds <= 3600:
        raise ValueError(f"SHOWCASE_RUN_TIMEOUT must be 1 to 3600 seconds, got {seconds}")
    return seconds


class RunStage:
    name = "run"

    def __init__(self, image: str | None = None, limits: SandboxLimits | None = None,
                 timeout_s: int | None = None, ready=sandbox_ready, step_runner=run_step,
                 network_mode: str | None = None, network=job_network) -> None:
        self._image = image or os.environ.get("SHOWCASE_SANDBOX_IMAGE") or DEFAULT_IMAGE
        self._limits = limits  # None: decided per job, from who owns its folder
        self._timeout_s = timeout_s or _timeout_from_env()
        self._ready = ready
        self._run_step = step_runner
        # "none" (default): steps after install see no network at all. "job": they share
        # a private internal network, so a server the run step starts can be reached.
        mode = (network_mode or os.environ.get("SHOWCASE_RUN_NETWORK") or "none").lower()
        if mode not in {"none", "job"}:
            raise ValueError(f"SHOWCASE_RUN_NETWORK must be none or job, got {mode!r}")
        self._network_mode = mode
        self._network = network

    def run(self, job: Job) -> None:
        plan = plan_run(load_analysis(job.path))
        report: dict = {
            "image": self._image,
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "plan": plan.to_dict(),
            "steps": [],
        }
        limits = self._limits or SandboxLimits(user=sandbox_user(job.path / "input"))
        report["user"] = limits.user
        readiness = self._ready(self._image)
        if plan.empty:
            worked, reason = False, "no manifest says how to run this project"
        elif not readiness.ok:
            worked, reason = False, f"not run: {readiness.reason}"
            report["fix"] = readiness.fix
        else:
            with (self._network(job.path.name) if self._network_mode == "job"
                  else nullcontext(None)) as net:
                report["network"] = net or "none"
                if net:
                    limits = replace(limits, network_name=net)
                worked, reason = self._run_steps(job, plan, limits, report)
        report.update(simulated=not worked, reason=reason,
                      total_seconds=round(sum(s.get("seconds", 0) for s in report["steps"]), 2))
        (job.path / RUN_REPORT).write_text(json.dumps(report, indent=2), encoding="utf-8")
        self._log(job, report)

    def _run_steps(self, job: Job, plan, limits: SandboxLimits, report: dict) -> tuple[bool, str]:
        install_failed = False
        for step in plan.steps:
            if install_failed:
                report["steps"].append({"command": step.command, "kind": step.kind,
                                        "status": "skipped", "why": "install failed"})
                continue
            result = self._run_step(step, job.path / "input", self._image, limits,
                                    self._timeout_s).to_dict()
            report["steps"].append(result)
            install_failed = step.kind == "install" and result["status"] != "ok"
        if install_failed:
            return False, "the install step failed, so nothing else was run"
        return _verdict([s for s in report["steps"] if s["status"] != "skipped"])

    def _log(self, job: Job, report: dict) -> None:
        lines = [f"run: {'SIMULATED' if report['simulated'] else 'ran for real'} - "
                 f"{report['reason']}"]
        for s in report["steps"]:
            took = f" {s['seconds']:.1f}s" if "seconds" in s else ""
            lines.append(f"  [{s['status']}]{took} {s['command']}")
        for s in report["plan"]["skipped"]:
            lines.append(f"  [not tried] {s['command']} - {s['why']}")
        if report.get("fix"):
            lines.append(f"fix: {report['fix']}  then  showcase reset {job.path} --from run")
        (job.path / "logs" / f"{self.name}.log").write_text("\n".join(lines) + "\n", "utf-8")
