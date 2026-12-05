"""sesnot transcribe | summarize | serve | download"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from .config import Settings


def _recorded_at(path: Path, value: str | None) -> datetime:
    return datetime.fromisoformat(value) if value else datetime.fromtimestamp(path.stat().st_mtime)


def main(argv: list[str] | None = None) -> int:
    from .audio import AudioError

    try:
        return _main(argv)
    except (FileNotFoundError, AudioError, ValueError, RuntimeError) as e:  # missing file, bad audio, download error
        print(f"sesnot: error: {e}", file=sys.stderr)
        return 2


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sesnot", description="Turkish voice notes -> transcript, summary, tasks")
    parser.add_argument("--whisper", choices=["tiny", "base", "small"], help="model size (default: small)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("transcribe", help="print the transcript with timestamps")
    p.add_argument("file", type=Path)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("summarize", help="transcribe and summarise to Markdown")
    p.add_argument("file", type=Path, help="audio file, or a .txt transcript")
    p.add_argument("--rules", action="store_true", help="offline summariser even if ANTHROPIC_API_KEY is set")
    p.add_argument("--recorded-at", help="ISO date-time the note was recorded (default: file modification time)")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("serve", help="web app and API on http://127.0.0.1:8000")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)

    sub.add_parser("download", help="download the speech models now instead of on first use")

    args = parser.parse_args(argv)
    if args.whisper:
        os.environ["SESNOT_WHISPER"] = args.whisper
    settings = Settings.from_env()

    if args.command == "serve":
        import uvicorn

        uvicorn.run("sesnot.api:main", factory=True, host=args.host, port=args.port)
        return 0

    from .models import vad_file, whisper_files

    if args.command == "download":
        whisper_files(settings.models_dir, settings.whisper)
        vad_file(settings.models_dir)
        print(f"models ready in {settings.models_dir}")
        return 0

    from .pipeline import make_summarizer, make_transcriber, summarize_safely
    from .transcribe import transcript_text

    if args.command == "summarize" and args.file.suffix == ".txt":
        segments, transcript = [], args.file.read_text(encoding="utf-8")
    else:
        from .audio import load

        samples = load(args.file)  # fail on a bad file before loading (or downloading) Whisper
        segments = make_transcriber(settings).transcribe(samples)
        transcript = transcript_text(segments)

    if args.command == "transcribe":
        if args.json:
            print(json.dumps([s.__dict__ for s in segments], ensure_ascii=False, indent=2))
        else:
            for s in segments:
                print(f"[{int(s.start // 60):02d}:{s.start % 60:05.2f}] {s.text}")
        return 0

    summary = summarize_safely(
        make_summarizer(settings, args.rules), transcript, _recorded_at(args.file, args.recorded_at)
    )
    if args.json:
        print(json.dumps({"transcript": transcript, **summary.to_dict()}, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(summary.markdown())
        print(f"\n---\n{transcript}\n\n_({summary.engine})_")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
