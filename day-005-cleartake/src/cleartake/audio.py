"""WAV I/O (16/24/32-bit PCM, float32) using only the stdlib + numpy."""
from __future__ import annotations
import struct, wave
from dataclasses import dataclass
from pathlib import Path
import numpy as np

@dataclass
class Audio:
    samples: np.ndarray  # float32, shape (frames, channels), range ~[-1, 1]
    sample_rate: int
    @property
    def channels(self): return self.samples.shape[1]
    @property
    def duration_s(self): return len(self.samples) / self.sample_rate
    def mono(self): return self.samples.mean(axis=1)

def read_wav(path: str | Path) -> Audio:
    with wave.open(str(path), "rb") as w:
        ch, width, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if width == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        # wave module does not distinguish int32 from float32; assume int32 PCM
        data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        data = v.astype(np.float32) / 8388608.0
    elif width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"unsupported sample width {width}")
    return Audio(data.reshape(-1, ch), sr)

def write_wav(path: str | Path, audio: Audio) -> None:
    clipped = np.clip(audio.samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(audio.channels); w.setsampwidth(2); w.setframerate(audio.sample_rate)
        w.writeframes(pcm.tobytes())
