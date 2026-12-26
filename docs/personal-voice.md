# Narrate a walkthrough in your own voice

Use `--voice xtts` to generate English narration on this machine from one
recording of your own voice. The standard eSpeak NG and silent modes never
read your voice samples.

## Set up the model

In a Python 3.11 or 3.12 virtual environment, install the optional dependencies
from the Showcase Studio checkout.

```bash
python -m pip install -e ".[voice-clone]"
```

The extra includes PyTorch, torchaudio and Coqui TTS. XTTS uses CUDA when
available and otherwise runs on the CPU. See [Coqui's installation guide](https://coqui-tts.readthedocs.io/en/latest/installation.html)
for platform-specific PyTorch builds.

Review the [XTTS-v2 model card and license](https://huggingface.co/coqui/XTTS-v2)
before use. Put a trusted local copy of `config.json`, `model.pth` and
`vocab.json` in a separate folder outside any repository you want to showcase.
Showcase never downloads weights. Use a writable working copy because
[Coqui can update older checkpoints while loading them](https://github.com/idiap/coqui-ai-TTS/blob/v0.29.0/TTS/tts/models/xtts.py#L589-L602).

## Confirm your recording

If you already have a confirmed [voice session](voice-recording-guide.md),
use its folder for `SHOWCASE_VOICE_SESSION`. To create one, run
`showcase voice new --name "Your Name" --minutes 1`. Open the generated
`script.md`, read line 1 aloud first and continue with a few lines in your
usual speaking voice. Record only yourself. Save the take as `takes/first.wav`
inside the session folder.

Replace `SESSION` with the folder printed by `voice new`. Listen to the take
and confirm it only if it contains your spoken consent and passes the checks.

```bash
showcase voice check SESSION/takes/first.wav
showcase voice consent SESSION/takes/first.wav
```

The consent record ties your confirmation to these exact bytes. The tool
checks the local record and audio quality, but cannot verify who spoke or
what they said. If you edit the recording, listen and confirm it again.

## Render and review

In PowerShell, replace both paths with your own folders. In a POSIX shell
use `export NAME="/path/to/folder"` for each variable.

```powershell
$env:SHOWCASE_VOICE_SESSION = "C:\private\voice-samples\your-session"
$env:SHOWCASE_XTTS_MODEL = "C:\models\xtts-v2"
showcase run ./my-project --until write_script
```

Replace `JOB` with the printed job path. Read `JOB/narration/script.txt`
before giving the script your voice. If the plan needs changes, edit
`JOB/demo_script.json`, reset from `record` and resume through `write_script`
to regenerate the draft.

```bash
showcase resume JOB --voice xtts --until review
```

Use `--voice xtts` each time a run or resume will synthesize personal speech.
If the voice stage has already finished, `showcase reset JOB --from voice`
reopens it and withdraws any previous approval. FFmpeg and FFprobe are
required to render the video.

The [XTTS model](https://coqui-tts.readthedocs.io/en/latest/models/xtts.html)
uses the confirmed take as a reference. Showcase removes its temporary copy
after computing speaker features, keeps those features in memory and saves
the generated 24 kHz mono WAVs under `JOB/narration`. Keep the job private.
Check pronunciations and timing on the printed review page before approval.
