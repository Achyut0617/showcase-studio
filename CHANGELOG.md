# Changelog

## Unreleased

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
