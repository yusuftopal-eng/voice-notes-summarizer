"""
Synthesise the evaluation notes with a Turkish Piper voice, clean and with background noise.

Dev-only tool, run in its own environment (Piper is GPL and not a dependency of sesnot):
    uv run --with piper-tts python scripts/make_eval_audio.py --voice path/to/tr_TR-fahrettin-medium.onnx
Voice: https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-tr_TR-fahrettin-medium.tar.bz2
"""

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "audio")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    notes = json.loads((ROOT / "eval" / "notes.json").read_text(encoding="utf-8"))["notes"]
    for note in notes:
        clean = args.out / f"{note['id']}.wav"
        subprocess.run(
            ["piper", "-m", str(args.voice), "-f", str(clean), "--sentence-silence", "0.4"],
            input=note["text"].encode(), check=True, capture_output=True,
        )  # fmt: skip
        # Same note with pink noise ~15 dB below the speech (a café / open office).
        noise = "anoisesrc=color=pink:amplitude=0.05"
        mix = "[0:a][1:a]amix=inputs=2:duration=first:weights=1 1"
        noisy = args.out / f"{note['id']}-noisy.wav"
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(clean),
            "-f",
            "lavfi",
            "-i",
            noise,
            "-filter_complex",
            mix,
            str(noisy),
        ]
        subprocess.run(cmd, check=True)
        print("wrote", clean.name)


if __name__ == "__main__":
    main()
