# Stage 2a — Runner (run stage) plan

Started 2026-12-10, ahead of the S2 window (28 Dec 2026 – 24 Jan 2027).
Goal: the `run` stage tries the project for real in the sandbox and writes
`run_report.json`, with `simulated: true` whenever the output would be predicted.

## Rules
- Only commands a manifest backs are run; nothing is guessed.
- Untrusted code runs only through `docker_run_args`; network only for install steps.
- Output is redacted before it is saved, because it may reach the video.
- Commit messages carry the task ID.

## Tasks
- [x] **T2.1** Run plan from the manifests (`agents/runner/plan.py`): up to 2 install,
      1 run, 1 test step; Docker and board-upload commands listed as skipped with why.
- [x] **T2.2** One step per container under coreutils `timeout` (`execute.py`); a run step
      alive at the limit is `still_running` (a server that started), others `timeout`.
- [x] **T2.3** Redact tokens, `*_KEY=` / `*PASSWORD=` values, URL passwords and PEM keys.
- [x] **T2.4** Readiness check: docker binary → daemon → sandbox image, each with a fix.
- [x] **T2.5** `RunStage` writes `run_report.json` + `logs/run.log`; switched on in
      `core/stages.py`. Image and time limit from `SHOWCASE_SANDBOX_IMAGE` /
      `SHOWCASE_RUN_TIMEOUT`.
- [x] **T2.6** `SETUP.md` gains "Checked in a sandbox" after `showcase docs <job>`.
- [x] `showcase status` (and `--json`) shows whether the run was real or simulated.
- [x] `showcase doctor` lists what is installed and the fix for what is not.

## Open — check on the first real run
- **Bind-mount ownership on Linux.** The container runs as `runner` (uid 1000). If the
  job folder belongs to another uid, `npm install` / `pip install --user` cannot write to
  `/work`. Docker Desktop (Windows/macOS) is not affected. Options: create the job's
  `input/` with mode 0777, or pass `--user $(id -u):$(id -g)`. Log as E-00x if it bites.
- **End-to-end CI job.** After the above, add a CI job that builds the sandbox image and
  runs the stage on a tiny `package.json` project, asserting `simulated: false`.
- **Install isolation.** Python installs go to `/work/.pyuser` on the job's input folder;
  check that a project's own `.pyuser` name cannot clash.
- **Ports.** With the network off, a server cannot be reached from the host. The Recorder
  (S2b) will need a per-job internal network instead of `--network none` for the run step.

## Next (S2b — Record)
Demo planner (`demo_script.json`) from the brief + run report, then terminal recording
of the run step with asciinema-style capture, labelled "simulated" when the flag is set.
