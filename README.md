# Project Showcase Studio

A hybrid multi-agent system that turns any codebase into a full technical showcase:
a deep explanation, documentation, a step-by-step tutorial, and a narrated demo video
in the author's own (cloned) voice — published only after the author approves it.

> **Status:** Stage 1 — Understand + Write, in progress. The orchestrator, job folder,
> resumable pipeline, approval gate and Docker sandbox are in place. The `analyze` stage
> fetches the project and writes `ingest.json` (file tree, languages, manifests, sensitive
> files) and `code_map.json` (symbols, dependency graph, Python call graph, entry points,
> hub modules). With an LLM configured it also writes `brief.json` / `brief.md`; until the
> provider is chosen (decision D-001) that step is skipped. The `write_docs` stage turns
> that analysis into `docs/README.md`, `SETUP.md`, `ARCHITECTURE.md` and `TUTORIAL.md`:
> folder tree, Mermaid dependency graph, install/run/test steps that cite their manifest,
> env var names from `.env.example`, and a guided read of the code in the order it runs.
> Anything only the LLM brief could say is left as a visible `TODO (author)`. Every other
> agent is still a stub. **Voice capture** (`showcase voice`) writes a reading script with a
> consent line, checks every recorded take and can clean background noise.

## Folder structure

```
showcase-studio/
├── src/showcase/
│   ├── cli.py              the `showcase` command
│   ├── core/               the backbone: job folder, stage order, orchestrator, LLM interface
│   ├── agents/             one folder per pipeline agent
│   │   ├── analyzer/       stage `analyze`: file tree, code map, brief
│   │   ├── docs/           stage `write_docs`: README, SETUP, ARCHITECTURE, TUTORIAL
│   │   └── runner/         stage `run`: the locked-down Docker sandbox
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
showcase list                                               # every job, where it stopped, time, approval
showcase stages                                             # pipeline order; which agents are built
showcase --version
```

Run only part of the pipeline, or re-run part of a job:

```bash
showcase run <repo> --until write_docs                      # stop once the docs are written
showcase resume jobs/<job> --until record                   # carry on, stop again after record
showcase reset jobs/<job> --from write_docs                 # re-open write_docs and every later stage
showcase status jobs/<job> --json                           # stages, next stage, time, approval as JSON
```

`reset` also withdraws any approval: the output is about to change, so it has to be
reviewed and approved again before `publish` will run.

Jobs go to `./jobs` unless `--jobs-dir` or the `SHOWCASE_JOBS_DIR` environment variable
says otherwise. `status` prints the job's source, each stage's state, how long each finished stage took,
the total time, the next stage to run and who approved the job.

Build the sandbox image (untrusted projects only ever run inside it, with no network,
no capabilities and a read-only root filesystem; only the environment variables the run
stage names explicitly are passed in, and `/tmp` is a size-limited tmpfs, 512m by default):

```bash
docker build -t showcase-sandbox:base sandbox/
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
it tells you which takes to keep and which to record again.

```bash
showcase voice new --name "Achyut Yesare" --project Revivo --project NearbyConnect
#   -> voice-samples/achyut-yesare-<date>-part1/script.md  (line 1 = your consent)
#   record each take as WAV into .../takes/, then:
showcase voice check voice-samples/achyut-yesare-<date>-part1/takes
#   GOOD / USABLE / REDO per take, in plain words, plus total usable minutes
showcase voice clean voice-samples/achyut-yesare-<date>-part1/takes   # optional
showcase voice new --name "Achyut Yesare" --part 2           # next session, new lines
```

- `--lang hi` or `--lang mr` gives Hindi or Marathi starter scripts.
- "Just talk" lines have no text to read, so people who find reading hard can still record.
- `voice clean` needs `pip install -e .[voice-clean]` (DeepFilterNet, about 1 GB). It
  removes steady noise (fans, traffic, hum); voices over voices, echo and clipping still
  need a re-take.
- Recordings stay on your machine: `voice-samples/` is git-ignored.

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
