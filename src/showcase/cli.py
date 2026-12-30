"""Command line: showcase run | resume | status | approve | reset | list | docs | stages | doctor
| export | verify-preview | inspect-preview | review-preview | verify-release
| verify-package | unpack-package | upload-youtube | voice."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from showcase import __version__
from showcase.agents.captions import stamp
from showcase.agents.demo.stage import DEMO_PLAN_PAGE, DEMO_SCRIPT, PlanDemoStage
from showcase.agents.demo.validate import problems as demo_problems
from showcase.agents.docs.writer import DocsError, WriteDocsStage
from showcase.agents.export import export_video, preflight_preview
from showcase.agents.portable_release import DEFAULT_MAX_UNPACKED_BYTES, verify_package
from showcase.agents.preview_bundle import verify_preview
from showcase.agents.preview_review import inspect_preview
from showcase.agents.production import editions
from showcase.agents.record.check import clip_problems
from showcase.agents.record.stage import CLIPS_MANIFEST, RecordStage
from showcase.agents.release import release_path, upload_youtube, verify_release
from showcase.agents.review_page import write_review_page
from showcase.agents.runner.stage import RUN_REPORT
from showcase.agents.unpack_release import unpack_package
from showcase.core.doctor import report as doctor_report
from showcase.core.doctor import report_json as doctor_json
from showcase.core.doctor import run_checks
from showcase.core.job import Job, JobError
from showcase.core.orchestrator import approve, reset, run_job
from showcase.core.settings import load_env_file
from showcase.core.stages import (
    APPROVAL_FILE,
    STAGE_ORDER,
    PublishStage,
    Stage,
    StubStage,
    default_stages,
    read_approval,
)
from showcase.voice_capture import commands as voice


def _print_status(job: Job, final: str | None = None) -> None:
    print(f"job: {job.path}")
    print(f"source: {job.source}  (created {job.created_at})")
    for name in STAGE_ORDER:
        entry = job.stages.get(name, {})
        error = f"  ({entry['error']})" if entry.get("error") else ""
        took = f"  {entry['seconds']:.1f}s" if "seconds" in entry else ""
        print(f"  {name:<15} {job.status_of(name):<17}{took}{error}")
    run_line = _run_line(job)
    if run_line:
        print(f"run: {run_line}")
    if job.preview and job.status_of("review") == "done":
        for folder in editions(job):
            print(f"review: {folder / 'review.html'}")
        release = _release_status(job)
        if release:
            if release["present"]:
                print(f"local release: {release['path']} (not checked; use verify-release)")
            else:
                print("local release missing or invalid; reset from publish and reapprove")
    print(f"approval: {_approval_line(job)}")
    upcoming = job.next_stage(STAGE_ORDER)
    print(f"total: {job.total_seconds():.1f}s  next stage: {upcoming or '(none - all done)'}")
    if final:
        print(f"status: {final}")
        if final == "waiting_approval":
            print(f"next: showcase approve {job.path}  then  showcase resume {job.path}")
        elif final == "stopped":
            print(f"next: showcase resume {job.path}  to run the remaining stages")
        elif final == "failed":
            failed = next((n for n in STAGE_ORDER if job.status_of(n) == "failed"), None)
            log = job.path / "logs" / f"{failed}.log"
            where = f" (log: {log})" if failed and log.is_file() else ""
            print(f"next: fix what stopped {failed}{where}, then showcase resume {job.path}")


def _status_json(job: Job) -> str:
    """Machine-readable status for scripts and the nightly tracker."""
    approval = read_approval(job)
    if approval is None and (job.path / "publish" / APPROVAL_FILE).exists():
        approval = {"error": f"{APPROVAL_FILE} invalid or unreadable"}
    return json.dumps(
        {
            "job": str(job.path),
            "project": job.project_name,
            "source": job.source,
            "created_at": job.created_at,
            "stages": {n: job.stages.get(n, {"status": "pending"}) for n in STAGE_ORDER},
            "next_stage": job.next_stage(STAGE_ORDER),
            **_progress(job),
            "total_seconds": job.total_seconds(),
            "approval": approval,
            "voice": job.voice,
            "preview": job.preview,
            "release": _release_status(job),
            "run": _run_summary(job),
        },
        indent=2,
    )



def _release_status(job: Job) -> dict | None:
    """Report presence cheaply; only verify-release performs an archive scan."""
    if job.status_of("publish") != "done":
        return None
    try:
        path = release_path(job)
        return {"path": str(path), "present": path.is_file() and not path.is_symlink()}
    except (ValueError, OSError):
        return {"path": None, "present": False}


def _progress(job: Job) -> dict:
    """Whether every stage is done, and which stages failed, in pipeline order."""
    return {
        "finished": job.next_stage(STAGE_ORDER) is None,
        "failed_stages": [n for n in STAGE_ORDER if job.status_of(n) == "failed"],
    }


def _run_summary(job: Job) -> dict | None:
    """Whether the project really ran, from run_report.json (None before the run stage)."""
    file = job.path / RUN_REPORT
    if not file.is_file():
        return None
    try:
        report = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(report["simulated"], bool) or not isinstance(report["reason"], str):
            raise ValueError("invalid run report")
        return {"simulated": report["simulated"], "reason": report["reason"]}
    except (ValueError, KeyError, TypeError, OSError):
        return {"simulated": True, "reason": f"{RUN_REPORT} unreadable"}


def _run_line(job: Job) -> str | None:
    summary = _run_summary(job)
    if summary is None:
        return None
    label = "SIMULATED" if summary["simulated"] else "ran for real"
    return f"{label} - {summary['reason']}"


def _approval_line(job: Job) -> str:
    record = read_approval(job)
    if record is not None:
        return f"approved by {record['approved_by']} at {record['approved_at']}"
    if (job.path / "publish" / APPROVAL_FILE).exists():
        return f"not approved ({APPROVAL_FILE} invalid or unreadable)"
    return "not yet approved"


def _job_files(jobs_dir: Path) -> list[Path]:
    return sorted(Path(jobs_dir).glob("*/job.json")) if Path(jobs_dir).is_dir() else []


def _list_json(jobs_dir: Path) -> str:
    """Every job as JSON: where it stopped, time spent, approval. Unreadable ones say so."""
    out = []
    for file in _job_files(jobs_dir):
        try:
            job = Job.load(file.parent)
        except JobError as exc:
            out.append({"job": str(file.parent), "error": str(exc)})
            continue
        out.append({
            "job": str(job.path),
            "project": job.project_name,
            "created_at": job.created_at,
            "next_stage": job.next_stage(STAGE_ORDER),
            **_progress(job),
            "total_seconds": job.total_seconds(),
            "approved": read_approval(job) is not None,
        })
    return json.dumps(out, indent=2)


def _list_jobs(jobs_dir: Path) -> None:
    dirs = _job_files(jobs_dir)
    if not dirs:
        print(f"no jobs in {jobs_dir}")
        return
    for file in dirs:
        try:
            job = Job.load(file.parent)
        except JobError:
            print(f"  {file.parent.name:<40} (unreadable job.json)")
            continue
        current = job.next_stage(STAGE_ORDER)
        state = f"{current}: {job.status_of(current)}" if current else "done"
        approved = "  approved" if read_approval(job) is not None else ""
        print(f"  {job.path.name:<40} {state:<28} {job.total_seconds():>7.1f}s{approved}")


def _stage_kind(stage: object) -> str:
    if isinstance(stage, PublishStage):
        return "gate"
    return "stub" if isinstance(stage, StubStage) else "agent"


def _list_stages(as_json: bool = False) -> None:
    """Print the pipeline in order and whether each agent is built yet."""
    stages = default_stages()
    if as_json:
        print(json.dumps([{"name": s.name, "kind": _stage_kind(s)} for s in stages], indent=2))
        return
    for i, stage in enumerate(stages, start=1):
        kind = _stage_kind(stage)
        label = "gate (needs approval)" if kind == "gate" else kind
        print(f"  {i:>2}. {stage.name:<15} {label}")


def _regenerate(job: Job, stage: Stage) -> None:
    _, withdrawn = reset(job, stage.name)
    if withdrawn:
        print("Approval withdrawn. Review the new preview before publishing.")
    if run_job(job, [stage]) == "failed":
        raise ValueError(job.stages[stage.name]["error"])


def _demo(job: Job, check: bool) -> int:
    """Re-plan the demo, or with ``check`` only report what is wrong with the saved plan."""
    path = job.path / DEMO_SCRIPT
    if not check:
        _regenerate(job, PlanDemoStage())
        print((job.path / "logs" / "plan_demo.log").read_text(encoding="utf-8"), end="")
        print(f"plan: {job.path / DEMO_PLAN_PAGE}")
        return 0
    if not path.is_file():
        print(f"error: no {DEMO_SCRIPT} yet - run `showcase demo {job.path}`", file=sys.stderr)
        return 2
    try:
        found = demo_problems(json.loads(path.read_text(encoding="utf-8")))
    except ValueError as exc:
        found = [f"not valid JSON: {exc}"]
    for problem in found:
        print(f"  - {problem}")
    print(f"{DEMO_SCRIPT}: " + (f"{len(found)} problem(s)" if found else "ok"))
    return 1 if found else 0


def _record(job: Job, check: bool) -> int:
    """Record the clips again, or with ``check`` only report what is wrong with them."""
    if not check:
        _regenerate(job, RecordStage())
        print((job.path / "logs" / "record.log").read_text(encoding="utf-8"), end="")
        print(f"clips: {job.path / CLIPS_MANIFEST}")
        return 0
    found = clip_problems(job.path)
    for problem in found:
        print(f"  - {problem}")
    print(f"{CLIPS_MANIFEST}: " + (f"{len(found)} problem(s)" if found else "ok"))
    return 1 if found else 0


def _default_jobs_dir() -> Path:
    """Where jobs live unless --jobs-dir says otherwise: $SHOWCASE_JOBS_DIR or ./jobs."""
    return Path(os.environ.get("SHOWCASE_JOBS_DIR") or "jobs")


def _positive_mib(value: str) -> int:
    try:
        mib = int(value)
    except ValueError:
        mib = 0
    if mib <= 0:
        raise argparse.ArgumentTypeError("expected a positive whole number of MiB")
    return mib * 1024 * 1024


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="showcase", description=__doc__)
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    jobs_help = "folder holding the jobs (default: $SHOWCASE_JOBS_DIR or ./jobs)"
    run = sub.add_parser("run", help="start a new job for a GitHub URL or local folder")
    run.add_argument("source")
    voices = ("espeak-ng", "silent", "xtts")
    run.add_argument("--voice", choices=voices, help="narration mode (default: espeak-ng)")
    run.add_argument("--jobs-dir", default=_default_jobs_dir(), type=Path, help=jobs_help)
    until_help = "stop after this stage is done (e.g. --until write_docs)"
    run.add_argument("--until", choices=STAGE_ORDER, metavar="STAGE", help=until_help)
    ls = sub.add_parser("list", help="list jobs and where each one stopped")
    ls.add_argument("--jobs-dir", default=_default_jobs_dir(), type=Path, help=jobs_help)
    ls.add_argument("--json", action="store_true", help="print the jobs as a JSON list")
    stg = sub.add_parser("stages", help="show the pipeline's stages in order and which are built")
    stg.add_argument("--json", action="store_true", help="print the stages as a JSON list")
    doc = sub.add_parser("doctor", help="check what this machine has and what to install")
    doc.add_argument("--json", action="store_true", help="print the checks as JSON")
    for name, help_text in (
        ("resume", "continue a job from its first unfinished stage"),
        ("status", "show each stage's status"),
        ("approve", "approve a job for publishing"),
        ("reset", "mark a stage and every later one pending so resume re-runs them"),
        ("docs", "re-write the docs pages from the job's analysis (e.g. after editing brief.json)"),
        ("demo", "re-plan the demo (demo_script.json), or --check a hand-edited one"),
        ("export", "render a local MP4 and subtitles from a recorded job"),
        ("record", "record the demo's terminal and code clips again, or --check them"),
    ):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("job_dir", type=Path)
        if name == "resume":
            sp.add_argument("--voice", choices=voices, help="select voice before synthesis")
            sp.add_argument("--until", choices=STAGE_ORDER, metavar="STAGE", help=until_help)
        if name == "status":
            sp.add_argument("--json", action="store_true", help="print the status as JSON")
        if name == "approve":
            sp.add_argument("--by", default="achyut", help="who approved (default: achyut)")
        if name == "demo":
            sp.add_argument("--check", action="store_true",
                            help="only check the job's demo_script.json, change nothing")
        if name == "record":
            sp.add_argument("--check", action="store_true",
                            help="only check the job's clips, change nothing")
        if name == "export":
            sp.add_argument("--silent", action="store_true", help="skip spoken narration")
            sp.add_argument("--check", action="store_true",
                            help="check tools and shots without rendering")
            sp.add_argument("--json", action="store_true",
                            help="print check results as JSON (requires --check)")
        if name == "reset":
            sp.add_argument("--from", dest="from_stage", required=True, choices=STAGE_ORDER,
                            metavar="STAGE", help="first stage to re-run")
    verify = sub.add_parser("verify-preview", help="check exported files against review.json")
    verify.add_argument("preview_dir", type=Path)
    inspect = sub.add_parser("inspect-preview", help="verify and summarize a local preview")
    inspect.add_argument("preview_dir", type=Path)
    inspect.add_argument("--json", action="store_true", help="print review metadata as JSON")
    review = sub.add_parser("review-preview", help="create a private offline HTML review page")
    review.add_argument("preview_dir", type=Path)
    release = sub.add_parser("verify-release", help="validate the approved local ZIP")
    release.add_argument("job_dir", type=Path)
    release.add_argument("--json", action="store_true", help="print verification results as JSON")
    package = sub.add_parser("verify-package", help="check a shared ZIP without its original job")
    package.add_argument("archive", type=Path)
    package.add_argument("--sha256", help="expected SHA-256 received separately from the sender")
    package.add_argument("--json", action="store_true", help="print package results as JSON")
    package.add_argument(
        "--max-unpacked-mib", type=_positive_mib, default=DEFAULT_MAX_UNPACKED_BYTES,
        help="maximum total decompressed size in MiB (default: 1024)",
    )
    unpack = sub.add_parser("unpack-package", help="verify a shared ZIP into a new review folder")
    unpack.add_argument("archive", type=Path)
    unpack.add_argument("destination", type=Path)
    unpack.add_argument("--sha256", help="expected SHA-256 received separately from the sender")
    unpack.add_argument("--json", action="store_true", help="print unpack results as JSON")
    unpack.add_argument(
        "--max-unpacked-mib", type=_positive_mib, default=DEFAULT_MAX_UNPACKED_BYTES,
        help="maximum total decompressed size in MiB (default: 1024)",
    )
    upload = sub.add_parser("upload-youtube", help="upload the approved walkthrough privately")
    upload.add_argument("job_dir", type=Path)
    upload.add_argument("--token-file", type=Path, required=True)
    voice.add_parser(sub)
    return p


def _run(job: Job, args: argparse.Namespace) -> str:
    if job.status_of("edit_video") == "done" and not job.preview:
        raise ValueError(f"Legacy job. Run showcase reset {job.path} --from write_script "
                         "and resume to render the preview")
    if args.voice and args.voice != job.voice:
        if job.status_of("voice") == "done":
            raise ValueError("Reset from voice before changing narration mode")
        job.voice = args.voice
        job.save()
    stages = default_stages(personal=True) if args.voice == "xtts" else default_stages()
    return run_job(job, stages, until=args.until)


def main(argv: list[str] | None = None) -> int:
    load_env_file()  # ./.env fills in settings the environment does not already set
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "export" and args.json and not args.check:
        parser.error("export --json requires --check")
    final = None
    try:
        if args.command == "run":
            job = Job.create(args.source, args.jobs_dir)
            final = _run(job, args)
            _print_status(job, final)
        elif args.command == "list":
            if args.json:
                print(_list_json(args.jobs_dir))
            else:
                _list_jobs(args.jobs_dir)
        elif args.command == "stages":
            _list_stages(args.json)
        elif args.command == "doctor":
            if args.json:
                data, healthy = doctor_json(run_checks())
                print(json.dumps(data, indent=2))
            else:
                text, healthy = doctor_report(run_checks())
                print(text)
            return 0 if healthy else 1
        elif args.command == "voice":
            return voice.run(args)
        elif args.command == "verify-package":
            details = verify_package(
                args.archive, expected_sha256=args.sha256,
                max_unpacked_bytes=args.max_unpacked_mib,
            )
            if args.json:
                print(json.dumps(details, indent=2))
            else:
                print("package internally consistent (original job approval not checked)")
                print(f"SHA-256: {details['sha256']}")
                print(f"{details['file_count']} files, {details['unpacked_bytes']} unpacked bytes")
                if details["expected_sha256_matched"]:
                    print("matches supplied SHA-256")
                for name, edition in details["editions"].items():
                    print(f"  {name}: {edition['duration_ms'] / 1000:.2f}s, "
                          f"{edition['shot_count']} shots "
                          f"({edition['simulated_shot_count']} simulated)")
        elif args.command == "unpack-package":
            details = unpack_package(
                args.archive, args.destination, expected_sha256=args.sha256,
                max_unpacked_bytes=args.max_unpacked_mib,
            )
            if args.json:
                print(json.dumps(details, indent=2))
            else:
                print("package unpacked (original job approval not checked)")
                print(f"SHA-256: {details['sha256']}")
                if details["expected_sha256_matched"]:
                    print("matches supplied SHA-256")
                for name, page in details["review_pages"].items():
                    print(f"  {name} review: {page}")
        elif args.command == "verify-preview":
            details = verify_preview(args.preview_dir)
            print(f"preview verified: {len(details)} files in {args.preview_dir}")
        elif args.command == "review-preview":
            print(f"review page: {write_review_page(args.preview_dir)}")
        elif args.command == "inspect-preview":
            review = inspect_preview(args.preview_dir)
            if args.json:
                print(json.dumps(review, indent=2))
            else:
                print(f"preview: {review['shot_count']} shots "
                      f"({review['simulated_shot_count']} simulated), "
                      f"{review['duration_ms'] / 1000:.2f}s, voice={review['voice']}")
                for chapter in review["chapters"]:
                    start, end = (stamp(chapter[key], ".") for key in ("start_ms", "end_ms"))
                    title = json.dumps(chapter["title"], ensure_ascii=False)
                    print(f"  {start} - {end}  {title} "
                          f"({chapter['shot_count']} shots, "
                          f"{chapter['simulated_shot_count']} simulated)")
        else:
            job = Job.load(args.job_dir)
            if args.command == "resume":
                final = _run(job, args)
                _print_status(job, final)
            elif args.command == "status":
                if args.json:
                    print(_status_json(job))
                else:
                    _print_status(job)
            elif args.command == "verify-release":
                details = verify_release(job)
                if args.json:
                    print(json.dumps(details, indent=2))
                else:
                    print(f"release verified: {details['file_count']} files")
                    print(f"archive: {details['archive']}")
                    print(f"SHA-256: {details['sha256']}")
            elif args.command == "upload-youtube":
                print(f"private YouTube video: {upload_youtube(job, args.token_file)}")
            elif args.command == "approve":
                approve(job, by=args.by)
                print(f"approved by {args.by}: {job.path}")
            elif args.command == "reset":
                cleared, withdrawn = reset(job, args.from_stage)
                print(f"reset {len(cleared)} stage(s) from {args.from_stage}: {job.path}")
                if withdrawn:
                    print("approval withdrawn - review and approve again before publishing")
                print(f"next: showcase resume {job.path}")
            elif args.command == "demo":
                return _demo(job, args.check)
            elif args.command == "export":
                if args.check:
                    summary = preflight_preview(job, silent=args.silent)
                    if args.json:
                        print(json.dumps(summary))
                    else:
                        print(f"preview ready: {summary['shot_count']} shots "
                              f"({summary['simulated_shot_count']} simulated), "
                              f"{summary['duration_seconds']:.2f}s planned")
                else:
                    print(f"preview: {export_video(job, silent=args.silent)}")
            elif args.command == "record":
                return _record(job, args.check)
            elif args.command == "docs":
                WriteDocsStage().run(job)
                print((job.path / "logs" / "write_docs.log").read_text(encoding="utf-8"), end="")
    except (JobError, DocsError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        if args.command in {"verify-package", "unpack-package"}:
            print("Package check interrupted. Retry the command when ready.", file=sys.stderr)
            return 130
        if args.command == "upload-youtube":
            print("Upload interrupted. Check YouTube Studio and the pending receipt "
                  "before retrying.", file=sys.stderr)
            return 130
        print("interrupted - run `showcase resume <job>` to continue", file=sys.stderr)
        return 130
    return 1 if final == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
