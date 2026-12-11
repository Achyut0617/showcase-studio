"""Check a voice take and say in plain words whether to keep it.

Reads WAV files with the standard library (numpy is used when installed, for speed).
Phone recordings (.m4a, .mp3, .opus, .amr ...) are converted to WAV with ffmpeg first.
The signal is cut into 20 ms frames; the loudest frames are the speech level and the
quietest are the room's noise floor, so their difference estimates the signal-to-noise
ratio without needing a separate silence recording.
"""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
import wave
from dataclasses import asdict, dataclass, field
from pathlib import Path

FRAME_SECONDS = 0.02
CLIP_LEVEL = 0.99  # samples at or above this fraction of full scale count as clipped
DC_LIMIT = 0.02  # an average this far from zero wastes headroom and clicks at cuts
SPLIT_AFTER_SECONDS = 30.0  # cloning tools train on clips of about 3-15 s

GOOD, USABLE, REDO = "good", "usable", "redo"

# What phones and voice-note apps save. Read through ffmpeg; WAV needs nothing extra.
PHONE_FORMATS = (".m4a", ".mp3", ".aac", ".ogg", ".opus", ".flac", ".amr", ".3gp", ".webm",
                 ".wma")
AUDIO_FORMATS = (".wav", *PHONE_FORMATS)
FFMPEG_HINT = (
    "install ffmpeg (Windows: winget install Gyan.FFmpeg, Ubuntu: sudo apt install ffmpeg, "
    "macOS: brew install ffmpeg), or export the take as WAV from the recorder app"
)
_run = subprocess.run  # replaced in tests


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
    hum_hz: int = 0  # 50 or 60 when mains hum is heard in the pauses, else 0
    dc_offset: float = 0.0  # average sample value; far from 0 = a mic/sound-card fault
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
    """dBFS of every 20 ms frame, in time order."""
    n = max(1, int(rate * FRAME_SECONDS))
    np = _numpy()
    if np is not None:
        x = np.asarray(samples, dtype=np.float64)
        count = len(x) // n
        if count == 0:
            return []
        rms = np.sqrt((x[: count * n].reshape(count, n) ** 2).mean(axis=1))
        levels = np.where(rms > 1e-9, 20 * np.log10(np.maximum(rms, 1e-12)), -180.0)
        return levels.tolist()
    frames = []
    for start in range(0, len(samples) - n + 1, n):
        chunk = samples[start : start + n]
        frames.append(_db(math.sqrt(sum(x * x for x in chunk) / n)))
    return frames


def _tone_share(segment, rate: int, freqs: tuple[float, ...]) -> float:
    """Share of the segment's energy that sits at the given frequencies (0..about 1)."""
    np = _numpy()
    count = len(segment)
    if count == 0:
        return 0.0
    if np is not None:
        x = np.asarray(segment, dtype=np.float64)
        energy = float((x * x).sum())
        t = np.arange(count) / rate
        power = sum(float(np.dot(x, np.cos(2 * math.pi * f * t))) ** 2
                    + float(np.dot(x, np.sin(2 * math.pi * f * t))) ** 2 for f in freqs)
    else:
        energy = sum(v * v for v in segment)
        power = 0.0
        for f in freqs:
            w = 2 * math.pi * f / rate
            re = sum(v * math.cos(w * i) for i, v in enumerate(segment))
            im = sum(v * math.sin(w * i) for i, v in enumerate(segment))
            power += re * re + im * im
    return power / (count / 2 * energy) if energy > 0 else 0.0


def detect_hum(samples, rate: int, frames: list[float], noise_db: float) -> int:
    """50 or 60 when electrical hum fills the pauses between words, else 0.

    Looks only at the longest pause (frames near the noise floor), so speech does not
    hide or fake it. A pure hum scores about 1, white noise close to 0.
    """
    n = max(1, int(rate * FRAME_SECONDS))
    best_start, best_len, start = 0, 0, None
    for i, level in enumerate([*frames, 999.0]):
        if level <= noise_db + 6:
            start = i if start is None else start
        elif start is not None:
            if i - start > best_len:
                best_start, best_len = start, i - start
            start = None
    if best_len * FRAME_SECONDS < 0.2 or noise_db < -65:
        return 0
    first = best_start * n
    segment = samples[first : first + min(best_len * n, rate)]
    shares = {base: _tone_share(segment, rate, (base, 2 * base, 3 * base)) for base in (50, 60)}
    base = max(shares, key=shares.get)
    return base if shares[base] > 0.3 else 0


def analyse(samples, rate: int) -> dict:
    """Levels of one mono signal: peak, speech, noise, SNR, clipping, speech share."""
    timeline = _frame_levels(samples, rate)
    frames = sorted(timeline)
    np = _numpy()
    if np is not None and len(samples):
        a = np.abs(np.asarray(samples, dtype=np.float64))
        peak, clipped = float(a.max()), int((a >= CLIP_LEVEL).sum())
        dc = float(np.mean(samples))
    else:
        peak = max((abs(x) for x in samples), default=0.0)
        clipped = sum(1 for x in samples if abs(x) >= CLIP_LEVEL)
        dc = sum(samples) / len(samples) if len(samples) else 0.0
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
        "hum_hz": detect_hum(samples, rate, timeline, noise),
        "dc_offset": round(dc, 4),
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
    if report.hum_hz:
        warn.append(f"electrical hum at {report.hum_hz} Hz in the pauses")
        tips.append("Unplug the laptop/phone charger while recording and move away from fans, "
                    "tube lights and fridges. `showcase voice clean` also removes hum well.")
    if abs(report.dc_offset) > DC_LIMIT:
        warn.append(f"DC offset of {report.dc_offset:+.3f}: the wave is shifted off centre")
        tips.append("Usually a cheap mic or sound card. In Audacity: Effect > Normalize with "
                    "'Remove DC offset' ticked; try another mic or USB port if it comes back.")
    if report.seconds > SPLIT_AFTER_SECONDS and not redo:
        tips.append(f"This take is {report.seconds:.0f} s long; run `showcase voice split` to "
                    "cut it into 3-15 s clips before exporting.")
    if report.speech_percent < 30 and report.seconds >= 3:
        warn.append(f"mostly silence: speech fills only {report.speech_percent:.0f}% of the take")
    report.problems = redo + warn
    report.verdict = REDO if redo else USABLE if warn else GOOD
    return report


def to_wav(source: Path, out_dir: Path) -> Path:
    """Convert a phone recording to a 16-bit WAV in ``out_dir`` with ffmpeg."""
    exe = shutil.which("ffmpeg")
    if exe is None:
        raise AudioError(f"{source.name}: reading {source.suffix} files needs ffmpeg - "
                         + FFMPEG_HINT)
    target = Path(out_dir) / f"{source.stem}.wav"
    result = _run([exe, "-nostdin", "-loglevel", "error", "-y", "-i", str(source),
                   "-c:a", "pcm_s16le", str(target)], capture_output=True, text=True)
    if result.returncode != 0 or not target.is_file():
        raise AudioError(f"{source.name}: ffmpeg could not read it ({result.stderr.strip()})")
    return target


def load(path: str | Path) -> tuple:
    """(mono samples, sample rate, channels) of a WAV or phone recording."""
    path = Path(path)
    if path.suffix.lower() in PHONE_FORMATS:
        with tempfile.TemporaryDirectory() as tmp:
            return read_wav(to_wav(path, Path(tmp)))
    return read_wav(path)


def check_file(path: str | Path) -> QualityReport:
    path = Path(path)
    samples, rate, channels = load(path)
    levels = analyse(samples, rate)
    report = QualityReport(
        file=str(path), seconds=round(len(samples) / rate, 2) if rate else 0.0,
        sample_rate=rate, channels=channels, **levels,
    )
    return judge(report)


def audio_files(target: str | Path) -> list[Path]:
    """One audio file, or every WAV/phone recording in a folder (not recursive), by name."""
    target = Path(target)
    if target.is_dir():
        return sorted(p for p in target.iterdir()
                      if p.is_file() and p.suffix.lower() in AUDIO_FORMATS)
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


def summarize(reports: list[QualityReport]) -> dict:
    """How many takes are good, usable or need a re-take, and the minutes worth keeping."""
    counts = {GOOD: 0, USABLE: 0, REDO: 0}
    for report in reports:
        counts[report.verdict] = counts.get(report.verdict, 0) + 1
    keep = sum(r.seconds for r in reports if r.verdict != REDO)
    return {**counts, "total": len(reports), "usable_minutes": round(keep / 60, 2)}
