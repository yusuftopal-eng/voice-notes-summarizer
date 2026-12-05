"""Audio file -> transcript -> summary, for the CLI and the API worker."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Protocol

from .audio import SAMPLE_RATE, load
from .config import Settings
from .rules import RuleSummarizer
from .store import Store
from .summary import Summary
from .transcribe import Transcriber, WhisperTranscriber, transcript_text

log = logging.getLogger("sesnot")


class Summarizer(Protocol):
    engine: str

    def summarize(self, transcript: str, recorded_at: datetime) -> Summary: ...


def make_summarizer(settings: Settings, force_rules: bool = False) -> Summarizer:
    if settings.anthropic_api_key and not force_rules:
        from .claude import ClaudeSummarizer

        return ClaudeSummarizer(settings.anthropic_api_key, settings.claude_model)
    return RuleSummarizer()


def make_transcriber(settings: Settings) -> Transcriber:
    return WhisperTranscriber(settings.models_dir, settings.whisper, threads=settings.threads)


def summarize_safely(summarizer: Summarizer, transcript: str, recorded_at: datetime) -> Summary:
    """A failed API call should not lose the note: fall back to the offline summariser and say so."""
    try:
        return summarizer.summarize(transcript, recorded_at)
    except Exception as exc:
        if isinstance(summarizer, RuleSummarizer):
            raise
        log.warning("summariser %s failed, using rules: %s", summarizer.engine, exc)
        summary = RuleSummarizer().summarize(transcript, recorded_at)
        summary.engine = f"rules (fallback: {type(exc).__name__})"
        return summary


class Processor:
    def __init__(self, store: Store, transcriber_factory, summarizer: Summarizer) -> None:
        self.store = store
        self._transcriber_factory = transcriber_factory
        self._transcriber: Transcriber | None = None
        self.summarizer = summarizer

    @property
    def transcriber(self) -> Transcriber:
        if self._transcriber is None:  # loading Whisper takes seconds; do it on first use, once
            self._transcriber = self._transcriber_factory()
        return self._transcriber

    def process(self, note_id: int) -> None:
        note = self.store.get(note_id)
        if note is None:
            return
        try:
            if not note.segments:
                self.store.set_status(note_id, "transcribing")
                samples = load(note.audio_path)
                segments = self.transcriber.transcribe(samples)
                self.store.save_transcript(note_id, segments, round(len(samples) / SAMPLE_RATE, 2))
                note = self.store.get(note_id)
                assert note is not None
            self.store.set_status(note_id, "summarizing")
            summary = summarize_safely(self.summarizer, transcript_text(note.segments), note.recorded_at)
            self.store.save_summary(note_id, summary)
        except Exception as exc:
            log.exception("note %s failed", note_id)
            self.store.set_status(note_id, "failed", f"{type(exc).__name__}: {exc}"[:500])
