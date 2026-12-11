# Voice Sample Recording Guide

The voice clone can only sound as good as the recordings it learns from. This guide
gets you clean, consistent samples in about an hour. Do it once, in Stage 0, so the
samples are ready when voice work starts in Stage 3.

## Target

- **Total:** 30 minutes of clean speech, in 3 sessions of about 10 minutes each.
- **Style:** your natural "explaining code to a friend" voice, the voice you want in
  the videos. Not a reading-aloud voice.
- **Language:** English for v1 (Marathi/Hindi samples can come later for those versions).

## Setup

1. **Room:** small, quiet room with soft things around (bed, curtains, cupboard of
   clothes). Avoid empty rooms with echo. Turn off fans and AC; close windows.
2. **Mic:** a wired earphone mic or USB mic is fine. Keep it 10–15 cm from your mouth,
   slightly to the side so breaths don't hit it directly. Laptop built-in mics are a
   last resort.
3. **Software:** Audacity (free) or any recorder that saves WAV.
4. **Format:** WAV, 44.1 kHz or 48 kHz, 16-bit or 24-bit, **mono**.
5. **Level:** speak normally and check the meter peaks around −12 dB; never hitting 0 dB (red).

## What to read

Mix these in each session so the model hears your full range:

- **Explaining your own projects** (unscripted is best): walk through how NearbyConnect,
  StealthLedger or Smartscholar works, as if to an interviewer.
- **Technical sentences** with terms the videos will use: "The orchestrator runs each
  stage inside a Docker container with the network disabled." / "We parse the code
  with tree-sitter and build a dependency graph."
- **Numbers, versions and names:** "Python 3.12", "port 8080", "GitHub", "PostgreSQL",
  "API", "JSON", "CUDA".
- **Different moods:** calm explanation, a slightly excited "and this is the cool part",
  a question ("so why does this matter?").

## Recording rules

- Record each session in one sitting, same mic position, same room.
- Leave 1 second of silence at the start and end.
- If you stumble, pause, then repeat the sentence. Cut the mistake later; don't stop the recording.
- Drink water; avoid recording with a cold or right after shouting.

## Let the tool guide you

```bash
showcase voice new --name "Your Name" --project YourProject   # makes script.md to read
showcase voice check voice-samples/<session>/takes            # keep or re-record each take
```

The script starts with a consent line, mixes the kinds of lines listed above and adds
"just talk" prompts. `voice check` flags noise, electrical hum, clipping, low volume,
DC offset, short takes and a wrong sample rate, with a tip for each. After that:
`voice consent` (the take with line 1), `voice split`, `voice status`, `voice export`.

## Recording with only a phone, in a noisy place

You don't need a studio. These matter far more than the microphone:

1. **Pick the quietest 30 minutes of the day.** Late night or early morning, when traffic,
   neighbours and pressure cookers are quiet.
2. **Make a small soft corner.** Sit facing a cupboard of clothes, or put a blanket over
   your head and the phone. Soft things stop echo from bare walls and tin roofs.
3. **Unplug the charger** and switch off fans and tube lights while recording: they
   cause the 50 Hz hum `voice check` warns about.
4. **Hold the phone one hand-span away**, slightly to the side of your mouth, and use the
   phone's own voice recorder or WhatsApp-style voice notes. Any format works.
5. **Record 1-2 minute takes** and run `showcase voice check` after the first one. Fix the
   room before recording the rest, not after.
6. **If someone talks in the background, record that line again.** Cleaning removes fans
   and traffic, but not other voices.

## Files

```
voice-samples/
  your-name-20261209-part1/
    script.md      what to read
    consent.json   who agreed, when, the exact sentence
    takes/         your WAV files (take-01.wav, take-02.wav ...)
    quality.json   written by `showcase voice check`
  your-name-20261210-part2/
  ...
```

`voice-samples/` is in `.gitignore`: **your voice never goes to GitHub.** Keep a
private backup (an external drive or private cloud folder).

## When `voice check` says redo

| What it says | What to do |
|---|---|
| too much background noise | `showcase voice clean <take>`; if it is still redo, record at a quieter time (late night, early morning) or in a smaller room with soft things around (a wardrobe of clothes works) |
| too loud (clipping) | hold the phone a little further away or lower the input level; cleaning cannot repair clipped sound |
| too quiet | move to one hand-span from the mic, or raise the input level |
| sample rate too low | set the recorder app to "high quality", 44100 or 48000 Hz |
| only a few seconds long | read at least one full line per take; 1-2 minutes is ideal |
| electrical hum | unplug the charger, move away from fans and tube lights, or run `voice clean` |
| a long take (tip only) | `showcase voice split <takes>` cuts it into 3-15 s clips; use `--pause 0.4` if it cuts at tiny gaps |

`showcase voice check <takes> --redo-only` lists just the takes to record again.

## Checklist

- [ ] Quiet room, fan/AC off
- [ ] WAV (or a phone format with ffmpeg installed), 44.1 or 48 kHz
- [ ] Peaks around −12 dB, no clipping
- [ ] 3 sessions × ~10 min (`showcase voice status` shows how far you are)
- [ ] Consent take confirmed (`showcase voice consent <take>`)
- [ ] Mistakes trimmed, long silences cut to under 1 s
- [ ] Files named as above, backed up privately
- [ ] Mark task **T0.4** done: commit `T0.4 done` or set it in the tracker
