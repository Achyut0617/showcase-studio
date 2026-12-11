"""Cut long takes into short clips at natural pauses, the size cloning tools train on.

Most voice-cloning tools want clips of a few seconds to about 15 seconds. Cuts land in
the middle of pauses between phrases, never inside a word; a stretch with no pause
longer than the maximum is cut at the maximum.
"""

from __future__ import annotations

import array
import sys
import wave
from pathlib import Path

from showcase.voice_capture.quality import FRAME_SECONDS, _frame_levels, _numpy, _percentile, load


def write_wav(path: Path, samples, rate: int) -> Path:
    """Write mono 16-bit PCM."""
    np = _numpy()
    if np is not None:
        data = (np.clip(np.asarray(samples, dtype=np.float64), -1, 1) * 32767).astype("<i2")
        raw = data.tobytes()
    else:
        ints = array.array("h", (int(max(-1.0, min(1.0, x)) * 32767) for x in samples))
        if sys.byteorder == "big":
            ints.byteswap()
        raw = ints.tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(raw)
    return path


def cut_points(levels: list[float], min_s: float, max_s: float, min_pause: float) -> list[tuple]:
    """(start_frame, end_frame) pairs for the clips, from per-frame levels in time order."""
    if not levels:
        return []
    ordered = sorted(levels)
    noise, speech = _percentile(ordered, 0.10), _percentile(ordered, 0.90)
    if speech < -60:  # nothing but silence
        return []
    # between room and voice; never above the voice itself (speech with no pauses at all)
    threshold = min(noise + max(6.0, 0.3 * (speech - noise)), speech - 6.0)
    loud = [i for i, level in enumerate(levels) if level >= threshold]
    if not loud:
        return []
    keep = int(0.2 / FRAME_SECONDS)  # a little silence around each clip
    first, last = max(0, loud[0] - keep), min(len(levels), loud[-1] + 1 + keep)

    pauses, run = [], None
    for i in range(first, last + 1):
        quiet = i < last and levels[i] < threshold
        if quiet and run is None:
            run = i
        elif not quiet and run is not None:
            if (i - run) * FRAME_SECONDS >= min_pause:
                pauses.append((run + i) // 2)
            run = None
    bounds = [*pauses, last]

    min_f, max_f = int(min_s / FRAME_SECONDS), int(max_s / FRAME_SECONDS)
    clips, start = [], first
    for b in bounds:
        while b - start > max_f:  # no pause long enough: cut at the maximum
            clips.append((start, start + max_f))
            start += max_f
        if b - start >= min_f or b == last:
            clips.append((start, b))
            start = b
    if len(clips) > 1 and (clips[-1][1] - clips[-1][0]) < min_f:  # short tail joins the last
        tail = clips.pop()
        if tail[1] - clips[-1][0] <= max_f:
            clips[-1] = (clips[-1][0], tail[1])
        else:
            clips.append(tail)
    return [c for c in clips if c[1] - c[0] >= int(1 / FRAME_SECONDS)]


def split_take(path: Path, out_dir: Path, min_s: float = 3.0, max_s: float = 15.0,
               min_pause: float = 0.25) -> list[Path]:
    if not 0 < min_s < max_s:
        raise ValueError("need 0 < --min < --max")
    if not 0 < min_pause < min_s:
        raise ValueError("the pause to cut at must be longer than 0 s and shorter than --min")
    samples, rate, _ = load(path)
    n = max(1, int(rate * FRAME_SECONDS))
    written = []
    for i, (a, b) in enumerate(cut_points(_frame_levels(samples, rate), min_s, max_s,
                                          min_pause), start=1):
        target = Path(out_dir) / f"{Path(path).stem}-{i:03d}.wav"
        written.append(write_wav(target, samples[a * n : b * n], rate))
    return written


def clip_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


__all__ = ["clip_seconds", "cut_points", "split_take", "write_wav"]
