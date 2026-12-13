import wave
from pathlib import Path

import numpy as np


def write_wav(path: Path, stereo: np.ndarray, sr: int) -> Path:
    """stereo: float array shape (n, 2) in [-1, 1]."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    return path
