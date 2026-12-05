"""HTTP API and web app. Uploads are processed one at a time by a background worker."""

from __future__ import annotations

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import Settings
from .pipeline import Processor, Summarizer, make_summarizer, make_transcriber, summarize_safely
from .store import Store
from .transcribe import transcript_text

ALLOWED = {".m4a", ".mp3", ".wav", ".ogg", ".oga", ".opus", ".webm", ".mp4", ".aac", ".flac", ".amr", ".3gp"}
MAX_BYTES = 200 * 1024 * 1024
WEB = Path(__file__).parent / "web"


def create_app(
    settings: Settings | None = None, transcriber_factory=None, summarizer: Summarizer | None = None
) -> FastAPI:
    settings = settings or Settings.from_env()
    audio_dir = settings.data_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    store = Store(settings.data_dir / "notes.db")
    summarizer = summarizer or make_summarizer(settings)
    processor = Processor(store, transcriber_factory or (lambda: make_transcriber(settings)), summarizer)
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sesnot")  # Whisper uses every core already

    # Notes interrupted by a restart are picked up again.
    for note in store.list(limit=10_000):
        if note.status in {"queued", "transcribing", "summarizing"}:
            worker.submit(processor.process, note.id)

    app = FastAPI(title="sesnot", version=__version__, description="Turkish voice notes -> transcript, summary, tasks.")
    app.state.store, app.state.worker, app.state.processor = store, worker, processor

    def get_note(note_id: int):
        note = store.get(note_id)
        if note is None:
            raise HTTPException(404, "note not found")
        return note

    @app.post("/api/notes", status_code=202)
    async def upload(file: UploadFile = File(...), recorded_at: datetime | None = Form(default=None)) -> dict:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in ALLOWED:
            raise HTTPException(
                415, f"unsupported file type {ext or '(none)'}; use one of {', '.join(sorted(ALLOWED))}"
            )
        dest = audio_dir / f"{uuid.uuid4().hex}{ext}"
        size = 0
        with dest.open("wb") as out:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > MAX_BYTES:
                    out.close()
                    dest.unlink()
                    raise HTTPException(413, "file is larger than 200 MB")
                out.write(chunk)
        when = (recorded_at or datetime.now()).replace(tzinfo=None)
        note_id = store.add(Path(file.filename or dest.name).name, str(dest), when)
        worker.submit(processor.process, note_id)
        return store.get(note_id).to_dict()  # type: ignore[union-attr]

    @app.get("/api/notes")
    def list_notes(q: str | None = None) -> list[dict]:
        return [n.to_dict() for n in store.list(q.strip() if q else None)]

    @app.get("/api/notes/{note_id}")
    def note(note_id: int) -> dict:
        return get_note(note_id).to_dict()

    @app.get("/api/notes/{note_id}/audio")
    def audio(note_id: int) -> FileResponse:
        n = get_note(note_id)
        return FileResponse(n.audio_path, filename=n.filename)

    @app.get("/api/notes/{note_id}/markdown", response_class=PlainTextResponse)
    def markdown(note_id: int) -> str:
        n = get_note(note_id)
        if n.summary is None:
            raise HTTPException(409, "note is not processed yet")
        transcript = "\n".join(f"[{int(s.start // 60):02d}:{int(s.start % 60):02d}] {s.text}" for s in n.segments)
        return n.summary.markdown() + f"\n---\n\n_{n.recorded_at:%d.%m.%Y %H:%M} · {n.filename}_\n\n{transcript}\n"

    @app.post("/api/notes/{note_id}/resummarize")
    def resummarize(note_id: int) -> dict:
        n = get_note(note_id)
        if not n.segments:
            raise HTTPException(409, "note has no transcript yet")
        store.save_summary(note_id, summarize_safely(summarizer, transcript_text(n.segments), n.recorded_at))
        return get_note(note_id).to_dict()

    @app.delete("/api/notes/{note_id}", status_code=204)
    def delete(note_id: int) -> None:
        n = store.delete(note_id)
        if n is None:
            raise HTTPException(404, "note not found")
        Path(n.audio_path).unlink(missing_ok=True)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "whisper": settings.whisper, "summarizer": summarizer.engine}

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app


def main() -> FastAPI:  # uvicorn --factory sesnot.api:main
    logging.basicConfig(level=logging.INFO)
    return create_app()
