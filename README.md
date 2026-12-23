# Project Showcase Studio

Showcase Studio turns a repository into technical documentation, a tutorial and
a local 720p MP4 walkthrough. The video uses chapter cards, recorded terminal
and code snapshots, subtitles and optional offline English narration.

[Build a local preview](docs/local-preview.md) · [Model options](#the-llm)

```bash
showcase run ./my-project --until write_script
showcase export JOB --silent  # replace JOB with the printed job path
showcase inspect-preview PREVIEW  # replace PREVIEW with the exported preview directory
showcase review-preview PREVIEW   # open its private review.html locally
```

Inspect verified chapter timestamps and simulated shots before sharing. Generate an
offline HTML review with a video player and transcript; it does not publish or approve
the video.

Voice cloning, full-motion editing and automatic publishing remain planned.

> **Status:** Stage 1 — Understand + Write, in progress; Stage 2 (Run + Record) started.
> The orchestrator, job folder, resumable pipeline, approval gate and Docker sandbox are in
> place. The `analyze` stage fetches the project and writes `ingest.json` (file tree,
> languages, manifests, sensitive files) and `code_map.json` (symbols, dependency graph,
> Python call graph, entry points, hub modules). With Gemini or local Ollama configured it also
> writes `brief.json` / `brief.md` (see [The LLM](#the-llm)); without one that step is
> skipped. The `write_docs` stage turns that analysis into `docs/README.md`, `SETUP.md`,
> `ARCHITECTURE.md` and `TUTORIAL.md`. Anything only the LLM brief could say is left as a
> visible `TODO (author)`. The `run` stage tries the install, run and test commands inside
> the sandbox and writes `run_report.json`; when it cannot run the project it says
> `simulated: true` and why. The `plan_demo` stage turns all of that into
> `demo_script.json`, the chapter-by-chapter plan the recorder will film, with a readable
> copy in `demo_plan.md`. The `record` stage turns the plan's terminal and code shots into
> asciinema clips in `clips/`, listed in `clips.json`. The `write_script` stage drafts
> narration and subtitles. Run `showcase export JOB` separately for video. **Voice capture**
> (`showcase voice`) takes a speaker from a reading script with a consent line to a checked,
> consented dataset ready for the voice clone.

## Folder structure

```
showcase-studio/
├── src/showcase/
│   ├── cli.py              the `showcase` command
│   ├── core/               the backbone: job folder, stage order, orchestrator, LLM interface
│   ├── agents/             one folder per pipeline agent
│   │   ├── analyzer/       stage `analyze`: file tree, code map, brief
│   │   ├── demo/           stage `plan_demo`: demo_script.json and demo_plan.md
│   │   ├── docs/           stage `write_docs`: README, SETUP, ARCHITECTURE, TUTORIAL
│   │   ├── record/         stage `record`: terminal and code clips (asciicast v2), clips.json
│   │   └── runner/         stage `run`: plan, sandboxed run, run_report.json
│   └── voice_capture/      record clean voice samples: script, quality check, noise cleaning
├── tests/                  same folders as src/showcase, one test file per module
├── sandbox/Dockerfile      image that untrusted projects run inside
├── Dockerfile              image of the app itself
├── docker-compose.yml      build and run the app with one command
├── Makefile                short names for common commands (`make help`)
├── .env.example            settings you can change
└── docs/                   design, plans and guides
```

New agents go in `agents/<name>/` and are switched on in `core/stages.py`.

## How it works

A fixed backbone (the **Orchestrator**) runs eleven stages in order. Each stage is an
agent that reasons and retries inside its own job, and agents talk only through files
in a per-job folder, so any stage can be re-run on its own.

```
analyze → research_style → write_docs → run → plan_demo → record
        → write_script → voice → edit_video → review → publish (needs approval)
```

```
jobs/<project>-<YYYYMMDD-HHMMSS>/
  job.json  input/  clips/  narration/  video/  docs/  publish/  logs/
```

## Quick start

With Python 3.11 or newer:

```bash
pip install -e .[dev,fast]        # or: make install

showcase run https://github.com/Achyut0617/NearbyConnect   # walks all stages, stops before publish
showcase status jobs/nearbyconnect-<timestamp>
showcase approve jobs/nearbyconnect-<timestamp>             # --by <name> to record the reviewer
showcase resume jobs/nearbyconnect-<timestamp>              # finishes publish
showcase docs jobs/nearbyconnect-<timestamp>                # re-write the docs pages only
showcase demo jobs/nearbyconnect-<timestamp>                # re-plan the demo (--check: check a hand edit)
showcase list                                               # every job, where it stopped, time, approval
showcase stages                                             # pipeline order; which agents are built
showcase doctor                                             # what is installed, what is missing
showcase --version
```

Run only part of the pipeline, or re-run part of a job:

```bash
showcase run <repo> --until write_docs                      # stop once the docs are written
showcase resume jobs/<job> --until record                   # carry on, stop again after record
showcase reset jobs/<job> --from write_docs                 # re-open write_docs and every later stage
showcase status jobs/<job> --json                           # stages, finished, failed_stages, approval
showcase list --json                                        # every job as a JSON list
showcase stages --json                                      # each stage with its kind: agent, stub, gate
showcase doctor --json                                      # checks, missing_required, optional_off
```

`make check` runs what CI runs (ruff, then the tests) before you push. When a run fails,
`showcase` names the stage that stopped, points at its log and gives the resume command.

A link copied from the browser works too: `showcase run
https://github.com/<user>/<repo>/tree/dev` clones the `dev` branch and names the job after
the repo, not the branch.

`reset` also withdraws any approval: the output is about to change, so it has to be
reviewed and approved again before `publish` will run.

If `showcase status <job>` flags an invalid approval, review the output again and run
`showcase approve <job> --by "Your Name"`, then `showcase resume <job>`.
The gate checks for a nonblank reviewer and a timestamp in `publish/approval.json`.
This local record does not authenticate the reviewer. The current publish stage
only writes a log entry.

Jobs go to `./jobs` unless `--jobs-dir` or the `SHOWCASE_JOBS_DIR` environment variable
says otherwise. `status` prints the job's source, each stage's state, how long each finished stage took,
the total time, the next stage to run and who approved the job.

Build the sandbox image (untrusted projects only ever run inside it, with no network,
no capabilities and a read-only root filesystem; only the environment variables the run
stage names explicitly are passed in, and `/tmp` is a size-limited tmpfs, 512m by default):

```bash
docker build -t showcase-sandbox:base sandbox/
```

## The LLM

Gemini is the default. For a local brief, follow the [Ollama setup](docs/local-preview.md).
Both providers use the shared usage log and brief validation.

```bash
cp .env.example .env            # then put your key after GEMINI_API_KEY=
showcase doctor                 # the `llm` line turns ok once the key is found
```

Get a free key at https://aistudio.google.com/apikey. `showcase` reads `./.env` on start;
a variable already set in your shell wins over the file. With Docker, `docker compose`
passes `.env` in too.

| Setting | Default | What it does |
| --- | --- | --- |
| `GEMINI_API_KEY` | (none) | without it the Gemini brief is skipped and every other step still runs; `GOOGLE_API_KEY` is read when it is empty |
| `SHOWCASE_LLM_PROVIDER` | `gemini` | `gemini` or `ollama` |
| `SHOWCASE_LLM_MODEL` | `gemini-3.5-flash-lite` or `qwen2.5:3b` | model name for the selected provider |
| `SHOWCASE_LLM_PRICE_IN` / `_OUT` | from a built-in table | paid-tier USD per million tokens, only for models not in the table |

Free-tier calls cost nothing. The usage log (`logs/llm_usage.jsonl` in each job) still
records the paid-tier price, so the $1-per-job cap keeps working if billing is ever
switched on. Rate-limited or busy replies are retried up to three times, waiting as long
as Google asks. On the free tier Google may use what you send to improve its products,
so think twice before analysing code that has to stay private.

## The run stage

`run` tries the project for real, using only commands a manifest gives (`package.json`,
`pyproject.toml`, `requirements.txt`, `go.mod`, `Cargo.toml` ...): up to two install steps,
then one run step, then one test step. JavaScript projects use the package manager their
lock file belongs to (pnpm, yarn or bun; `npm ci` for a `package-lock.json`), and Python
projects with a `uv.lock` or `poetry.lock` install with `uv sync --frozen` or
`poetry install` and run their scripts through `uv run` or `poetry run`. Each step is its
own sandboxed container:

- install steps may use the network to download packages; run and test steps never reach
  the internet. With `SHOWCASE_RUN_NETWORK=job` they share a private internal network
  (`showcase-<job>`, removed afterwards), so a server the run step starts can be reached;
- on Linux the container runs as the owner of the job folder (never root), so installs
  can write to it whatever your uid is; on Windows and macOS it runs as `runner`.
  `run_report.json` records the `user` and `network`;
- each step has a time limit (`SHOWCASE_RUN_TIMEOUT`, 1 to 3600 s, default 300); a run step still going at
  the limit counts as **started**, since most servers never exit;
- a failed install stops the rest; Docker, board-flashing and `flutter run` commands are
  listed as "not tried" with the reason;
- keys, tokens and passwords in the output are replaced with `[REDACTED]` before saving
  (GitHub, GitLab, OpenAI/Anthropic, AWS, Slack, Google, Hugging Face, npm, Stripe,
  SendGrid, DigitalOcean and Shopify keys, Slack and Discord webhook URLs,
  `Authorization` and `X-Api-Key` headers, `NAME=secret` lines, passwords in URLs,
  private keys);
- the saved output is plain text: colour codes and progress-bar redraws are removed, and
  pip and npm are asked not to print update, funding and audit notices.

`run_report.json` records every step and a verdict. `simulated: true` means the demo
cannot show real output (no Docker, no image, nothing to run, or it failed); `showcase
status` prints this on a `run:` line and later stages must label it on screen. Run
`showcase docs <job>` after `run` and `SETUP.md` gains a "Checked in a sandbox" section.

```bash
make sandbox                                                 # build the image once
showcase run <repo> --until run
cat jobs/<job>/logs/run.log                                  # [ok] / [failed] per step
showcase reset jobs/<job> --from run                         # try again after a fix
```

## The demo planner

The `plan_demo` stage decides what the demo video shows before anything is recorded. It
reads `brief.json`, `code_map.json` and `run_report.json` and writes `demo_script.json`:
chapters, each made of shots (`title`, `diagram`, `code` or `terminal`) with a screen time.

| Chapter | Shows | From |
| --- | --- | --- |
| `intro` | name, one-liner, the problem | brief (name only without one) |
| `run` | the install, run and test commands as terminal clips | run report |
| `architecture` | the import diagram, then one code view per main part | brief, else code map hubs |
| `entry` | where the program starts | brief, else code map |
| `notable` | design choices worth a closer look | brief |
| `outro` | how to run it, where the code lives | brief, ingest |

- Nothing is invented: a code shot only points at a file that is in the repo, and a
  chapter with no facts behind it is left out.
- When the run was simulated, the whole plan says `simulated: true` and every terminal
  shot is marked `simulated`, so the video labels it as predicted output. A step that
  failed in a real run is marked the same way.
- Screen time: title cards at reading speed (3 to 8 s), code 10 s, diagrams 8 s, terminal
  clips at the pace the step really ran (4 to 15 s).
- `SHOWCASE_DEMO_SECONDS` (15 to 600, default 120) is the longest the demo may be. Shots
  are cut from the least important chapter first, never the intro's title card, and
  every cut is listed in `dropped` and in `demo_plan.md`.

You may edit `demo_script.json` by hand; `showcase demo <job> --check` lists every
mistake (unknown kinds, missing paths or commands, a real clip in a simulated run).
`showcase demo <job>` plans it again from scratch.

```bash
showcase run <repo> --until plan_demo
cat jobs/<job>/demo_plan.md                                  # chapters, shots, cuts
make demo-check JOB=jobs/<job>                               # after a hand edit
```

## The record stage

The `record` stage films the plan's `terminal` and `code` shots as
[asciicast v2](https://docs.asciinema.org/manual/asciicast/v2/) clips in `clips/`, one
file per shot (`01-run-02.cast` is chapter 1, shot 2), listed in plan order in
`clips.json` with each clip's length and whether it is simulated. Title and diagram shots
are left to the editor stage.

- **Terminal clips replay, never re-run.** The command is typed at a readable pace
  (`SHOWCASE_TYPING_CPS`, 5 to 60, default 18), then the output the run stage captured
  is printed over the shot's screen time, ending with how the step finished (`[exit 0]`,
  a failure with its exit code, the time limit, or still running).
- **Simulated stays simulated.** When the run did not happen for real, or the run report
  has no such step, the clip opens with a `SIMULATED` banner and the reason, and shows no
  output at all. Nothing is predicted on screen.
- **Code clips** show the file's path, then 18 lines with line numbers starting just above
  the first definition. Only files inside the job's copy of the repo are read: a
  hand-edited path with `../`, an absolute path or a symlink out is skipped with why.
- Secrets are masked again before they reach a clip, since the plan may be hand-edited.
- Each terminal is sized to its output (80 to 120 columns, 10 to 30 rows); a longer line
  is cut with `…` so it cannot wrap the rest off screen.

```bash
showcase run <repo> --until record
asciinema play jobs/<job>/clips/01-run-01.cast             # watch one clip
make record JOB=jobs/<job>                                 # after editing demo_script.json
make record-check JOB=jobs/<job>                           # missing, short or unlabelled clips
```

## Run it with Docker (no Python needed)

```bash
make docker                                                  # builds the app + sandbox images
docker compose run --rm showcase run https://github.com/Achyut0617/NearbyConnect
docker compose run --rm showcase list
```

Jobs land in `./jobs` and voice sessions in `./voice-samples` on your machine.

## Voice capture

Records the samples the voice clone learns from. It works on a phone in a noisy room:
it tells you which takes to keep and which to record again, and builds the dataset.

```bash
# 1. start a session: script.md to read, line 1 = your consent
showcase voice new --name "Achyut Yesare" --project Revivo --project NearbyConnect
# 2. record takes into .../takes/ - WAV or straight from the phone (.m4a .mp3 .opus .amr ...)
showcase voice check   voice-samples/achyut-yesare-<date>-part1/takes   # GOOD / USABLE / REDO
showcase voice consent voice-samples/achyut-yesare-<date>-part1/takes/take-01.m4a
# 3. optional
showcase voice clean   voice-samples/achyut-yesare-<date>-part1/takes   # remove noise and hum
showcase voice split   voice-samples/achyut-yesare-<date>-part1/takes   # 3-15 s clips
# 4. how far you are, then the next part with new lines
showcase voice status                                  # [#######-----] 18.2 / 30 min usable
showcase voice new --name "Achyut Yesare" --part 2
# 5. the dataset for the cloning tool (consented sessions only)
showcase voice export --out voice-dataset              # wavs/ + manifest.csv + dataset.json
```

| Command | What it does |
| --- | --- |
| `voice new` | Reading script: consent first, then narration, technical words, numbers, moods and "just talk" prompts. `--lang hi` / `--lang mr` for Hindi or Marathi, `--part N` for new lines. |
| `voice check` | Rates each take and says why: noise, 50/60 Hz hum, clipping, too quiet, DC offset, too short, low sample rate; totals per verdict. `--redo-only` lists just the re-takes, `--json` for scripts. |
| `voice consent` | Marks the take holding the consent line; stores its SHA-256 so it can't be swapped. |
| `voice clean` | DeepFilterNet noise removal, then re-checks (`pip install -e .[voice-clean]`, about 1 GB). Voices over voices, echo and clipping still need a re-take. |
| `voice split` | Cuts takes at natural pauses into clips of `--min` 3 to `--max` 15 seconds; `--pause` sets the shortest gap it cuts at (0.25 s). |
| `voice status` | Usable minutes per speaker against the 30-minute goal, and the next step. |
| `voice export` | Copies usable clips into one folder with `manifest.csv` and a `dataset.json` summary (minutes per speaker, what was left out). Sessions without confirmed consent are skipped. |

- Phone formats need `ffmpeg` (Windows: `winget install Gyan.FFmpeg`).
- "Just talk" lines have no text to read, so people who find reading hard can still record.
- Recordings stay on your machine: `voice-samples/` and `voice-dataset/` are git-ignored.

See [`docs/voice-recording-guide.md`](docs/voice-recording-guide.md) for recording tips.

## Commit convention

Commit messages start with the tracker ID so progress updates itself every night:

| Message | Meaning |
| --- | --- |
| `T1.3: add call-graph builder (2h)` | worked on task T1.3, 2 hours |
| `T1.3 done` | task T1.3 finished |
| `E-001: Docker build fails on WSL` | an error occurred (full write-up in the Error & Decision Log) |
| `D-002: chose open-source voice model` | a design decision was made |

## Project documents

- Design: [`docs/superpowers/specs/`](docs/superpowers/specs/) (living version linked inside)
- Current plan: [`docs/superpowers/plans/`](docs/superpowers/plans/)
- Voice sample guide: [`docs/voice-recording-guide.md`](docs/voice-recording-guide.md)

## Roadmap

| Stage | Dates | Result |
| --- | --- | --- |
| S0 Foundations | 30 Nov – 6 Dec 2026 | Skeleton, sandbox, voice samples |
| S1 Understand + Write | 7 – 27 Dec 2026 | README, architecture page, tutorial for any repo |
| S2 Run + Record | 28 Dec 2026 – 24 Jan 2027 | Automatic demo recording |
| S3 Narrate + Edit | 25 Jan – 21 Feb 2027 | Narrated walkthrough in the author's voice |
| S4 Style + Publish | 22 Feb – 14 Mar 2027 | One-click approve and publish |
| S5 Harden + Buffer | 15 – 28 Mar 2027 | Stable v1 |
