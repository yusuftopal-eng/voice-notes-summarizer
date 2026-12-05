"""Decode any audio/video file to 16 kHz mono float32 with ffmpeg."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000


class AudioError(RuntimeError):
    pass


def load(path: Path | str) -> np.ndarray:
    if shutil.which("ffmpeg") is None:
        raise AudioError("ffmpeg is not installed (https://ffmpeg.org/download.html)")
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(path),
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-f",
        "f32le",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        raise AudioError(f"could not decode {Path(path).name}: {proc.stderr.decode(errors='replace').strip()[:300]}")
    samples = np.frombuffer(proc.stdout, dtype=np.float32)
    if samples.size == 0:
        raise AudioError(f"{Path(path).name} contains no audio")
    return samples
