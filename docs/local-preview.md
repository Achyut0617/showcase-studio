# From repository to local video

## Run without a model

Use Python 3.11 or newer. From the Showcase Studio checkout, install the CLI and
point it at a local Git repository or a GitHub URL. For the simplest demo, use a
small project with a README and an entry point.

```bash
python -m pip install -e .
showcase run https://github.com/Achyut0617/Smartscholar --until write_script
```

Use the job path printed by the command in place of JOB below. On Debian or
Ubuntu the media packages are `ffmpeg espeak-ng fonts-dejavu-core`. The Studio
Docker image already includes them. FFmpeg needs drawtext, libx264 and AAC.

```bash
showcase demo JOB --check
showcase record JOB --check
showcase export JOB --check
showcase export JOB --silent --check --json
showcase export JOB
showcase export JOB --silent
showcase verify-preview JOB/video/preview-<id>
```

Preflight checks the recording, timeline and required tools without writing files.
Its duration is an estimate: render timing can grow to fit the voice track and
video frames. JSON preflight prints a summary on success and exits nonzero on
failure. Copy the actual preview folder printed by export to the verify command.

The first render uses a generic English eSpeak NG voice. The silent render includes a
silent audio track. Neither reads voice samples. Both are private previews.
Review the recorded output for sensitive information before sharing anything.

## What gets rendered

1. The script stage pairs the plan with clips by chapter ID and shot number.
   Read `narration/script.txt` alongside `narration/timeline.json`. The drafts
   use shot descriptions and estimated reading time. Editing the drafts alone
   does not affect the export.
2. Export rebuilds the timeline from the plan and recorded clips. It uses a
   still snapshot of up to 12 lines from each cast. Title and diagram shots
   use text cards. Simulated terminal shots carry a visible label.
3. Speech can lengthen a shot. Final subtitles follow the adjusted durations.
   FFprobe checks the H.264 video and AAC audio against the timeline.
4. Each successful run prints a new `video/preview-*` folder with
   `showcase.mp4`, `showcase.srt`, `showcase.vtt` and `review.json`.
   Long text may be shortened on cards. Use the sidecar captions for full text.

Export requires a completed record stage. For missing clips, inspect
`clips.json` and correct the plan or source. After editing the plan, run
`showcase reset JOB --from record` and `showcase resume JOB --until write_script`.
This withdraws approval and regenerates the clips and drafts. Old previews remain
on disk. Export does not approve, publish or upload files.

To check a stored or copied preview, run `showcase verify-preview` on the folder
containing `review.json`. It compares three media files with the recorded sizes
and SHA-256 checksums. It does not authenticate the report or certify the content.
Older bundles without an inventory need to be exported again before verification.

## Optional local model for the analysis brief

For a host installation start Ollama and run `ollama pull qwen2.5:3b`.
Set both lines in the Studio `.env`, replacing any Gemini model setting.

```dotenv
SHOWCASE_LLM_PROVIDER=ollama
SHOWCASE_LLM_MODEL=qwen2.5:3b
```

The provider contacts the local Ollama chat API on port 11434. It uses JSON
mode for the analysis brief. A local model can still produce incorrect paths,
invalid JSON or unsupported claims. Check `brief.json` before relying on it.
The usage log counts tokens and records zero API fees for local inference.
Hardware, power and storage costs are outside that accounting.

### Docker Compose

Run these commands from the project root. The first pull needs network access
and local disk space for model weights. The service stores weights in a named
volume and has no published host port. The commands below use the default
model. If you change `SHOWCASE_LOCAL_MODEL`, pull the same tag.

```bash
docker compose -f docker-compose.yml -f compose.ollama.yml up -d --wait ollama
docker compose -f docker-compose.yml -f compose.ollama.yml exec ollama ollama pull qwen2.5:3b
docker compose -f docker-compose.yml -f compose.ollama.yml run --build --rm showcase run https://github.com/Achyut0617/Smartscholar --until write_script
docker compose run --rm showcase export /data/jobs/JOB_NAME
docker compose -f docker-compose.yml -f compose.ollama.yml down
```

The app runs as UID 1000 and needs write access to the host jobs directory.
The Compose app has no Docker socket. Without the separate sandbox, commands
may be simulated. Check `run_report.json` and the on-screen labels.
