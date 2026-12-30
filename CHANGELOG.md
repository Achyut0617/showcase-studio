# Changelog

## Unreleased

### Release integrity
- Verify and unpack a received ZIP into a new private review directory with
  `unpack-package`, optional sender digest comparison, and rollback on copy errors.
- Show member counts and total uncompressed bytes; bound recipient decompression
  to 1024 MiB by default, with an explicit override for larger trusted releases.
- Detect archive replacement or mutation while checking the open file.
- Let recipients check shared ZIPs without the original job via `verify-package`.
- Validate captions, review pages and whole-shot highlights against embedded reports;
  optionally compare an independently supplied archive SHA-256.
- Verify local packages with `showcase verify-release JOB` (or `--json`).
- Require approval and validate ZIP contents before replacing a package or uploading.
- Detect missing, unexpected, duplicate or edited release members without extracting them.

### Short walkthroughs
- Try the [Caption Clock pilot](docs/caption-clock.md) with known output and five checks.
- Use structured Ollama briefs and retry malformed workflow explanations.
- Keep the start command in short plans when it fits alongside the title and lead.
  Simulated commands retain their labels.
- Distinguish Docker permission failures and timeouts from a missing sandbox image.

### Narration, editing and approval
- Run all ten production stages with `showcase run` and stop for review.
  Rendering requires FFmpeg and FFprobe. Use `--until write_script` for text only.
- Choose generic English speech, silent output or opt-in [personal XTTS](docs/personal-voice.md).
  Reuse verified WAVs when resuming the editor.
- Apply [local style references](docs/style.md), replay terminal and code events
  at 25 fps, and assemble a highlight from complete shots for longer walkthroughs.
- Verify decoding, duration, audible narration, captions and checksums.
  Open the generated review page before approving the exact media.
- Package approved previews locally on resume. Use the separate
  [private YouTube upload](docs/youtube.md) command to send a walkthrough.
- Reset older jobs from `write_script` to replace placeholder media stages.

### Local walkthroughs
- Inspect verified duration, chapter ranges and simulation counts with
  `showcase inspect-preview PREVIEW`, optionally as JSON with timed shots.
- Generate an offline video review and escaped transcript with
  `showcase review-preview PREVIEW`, without overwriting existing reviews.
- Reject invalid manifests, non-regular media artifacts and duplicate media streams.
- Check export requirements without rendering with `showcase export JOB --check`.
- Record final duration, shot counts and checksums in each preview report.
- Run `showcase verify-preview` to check the media files in a preview bundle.
- Add optional Ollama analysis and a Compose overlay for local model weights.
- Generate a narration timeline, a text script and SRT/WebVTT drafts after recording.
- Render verified 720p previews with `showcase export JOB` or `--silent`.
  See the [local preview guide](docs/local-preview.md).

### Record (S2b)
- New `record` stage, run after `plan_demo`: every `terminal` and `code` shot in
  `demo_script.json` becomes an asciicast v2 clip in `clips/`, listed in `clips.json`
  in plan order with its length and whether it is simulated.
- Terminal clips type the command at `SHOWCASE_TYPING_CPS` (5 to 60, default 18) and
  replay the output the run stage captured, paced to the shot's screen time, ending with
  how the step finished. Nothing is run again to record it.
- A simulated run, or a command the run report does not have, gives a clip that opens
  with a `SIMULATED` banner and its reason and shows no output.
- Code clips show the file's path and 18 numbered lines from just above the first
  definition. Paths outside the repo, symlinks out, binary files and files over 1 MB
  are skipped with the reason.
- Commands and output are masked again before they reach a clip; terminals are sized
  to their output (80 to 120 columns), with over-long lines cut.
- `showcase record <job>` records the clips again; `--check` lists missing, unreadable,
  too-short or unlabelled clips. Also `make record` and `make record-check`.
- `showcase stages` now shows `record` as built.

### Demo planner (S2b)
- New `plan_demo` stage writes `demo_script.json`: intro, run, architecture, entry,
  notable and outro chapters made of title, diagram, code and terminal shots, built only
  from `brief.json`, `code_map.json` and `run_report.json`. A code shot only points at a
  file that is in the repo; a chapter with nothing behind it is left out.
- A simulated run marks the plan and every terminal shot `simulated`, so the video labels
  it as predicted output; a step that failed in a real run is marked the same way.
- Each shot gets a screen time (title cards at reading speed, terminal clips at the pace
  the step really ran). `SHOWCASE_DEMO_SECONDS` (15 to 600, default 120) caps the length;
  the least important shots are cut first and listed under `dropped`.
- `demo_plan.md` is a readable copy of the plan to check before recording.
- `showcase demo <job>` plans the demo again; `--check` lists every mistake in a
  hand-edited `demo_script.json`. Also `make demo` and `make demo-check`.
- `showcase stages` now shows `plan_demo` as built.

### LLM (D-001)
- Gemini adapter (`core/gemini.py`): the analyze stage writes `brief.json` / `brief.md`
  once `GEMINI_API_KEY` is in `.env`. Default model `gemini-3.5-flash-lite`, set with
  `SHOWCASE_LLM_MODEL`. Standard library only; the key goes in a header, never the URL
  or an error message. Busy and rate-limited replies are retried, honouring Google's
  retry delay. Thinking tokens count as output in the cost log.
- `showcase` reads `./.env` on start (shell variables win), so `SHOWCASE_JOBS_DIR` and
  the other settings in `.env.example` now work without exporting them.
- `showcase doctor` has an `llm` line; `docker compose` passes `.env` to the app.
- `GOOGLE_API_KEY` works when `GEMINI_API_KEY` is not set (the Gemini key still wins).
- A comment after a quoted `.env` value (`KEY="abc" # note`) is no longer read as part
  of the value.

### Run stage
- On Linux the sandbox runs as the owner of the job folder, so `npm install` and
  `pip install --user` can write to it when your uid is not 1000. Root is refused;
  `run_report.json` names the `user`.
- Steps get `HOME=/tmp`, so a uid with no home in the image can still write caches.
- `SHOWCASE_RUN_NETWORK=job`: steps share a private `--internal` network for the job,
  removed afterwards, so a server the run step starts can be reached. Default `none`.
- `SHOWCASE_RUN_TIMEOUT` must be 1 to 3600 seconds; a typo is refused with its name.
- Python projects with `uv.lock` install with `uv sync --frozen`, with `poetry.lock`
  with `poetry install`; their scripts run through `uv run` / `poetry run`. The sandbox
  image now includes uv and Poetry.
- CI builds the sandbox and runs a tiny Node project in it for real (`make e2e` locally).
- Also masked: PyPI and TestPyPI upload tokens, Groq, Replicate, Databricks, Telegram
  bot, Linear and Notion tokens.
- JavaScript projects install and run with pnpm, yarn or bun when that is their lock
  file, and with `npm ci` when they have a `package-lock.json`. The sandbox image now
  includes pnpm and yarn.
- `flutter run` is skipped with a reason: the sandbox has no phone, emulator or browser.
- Also masked: SendGrid, DigitalOcean, Google OAuth client and Shopify secrets, Slack
  and Discord webhook URLs, and hyphenated names such as `X-Api-Key:` and `--api-key=`.
- More secrets masked in the saved output: Hugging Face, npm, Stripe secret and GitLab
  tokens, and `Authorization` / `Bearer` values (the scheme name stays).
- The output tail is plain text: no colour codes, and a progress bar keeps only its
  last frame, so a long download no longer pushes the real error out of the tail.
- Steps run with `NO_COLOR` and without pip's version check or npm's fund, audit and
  update notices.

### Analyze
- Python files that start with a byte order mark (saved by Notepad) parse instead of
  being dropped as errors.
- URL imports (`import ... from "https://deno.land/..."`) are no longer cut off as
  comments.
- TypeScript ESM imports written as `./db.js` resolve to `db.ts`; `.mts` and `.cts`
  files are read as TypeScript.
- Deno, Bun, tsx, Rscript, pwsh and fish `#!` lines are recognised.
- Flagged as sensitive: AWS `credentials`, `.vault-token`, `.terraformrc`, `.keytab`.

### Docs
- SETUP.md runs `./gradlew` and `./mvnw` only when the project ships that wrapper, and
  calls `gradle` or `mvn` otherwise. `compose.yml` is read like `compose.yaml`.
- SETUP.md has steps for Swift (`Package.swift`), Zig (`build.zig`), Elixir (`mix.exs`)
  and Julia (`Project.toml`) projects, and finds Poetry's `[tool.poetry.scripts]`.
- A GitHub or GitLab branch or file page link (`.../tree/dev`) clones that branch and
  names the job after the repo.
- Bun, PDM, Pixi, Nix, Mix, Dart, CocoaPods and NuGet lock files count as generated.
- Skipped: `.ipynb_checkpoints`, `htmlcov`, `.hypothesis`, `.pixi`, `.docusaurus`,
  `.vercel`, `.serverless`, `.sass-cache`, `DerivedData`.
- Flagged as sensitive: `.ppk`, `.p8`, `.pgpass`, `.my.cnf`, `.s3cfg`, `.boto`.

### Commands
- `showcase list --json` and `showcase doctor --json`.
- `showcase stages --json`. `status --json` and `list --json` say whether a job
  `finished` and list its `failed_stages`; `doctor --json` lists `missing_required` and
  `optional_off`.
- A failed run names the stage that stopped, its log and the resume command.
- `make check` runs ruff and the tests, as CI does.
- `make list`, `make stages` and `make status JOB=...`.

### Voice capture
- `voice check` shows how many takes are good, usable and redo (`verdicts` in `--json`),
  and `--redo-only` lists just the takes to record again.
- `voice check` tips to split takes longer than 30 s into clips.
- `voice split --pause` sets the shortest silence it cuts at; a pause of 0 or longer
  than `--min` is refused.
- `voice clean` says clearly when a take is missing or is not a WAV.
- `voice export` writes `dataset.json` (clips, minutes per speaker, what was left out)
  and prints the minutes per speaker.
- `make voice-consent` and `make voice-clean`.
- Recording guide: what to do for each reason `voice check` gives for a re-take.

## 0.1.0 — 2026-12-10

First version that goes past the stubs: it analyses a project, writes its docs,
tries it in a sandbox and records clean voice samples.

### Pipeline
- `analyze`: `ingest.json` (files, languages, manifests, sensitive files) and
  `code_map.json` (symbols, dependency graph, call graph, entry points, hubs).
- `write_docs`: README, SETUP, ARCHITECTURE and TUTORIAL pages, TODOs where only the
  LLM brief could say something.
- `run` (new): install / run / test commands from the manifests, each in a locked-down
  container with a time limit; secrets in the output redacted; `run_report.json` with
  `simulated: true` when the project could not be run for real.
- `publish` waits for `showcase approve`.

### Commands
- `showcase run | resume | status | approve | reset | list | docs | stages`.
- `showcase status` shows whether the project really ran (`run:` line, `"run"` in `--json`).
- `showcase doctor` (new): what is installed, what is missing, and how to fix it.
- `showcase voice new | check | consent | clean | split | status | export`.

### Not yet
- LLM brief (waits on decision D-001), demo planner, recorder, narration, video, style.

## 0.0.1 — 2026-11-30

Stage 0 skeleton: job folder, orchestrator, CLI, Docker sandbox, voice recording guide.
