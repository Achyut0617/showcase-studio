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

## S2b — Demo planner (18 Dec 2026)
- [x] **demo_script.json.** `agents/demo/`: chapters of `title` / `diagram` / `code` /
      `terminal` shots, built only from brief, code map and run report. Code shots point
      only at files in the repo; a chapter with no facts is left out.
- [x] **Simulated travels.** A simulated run marks the plan and every terminal shot; a
      failed step in a real run is marked too. The checker refuses a real clip in a
      simulated plan.
- [x] **Length.** Screen time per shot; `SHOWCASE_DEMO_SECONDS` (15–600, default 120)
      cuts the least important chapter first and lists every cut.
- [x] **Review before recording.** `demo_plan.md`; `showcase demo <job>` re-plans and
      `--check` validates a hand edit (`make demo`, `make demo-check`).

## S2b — Record (19 Dec 2026)
- [x] **asciicast v2 clips.** `agents/record/`: one `.cast` per `terminal` and `code` shot
      in `clips/`, listed in `clips.json`; each lasts its shot's screen time.
- [x] **Replay, not re-run.** Terminal clips type the command (`SHOWCASE_TYPING_CPS`) and
      replay the run report's captured tail, ending with how the step finished.
- [x] **Simulated label.** A simulated run or an unknown command gives a clip with the
      `SIMULATED` banner from the first frame and no output.
- [x] **Code views.** 18 numbered lines from just above the first definition; only files
      inside the repo copy are read.
- [x] **Checks.** Secrets masked again; `showcase record <job> --check` finds missing,
      short or unlabelled clips (`make record`, `make record-check`).

## Next (S2c)
Live capture for a server that kept running: join the job network and film the first
page or API reply, labelled with the URL. Then render `.cast` clips to frames for the
editor stage (`agg` or a built-in renderer).
