# From repository to local video

## Make a walkthrough

Install Python 3.11 or newer, Git, FFmpeg with FFprobe and eSpeak NG.
Use an FFmpeg build with the `drawtext` and `ass` filters, libx264 and AAC.
On Debian or Ubuntu, install `ffmpeg espeak-ng fonts-dejavu-core`. On Windows,
put FFmpeg and eSpeak NG on PATH and keep `espeak-ng-data` beside
`espeak-ng.exe` for a portable installation. The Studio Docker image includes
the media tools.

```bash
python -m pip install -e .
showcase doctor
showcase run https://github.com/Achyut0617/showcase-studio
```

For a local repository, use `showcase run ./my-project`. Use `--voice silent`
to skip spoken audio, or follow [personal narration](personal-voice.md) for
XTTS. A [style profile](style.md) guides the shot order and pacing. The default
voice runs locally with eSpeak NG. No analysis model is required.

Use the job path from the command in place of JOB. The last line before
approval points to the next command. `showcase status JOB` prints the review
paths again. Open each `review.html` locally, check the video, transcript
and simulation labels, and review the source excerpts for sensitive details.

| Stage | What to check |
| --- | --- |
| `write_script` | Draft script and timeline in `narration/`. |
| `voice` | Numbered WAV files and `audio.json` with the selected voice and checksums. Silent mode needs no WAV files. |
| `edit_video` | `video/preview-*/showcase.mp4` plus SRT and WebVTT. The editor extends shots for speech and uses the final timings for subtitles. |
| `review` | The video and audio decode, expected duration and codecs match, narration has an audible signal, subtitles match the reviewed shots, and file checksums agree. |
| `publish` | After approval, the ZIP in `publish/` contains only the reviewed media, subtitles, reports and review pages. |

For walkthroughs over one minute, `highlight/` contains a separate preview
made from whole shots that fit within 60 seconds. It preserves the original
shot numbers on screen. A short walkthrough already fits, and a plan made
entirely of shots over 60 seconds has no eligible highlight.

```bash
showcase approve JOB --by "Your Name"
showcase resume JOB
showcase verify-release JOB
showcase verify-release JOB --json
```

Approval binds the project and preview to both reports, pages and their media
checksums. It is a local record and does not verify reviewer identity. Changes
to reviewed media block packaging and upload. The [optional private YouTube
command](youtube.md) requires an approved, packaged job and a channel token.
Approval and resume alone keep everything local.

Before handing a ZIP to someone, run `showcase verify-release JOB` on the
original job. It checks the current approval, validates the ZIP against all
reviewed main/highlight files (including reports and review pages), rejects
extra, duplicate or altered members, and prints the archive SHA-256. It reads
the ZIP without extracting it. JSON output includes archive size, file count,
highlight availability and the review digest. This is an integrity check,
not authentication or an independent content review.

### Check a release you received

Recipients do not need your source repository, job directory, model account,
FFmpeg or voice samples. With Showcase Studio installed, run:

```bash
showcase verify-package path/to/preview.zip
showcase verify-package path/to/preview.zip --json
showcase verify-package path/to/preview.zip --sha256 EXPECTED_DIGEST
```

This reads the ZIP in place. It checks that the main edition and any highlight
contain exactly the expected files; that media hash and size match the embedded
reports; that captions and the HTML review match the generated timeline and
installed page template; and that highlights are ordered whole shots under
the duration limit. It rejects unsafe archive members without extracting them.
Text metadata is limited to 8 MiB per member. Total uncompressed content is
limited to 1024 MiB by default. JSON results show the compressed archive size,
unpacked byte count and file count. Use `--max-unpacked-mib 2048` only if you
expect a larger trusted release. Use the matching Studio version
if a package was generated using an older review template.

Without a separately supplied trustworthy SHA-256, this is a consistency check,
not proof that the sender approved the ZIP. Even matching that digest does not
authenticate the sender or certify the content. It does not decode the video.
Send the SHA-256 printed by `showcase verify-release JOB` separately through
an already trusted channel. Do not open an untrusted ZIP or its HTML just because
it contains a review report.

To prepare a local review directory after those checks:

```bash
showcase unpack-package path/to/preview.zip received-review --sha256 EXPECTED_DIGEST
showcase unpack-package path/to/preview.zip another-review --json
make unpack-package ZIP=path/to/preview.zip DEST=received-review
```

The destination must not exist; its parent must exist. The command verifies
the same open archive, stages only the known review files, checks a supplied
digest before publishing, then copies them into a new folder. It never invokes
the ZIP's extraction methods, follows archive symlinks, starts playback or
runs source code. Under ordinary I/O failures or interrupts it cleans up its
own partial output. Choose a locally controlled destination and allow room for
both staging and the final copy; one GiB of unpacked content can temporarily
need two GiB of free space. After success, open the printed `review.html`
(and `highlight/review.html` if included) if you trust the source. Neither
verifying nor unpacking authenticates the sender or decodes the media.


If the ZIP is missing or damaged but the preview is unchanged, run
`showcase reset JOB --from publish`, approve again after inspecting the
preview, resume, and verify the new package. Upload also requires a valid
packaged release. Old ZIPs are not silently accepted after approval is withdrawn.

## Change the script or resume a job

Use `showcase run ./my-project --until write_script` to read the draft before
synthesis. To customize a line, add a `"narration"` string to the relevant
shot in `demo_script.json`. Simulation labels are always added by the pipeline.
Run `showcase demo JOB --check`, then `showcase reset JOB --from write_script`
and `showcase resume JOB`. To change shot paths, commands, timings or ordering,
reset from `record` instead. Editing `script.txt` alone has no effect.

To change an already rendered voice, run `showcase reset JOB --from voice`
and `showcase resume JOB --voice silent` or choose another voice. Re-planning
with `showcase demo JOB` and recording with `showcase record JOB` also reopen
later stages. These actions withdraw prior approval. Existing previews and
past local releases stay on disk. For jobs from versions with placeholder
media stages, reset from `write_script` and resume.

## Standalone export

To create an independent comparison without changing the pipeline preview or
approval, stop a job after `record` and use these commands. Replace PREVIEW
with the directory printed by export.

```bash
showcase record JOB --check
showcase export JOB --check
showcase export JOB --silent --check --json
showcase export JOB
showcase export JOB --silent
showcase verify-preview PREVIEW
showcase inspect-preview PREVIEW --json
showcase review-preview PREVIEW
```

Preflight checks the recording, timeline and required tools without writing
files. Its duration is an estimate. Standalone export rebuilds the timeline
from the plan, code map and recordings. It uses the generic English voice
or silence and never reads personal samples. Terminal and code shots replay
timed cast events at 25 fps. Diagrams display imports from the code map.
Long lines may be shortened on screen. Use the transcript for full narration.

To check a stored or copied preview, run `showcase verify-preview` on the folder
containing `review.json`. It compares three media files with the recorded sizes
and SHA-256 checksums. It does not authenticate the report or certify the content.
Older bundles without an inventory need to be exported again before verification.

## Review a preview offline

Use `showcase inspect-preview PREVIEW` to verify the bundle and see chapter
ranges, duration, narration mode and simulated-shot counts. Use `--json` for
the same summary plus each shot's text and start/end timestamp in milliseconds.
This uses the final rendered timeline, rather than preflight estimates.

`showcase review-preview PREVIEW` verifies the media and writes `review.html`
alongside it. Open that file locally in a browser to play the MP4, find chapter
timestamps and read the full shot transcript. The page needs no server, network
or model service. Timestamp links open the video at the indicated point where
the browser supports media fragments. Some browsers restrict local subtitle
tracks; use the transcript or the SRT/VTT links in that case.

The page is a snapshot, not a live integrity check. The files must remain together.
To regenerate, move or remove the existing page first; the command never replaces
an existing page. On a filesystem without hard-link support, move the preview
to a local filesystem that supports hard links. Review the transcript and footage
for sensitive content. A generated page does not change approval or publish state.

## Optional local model for the analysis brief

For a host installation start Ollama and run `ollama pull qwen2.5:3b`.
Set both lines in the Studio `.env`, replacing any Gemini model setting.

```dotenv
SHOWCASE_LLM_PROVIDER=ollama
SHOWCASE_LLM_MODEL=qwen2.5:3b
```

The provider contacts the local Ollama chat API on port 11434. It uses the brief JSON
schema to constrain generation. A local model can still produce incorrect paths,
invalid JSON or unsupported claims. Check `brief.json` before relying on it.
The usage log counts tokens and records zero API fees for local inference.
Hardware, power and storage costs are outside that accounting.

### Recover from a failed analysis

Check `logs/analyze.log` and `showcase status JOB`. An HTTP 404 can mean the
selected model is missing. Check `ollama list` against `SHOWCASE_LLM_MODEL`.
A token repetition error means generation stalled. Try a different installed
model, then use `showcase resume JOB`. Studio retries malformed briefs once.

To replace a completed analysis, run `showcase reset JOB --from analyze` and
resume. The next scan moves previous brief files into a `previous-brief-*`
folder inside the job so you can recover edits. The usage log remains cumulative.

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
