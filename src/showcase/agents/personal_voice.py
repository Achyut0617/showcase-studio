"""Optional XTTS-v2 narration from the exact take confirmed by voice consent."""

import hashlib
import os
import shutil
import sys
import tempfile
import wave
from array import array
from collections.abc import Iterable
from datetime import date, datetime
from importlib.util import find_spec
from pathlib import Path

from showcase.voice_capture.quality import AUDIO_FORMATS, REDO, AudioError, check_file, to_wav
from showcase.voice_capture.script import CONSENT
from showcase.voice_capture.session import read_consent


def _directory(setting: str) -> Path:
    value = os.environ.get(setting, "").strip()
    if not value or not Path(value).expanduser().is_dir():
        raise ValueError(f"Set {setting} to a local folder for XTTS narration")
    return Path(value).expanduser().resolve()


def _confirmed_take(session: Path) -> tuple[str, bytes]:
    # Check the bytes we will pass to XTTS. Reopening the original after a slow
    # model load would let a replaced recording bypass the consent check.
    try:
        consent = session / "consent.json"
        if consent.is_symlink() or not consent.is_file():
            raise ValueError
        record = read_consent(session)
        speaker = record["speaker"]
        date.fromisoformat(record["date"])
        datetime.fromisoformat(record["confirmed_at"])
        if record["status"] != "recorded" or not isinstance(speaker, str) or not speaker.strip():
            raise ValueError
        expected = CONSENT[record["lang"]].format(name=speaker.strip(), date=record["date"])
        if record["consent_text"] != expected:
            raise ValueError
        relative = Path(record["take"])
        take = (session / relative).resolve(strict=True)
        suffix = take.suffix.lower()
        if (relative.is_absolute() or session not in take.parents or not take.is_file()
                or suffix not in AUDIO_FORMATS):
            raise ValueError
        data = take.read_bytes()
        if not data or hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "XTTS needs an unchanged, confirmed consent take in SHOWCASE_VOICE_SESSION. "
            "Check the recording and run `showcase voice consent <take>`."
        ) from exc
    return suffix, data


def verified_inputs() -> tuple[Path, str, bytes]:
    """Preflight checks local inputs without importing PyTorch or writing files."""
    suffix, data = _confirmed_take(_directory("SHOWCASE_VOICE_SESSION"))
    if suffix != ".wav" and not shutil.which("ffmpeg"):
        raise ValueError("Install ffmpeg to use a phone recording with XTTS")
    model = _directory("SHOWCASE_XTTS_MODEL")
    for name in ("config.json", "model.pth", "vocab.json"):
        if not (model / name).is_file():
            raise ValueError(f"SHOWCASE_XTTS_MODEL is missing {name}")
    if any(find_spec(name) is None for name in ("TTS", "torch", "torchaudio")):
        raise ValueError('Install XTTS dependencies with python -m pip install -e ".[voice-clone]"')
    return model, suffix, data


def _load_model(directory: Path):
    import torch
    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.tts.models.xtts import Xtts

    config = XttsConfig()
    config.load_json(str(directory / "config.json"))
    model = Xtts(config)
    model.load_checkpoint(config, checkpoint_dir=str(directory), eval=True)
    return model.to("cuda" if torch.cuda.is_available() else "cpu")


def _write_wav(path: Path, values: Iterable[float]) -> None:
    """XTTS-v2 returns a mono float waveform at 24 kHz."""
    samples = array("h", (max(-32768, min(32767, round(float(x) * 32767))) for x in values))
    if not any(samples):
        raise ValueError("Empty XTTS narration audio")
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24000)
        audio.writeframes(samples.tobytes())


def render_personal(rows: list[dict], folder: Path) -> None:
    directory, suffix, data = verified_inputs()
    with tempfile.TemporaryDirectory() as scratch:
        sample = Path(scratch) / f"reference{suffix}"
        sample.write_bytes(data)
        try:
            if suffix != ".wav":
                sample = to_wav(sample, sample.parent)
            if check_file(sample).verdict == REDO:
                raise ValueError("The XTTS consent recording needs a re-take")
        except AudioError as exc:
            raise ValueError("Could not decode the XTTS consent recording") from exc
        try:
            model = _load_model(directory)
            conditioning, embedding = model.get_conditioning_latents(audio_path=[str(sample)])
        except Exception as exc:
            raise ValueError(
                "XTTS could not load the local model or reference. "
                "Check the voice-clone dependencies and XTTS-v2 files."
            ) from exc
    # The temporary recording is gone. Reuse the same conditioning for every
    # shot in this run without persisting a speaker embedding or training a model.
    for index, row in enumerate(rows, 1):
        try:
            result = model.inference(
                row["text"], "en", conditioning, embedding, enable_text_splitting=True,
            )
            _write_wav(folder / f"{index}.wav", result["wav"])
        except Exception as exc:
            raise ValueError(f"XTTS narration failed at shot {index}") from exc
