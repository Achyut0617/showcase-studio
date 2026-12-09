"""Check a voice take and say in plain words whether to keep it.

Reads WAV files with the standard library (numpy is used when installed, for speed).
The signal is cut into 20 ms frames; the loudest frames are the speech level and the
quietest are the room's noise floor, so their difference estimates the signal-to-noise
ratio without needing a separate silence recording.
"""

from __future__ import annotations

import math
import wave
from dataclasses import asdict, dataclass, field
from pathlib import Path

FRAME_SECONDS = 0.02
CLIP_LEVEL = 0.99  # samples at or above this fraction of full scale count as clipped

GOOD, USABLE, REDO = "good", "usable", "redo"


class AudioError(Exception):
    """The file is not a WAV the checker can read."""


@dataclass
class QualityReport:
    file: str
    seconds: float
    sample_rate: int
    channels: int
    peak_db: float  # dBFS of the loudest sample (0 = full scale)
    speech_db: float  # level of the loud (speech) frames
    noise_db: float  # level of the quiet (room) frames
    snr_db: float
    clipped_percent: float
    speech_percent: float  # share of the take that holds speech
    verdict: str = GOOD
    problems: list[str] = field(default_factory=list)
    tips: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _db(value: float) -> float:
    return 20 * math.log10(value) if value > 1e-9 else -180.0


def _percentile(sorted_values: list[float], fraction: float) -> float:
    if not sorted_values:
        return 0.0
    index = min(len(sorted_values) - 1, max(0, round(fraction * (len(sorted_values) - 1))))
    return sorted_values[index]


def read_wav(path: Path) -> tuple:
    """Return (mono samples in -1..1 as a numpy array or list, sample rate, channel count)."""
    try:
        with wave.open(str(path), "rb") as w:
            channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
            raw = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as exc:
        raise AudioError(
            f"{path.name}: not a readable WAV file ({exc}). Export the take as WAV "
            "(PCM) from your recorder, or convert it: ffmpeg -i take.m4a take.wav"
        ) from exc
    if width not in (1, 2, 3, 4):
        raise AudioError(f"{path.name}: unsupported sample width {width} bytes")
    return _decode(raw, width, channels), rate, channels


def _numpy():
    """numpy when installed (pip install .[fast]), else None: every check works without it."""
    try:
        import numpy
    except ImportError:
        return None
    return numpy


def _decode(raw: bytes, width: int, channels: int):
    np = _numpy()
    full = float(2 ** (8 * width - 1))
    if np is not None:
        if width == 3:
            b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
            ints = (b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16))
            ints = np.where(ints >= 1 << 23, ints - (1 << 24), ints)
        else:
            dtype = {1: np.uint8, 2: "<i2", 4: "<i4"}[width]
            ints = np.frombuffer(raw, dtype=dtype).astype(np.float64)
            if width == 1:
                ints = ints - 128
        data = np.asarray(ints, dtype=np.float64) / full
        if channels > 1:
            data = data[: len(data) - len(data) % channels].reshape(-1, channels).mean(axis=1)
        return data
    values = []
    for i in range(0, len(raw) - width + 1, width):
        chunk = raw[i : i + width]
        if width == 1:
            values.append(chunk[0] - 128)
        else:
            values.append(int.from_bytes(chunk, "little", signed=True))
    if channels > 1:
        values = [sum(values[i : i + channels]) / channels
                  for i in range(0, len(values) - channels + 1, channels)]
    return [v / full for v in values]


def _frame_levels(samples, rate: int) -> list[float]:
    """dBFS of every 20 ms frame, sorted from quietest to loudest."""
    n = max(1, int(rate * FRAME_SECONDS))
    np = _numpy()
    if np is not None:
        x = np.asarray(samples, dtype=np.float64)
        count = len(x) // n
        if count == 0:
            return []
        rms = np.sqrt((x[: count * n].reshape(count, n) ** 2).mean(axis=1))
        levels = np.where(rms > 1e-9, 20 * np.log10(np.maximum(rms, 1e-12)), -180.0)
        return sorted(levels.tolist())
    frames = []
    for start in range(0, len(samples) - n + 1, n):
        chunk = samples[start : start + n]
        frames.append(_db(math.sqrt(sum(x * x for x in chunk) / n)))
    return sorted(frames)


def analyse(samples, rate: int) -> dict:
    """Levels of one mono signal: peak, speech, noise, SNR, clipping, speech share."""
    frames = _frame_levels(samples, rate)
    np = _numpy()
    if np is not None and len(samples):
        a = np.abs(np.asarray(samples, dtype=np.float64))
        peak, clipped = float(a.max()), int((a >= CLIP_LEVEL).sum())
    else:
        peak = max((abs(x) for x in samples), default=0.0)
        clipped = sum(1 for x in samples if abs(x) >= CLIP_LEVEL)
    speech = _percentile(frames, 0.90)
    noise = _percentile(frames, 0.10)
    active = sum(1 for f in frames if f > speech - 20) if frames else 0
    return {
        "peak_db": round(_db(peak), 1),
        "speech_db": round(speech, 1),
        "noise_db": round(noise, 1),
        "snr_db": round(speech - noise, 1),
        "clipped_percent": round(100 * clipped / max(1, len(samples)), 3),
        "speech_percent": round(100 * active / max(1, len(frames)), 1),
    }


def judge(report: QualityReport) -> QualityReport:
    """Fill verdict, problems and tips. Any 'redo' problem makes the verdict redo."""
    redo, warn = [], []
    tips = report.tips
    if report.sample_rate < 16000:
        redo.append(f"sample rate {report.sample_rate} Hz is too low for a voice clone")
        tips.append("Set the recorder to 44100 or 48000 Hz (often called 'high quality').")
    if report.seconds < 3:
        redo.append(f"only {report.seconds:.1f} s long")
        tips.append("Record at least one full line; 1-2 minutes per take is ideal.")
    if report.clipped_percent > 0.1:
        redo.append(f"too loud: {report.clipped_percent:.2f}% of the sound is cut off (clipping)")
        tips.append("Move the mic a little further away or turn the input level down.")
    if report.peak_db < -30:
        redo.append(f"too quiet: loudest point is {report.peak_db:.0f} dB")
        tips.append("Move closer to the mic (one hand-span) or turn the input level up.")
    elif report.peak_db < -20:
        warn.append(f"a bit quiet: loudest point is {report.peak_db:.0f} dB")
    if report.snr_db < 15:
        redo.append(f"too much background noise: voice is only {report.snr_db:.0f} dB "
                    "louder than the room")
        tips.append("Try `showcase voice clean` on this take, or record in a quieter "
                    "corner / at a quieter time (late night, early morning).")
    elif report.snr_db < 25:
        warn.append(f"some background noise: voice is {report.snr_db:.0f} dB above the room")
        tips.append("Usable, but `showcase voice clean` may improve it.")
    if report.speech_percent < 30 and report.seconds >= 3:
        warn.append(f"mostly silence: speech fills only {report.speech_percent:.0f}% of the take")
    report.problems = redo + warn
    report.verdict = REDO if redo else USABLE if warn else GOOD
    return report


def check_file(path: str | Path) -> QualityReport:
    path = Path(path)
    samples, rate, channels = read_wav(path)
    levels = analyse(samples, rate)
    report = QualityReport(
        file=str(path), seconds=round(len(samples) / rate, 2) if rate else 0.0,
        sample_rate=rate, channels=channels, **levels,
    )
    return judge(report)


def wav_files(target: str | Path) -> list[Path]:
    """A single .wav file, or every .wav in a folder (not recursive), sorted by name."""
    target = Path(target)
    if target.is_dir():
        return sorted(p for p in target.glob("*.wav") if p.is_file())
    if target.is_file():
        return [target]
    raise AudioError(f"{target}: no such file or folder")


def format_report(report: QualityReport) -> str:
    mark = {GOOD: "GOOD  ", USABLE: "USABLE", REDO: "REDO  "}[report.verdict]
    head = (f"{mark} {Path(report.file).name}  {report.seconds:.1f}s  "
            f"{report.sample_rate} Hz  peak {report.peak_db:.0f} dB  SNR {report.snr_db:.0f} dB")
    lines = [head]
    lines += [f"       - {p}" for p in report.problems]
    lines += [f"       tip: {t}" for t in report.tips]
    return "\n".join(lines)
