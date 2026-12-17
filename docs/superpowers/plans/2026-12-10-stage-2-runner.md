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

## Hardening (17 Dec 2026)
- [x] **Bind-mount ownership on Linux.** The container runs as the job folder's uid:gid
      (`sandbox_user`), never root; Docker Desktop keeps `runner`. `HOME=/tmp`.
- [x] **End-to-end CI job.** `sandbox-e2e` builds the image and runs a tiny `package.json`
      project, asserting `simulated: false` (`tests/e2e`, `make e2e`).
- [x] **Install isolation.** The project lives in `/work/repo`, so its own `.pyuser` is
      `/work/repo/.pyuser` and cannot clash with `/work/.pyuser` (tested).
- [x] **Ports.** `SHOWCASE_RUN_NETWORK=job` gives the steps a per-job `--internal` network,
      removed afterwards. The Recorder (S2b) joins it to reach the server.
- [x] **Locked Python installs.** `uv sync --frozen` / `poetry install`; uv and Poetry in
      the image.

## Next (S2b — Record)
Demo planner (`demo_script.json`) from the brief + run report, then terminal recording
of the run step with asciinema-style capture, labelled "simulated" when the flag is set.
