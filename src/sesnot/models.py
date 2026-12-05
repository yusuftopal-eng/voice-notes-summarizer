"""
Downloads speech models on first use, from the official sherpa-onnx GitHub releases, with pinned SHA-256.

Whisper (OpenAI, MIT) exported to ONNX by the k2-fsa/sherpa-onnx project; Silero VAD (MIT).
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"

WHISPER = {
    # size: (sha256 of the .tar.bz2, download MB)
    "tiny": ("c46116994e539aa165266d96b325252728429c12535eb9d8b6a2b10f129e66b1", 116),
    "base": ("911b2083efd7c0dca2ac3b358b75222660dc09fb716d64fbfc417ba6c99ff3de", 208),
    "small": ("486a46afbb7ba798507190ffe02fea2dd726049af212e774537efac6afb210a6", 639),
}
VAD_SHA256 = "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, dest: Path, sha256: str) -> None:
    tmp = dest.with_name(dest.name + ".part")
    print(f"downloading {url}", file=sys.stderr)
    with urllib.request.urlopen(url, timeout=60) as resp, tmp.open("wb") as out:
        shutil.copyfileobj(resp, out, 1 << 20)
    if (got := _sha256(tmp)) != sha256:
        tmp.unlink()
        raise RuntimeError(f"checksum mismatch for {url}: {got}")
    tmp.replace(dest)


def whisper_files(models_dir: Path, size: str) -> dict[str, Path]:
    """Paths to the int8 encoder/decoder and tokens, downloading and extracting them if needed."""
    if size not in WHISPER:
        raise ValueError(f"unknown Whisper size {size!r}; choose one of {', '.join(WHISPER)}")
    folder = models_dir / f"sherpa-onnx-whisper-{size}"
    files = {
        "encoder": folder / f"{size}-encoder.int8.onnx",
        "decoder": folder / f"{size}-decoder.int8.onnx",
        "tokens": folder / f"{size}-tokens.txt",
    }
    if all(p.exists() for p in files.values()):
        return files
    models_dir.mkdir(parents=True, exist_ok=True)
    archive = models_dir / f"sherpa-onnx-whisper-{size}.tar.bz2"
    _download(f"{RELEASES}/{archive.name}", archive, WHISPER[size][0])
    with tarfile.open(archive) as tar:
        tar.extractall(models_dir, filter="data")  # "data" filter rejects absolute paths, links outside, devices
    archive.unlink()
    return files


def vad_file(models_dir: Path) -> Path:
    path = models_dir / "silero_vad.onnx"
    if not path.exists():
        models_dir.mkdir(parents=True, exist_ok=True)
        _download(f"{RELEASES}/silero_vad.onnx", path, VAD_SHA256)
    return path
