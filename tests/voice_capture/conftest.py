import math
import random
import struct
import wave

import pytest


def write_wav(path, seconds=4.0, rate=48000, amp=0.3, noise=0.0005, width=2, channels=1,
              speech_share=0.7, seed=1, hum_hz=0, hum=0.0, dc=0.0):
    """A 'voice' (220 Hz tone in bursts) over a constant noise floor."""
    rng = random.Random(seed)
    full = 2 ** (8 * width - 1) - 1
    frames = bytearray()
    for i in range(int(seconds * rate)):
        t = i / rate
        on = (t % 1.0) < speech_share
        x = (amp * math.sin(2 * math.pi * 220 * t) if on else 0.0) + rng.gauss(0, noise)
        x += (hum * math.sin(2 * math.pi * hum_hz * t) if hum_hz else 0.0) + dc
        v = int(max(-1.0, min(1.0, x)) * full)
        sample = v.to_bytes(width, "little", signed=True) if width != 2 else struct.pack("<h", v)
        frames += sample * channels
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return path


@pytest.fixture
def make_wav(tmp_path):
    def _make(name="take.wav", **kw):
        return write_wav(tmp_path / name, **kw)
    return _make
