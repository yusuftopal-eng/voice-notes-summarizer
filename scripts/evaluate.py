"""
Word error rate of each Whisper size on the synthetic notes, speed, and how many expected tasks the offline
summariser still finds (same owner and due date) when it reads the ASR output instead of the true text.

    uv run python scripts/evaluate.py --sizes tiny base small
"""

import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path

from sesnot.audio import SAMPLE_RATE, load
from sesnot.config import Settings
from sesnot.dates import tr_lower
from sesnot.rules import action_items
from sesnot.transcribe import WhisperTranscriber, transcript_text

ROOT = Path(__file__).resolve().parents[1]


NUMBER_WORDS = {"bir": "1", "iki": "2", "üç": "3", "dört": "4", "beş": "5", "altı": "6", "yedi": "7", "sekiz": "8",
                "dokuz": "9", "on": "10", "on beş": "15", "yirmi": "20"}  # fmt: skip


def words(text: str) -> list[str]:
    """Light normalisation so spelling choices are not counted as errors: "üç" = "3", "%10" = "yüzde on",
    "10'da" = "10 da" = "10da". Everything else (wrong words, wrong suffixes) still counts."""
    t = tr_lower(text).replace("'", "").replace("’", "")
    t = re.sub(r"%\s*(\d+)", r"yüzde \1", t)
    for word, digit in sorted(NUMBER_WORDS.items(), key=lambda kv: -len(kv[0])):
        t = re.sub(rf"\b{word}\b", digit, t)
    t = re.sub(r"\b(\d+)\s+(d[ae]n?|t[ae]n?)\b", r"\1\2", t)
    return re.findall(r"\w+", t)


def wer(ref: str, hyp: str) -> tuple[int, int]:
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
    return d[len(h)], len(r)


def task_hits(text: str, expected: list[dict], now: datetime) -> int:
    found = [(a.owner, a.due) for a in action_items(text, now)]
    hits = 0
    for e in expected:
        if (e["owner"], e["due"]) in found:
            found.remove((e["owner"], e["due"]))
            hits += 1
    return hits


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", nargs="+", default=["tiny", "base", "small"])
    args = ap.parse_args()
    spec = json.loads((ROOT / "eval" / "notes.json").read_text(encoding="utf-8"))
    now = datetime.fromisoformat(spec["recorded_at"])
    notes = spec["notes"]
    total_tasks = sum(len(n["tasks"]) for n in notes)
    on_truth = sum(task_hits(n["text"], n["tasks"], now) for n in notes)
    print(f"tasks found on the true text: {on_truth}/{total_tasks}\n")
    print("| Whisper | Audio | WER | Tasks found | Speed (× real time) |")
    print("|---|---|---|---|---|")
    settings = Settings.from_env()
    for size in args.sizes:
        tr = WhisperTranscriber(settings.models_dir, size, threads=settings.threads)
        for variant in ("", "-noisy"):
            errors = n_words = hits = 0
            audio_s = compute_s = 0.0
            for n in notes:
                samples = load(ROOT / "eval" / "audio" / f"{n['id']}{variant}.wav")
                t0 = time.perf_counter()
                text = transcript_text(tr.transcribe(samples))
                compute_s += time.perf_counter() - t0
                audio_s += len(samples) / SAMPLE_RATE
                e, w = wer(n["text"], text)
                errors, n_words = errors + e, n_words + w
                hits += task_hits(text, n["tasks"], now)
            label = "noisy" if variant else "clean"
            print(f"| {size} | {label} | {errors / n_words:.1%} | {hits}/{total_tasks} | {audio_s / compute_s:.1f} |")


if __name__ == "__main__":
    main()
