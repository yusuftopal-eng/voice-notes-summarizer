"""Notes in SQLite with FTS5 full-text search over title, summary and transcript."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .dates import tr_lower
from .summary import Summary
from .transcribe import Segment

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY,
    filename TEXT NOT NULL,
    audio_path TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',   -- queued | transcribing | summarizing | done | failed
    error TEXT,
    duration REAL,
    segments TEXT,                           -- JSON [{start, end, text}]
    summary TEXT,                            -- JSON Summary
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
    title, body, transcript, tokenize = 'unicode61 remove_diacritics 2'
);
"""


FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def fold(text: str) -> str:
    """Index and query the same folded form, so "Ayse", "ayşe" and "AYŞE" all find "Ayşe" (FTS5 knows no Turkish)."""
    return tr_lower(text).translate(FOLD)


@dataclass
class Note:
    id: int
    filename: str
    audio_path: str
    recorded_at: datetime
    status: str
    error: str | None
    duration: float | None
    segments: list[Segment]
    summary: Summary | None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "filename": self.filename,
            "recorded_at": self.recorded_at.isoformat(timespec="minutes"),
            "status": self.status,
            "error": self.error,
            "duration": self.duration,
            "segments": [s.__dict__ for s in self.segments],
            "summary": self.summary.to_dict() if self.summary else None,
        }


class Store:
    def __init__(self, path: Path | str) -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript(SCHEMA)

    def add(self, filename: str, audio_path: str, recorded_at: datetime) -> int:
        with self.lock, self.db:
            cur = self.db.execute(
                "INSERT INTO notes (filename, audio_path, recorded_at) VALUES (?, ?, ?)",
                (filename, audio_path, recorded_at.isoformat()),
            )
            return int(cur.lastrowid)

    def set_status(self, note_id: int, status: str, error: str | None = None) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE notes SET status = ?, error = ? WHERE id = ?", (status, error, note_id))

    def save_transcript(self, note_id: int, segments: list[Segment], duration: float) -> None:
        with self.lock, self.db:
            self.db.execute(
                "UPDATE notes SET segments = ?, duration = ? WHERE id = ?",
                (json.dumps([s.__dict__ for s in segments], ensure_ascii=False), duration, note_id),
            )

    def save_summary(self, note_id: int, summary: Summary) -> None:
        note = self.get(note_id)
        assert note is not None
        body = "\n".join([*summary.bullets, *(a.task for a in summary.action_items), *summary.decisions])
        transcript = " ".join(s.text for s in note.segments)
        with self.lock, self.db:
            self.db.execute(
                "UPDATE notes SET summary = ?, status = 'done', error = NULL WHERE id = ?",
                (json.dumps(summary.to_dict(), ensure_ascii=False), note_id),
            )
            self.db.execute("DELETE FROM notes_fts WHERE rowid = ?", (note_id,))
            self.db.execute(
                "INSERT INTO notes_fts (rowid, title, body, transcript) VALUES (?, ?, ?, ?)",
                (note_id, fold(summary.title), fold(body), fold(transcript)),
            )

    def _row(self, row: sqlite3.Row) -> Note:
        return Note(
            id=row["id"],
            filename=row["filename"],
            audio_path=row["audio_path"],
            recorded_at=datetime.fromisoformat(row["recorded_at"]),
            status=row["status"],
            error=row["error"],
            duration=row["duration"],
            segments=[Segment(**s) for s in json.loads(row["segments"] or "[]")],
            summary=Summary.from_dict(json.loads(row["summary"])) if row["summary"] else None,
        )

    def get(self, note_id: int) -> Note | None:
        with self.lock:
            row = self.db.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        return self._row(row) if row else None

    def list(self, query: str | None = None, limit: int = 100) -> list[Note]:
        with self.lock:
            if query:
                terms = " ".join(f'"{t}"*' for t in fold(query).replace('"', " ").split())  # prefix match per word
                rows = self.db.execute(
                    "SELECT notes.* FROM notes_fts JOIN notes ON notes.id = notes_fts.rowid "
                    "WHERE notes_fts MATCH ? ORDER BY bm25(notes_fts, 5.0, 2.0, 1.0) LIMIT ?",
                    (terms, limit),
                ).fetchall()
            else:
                rows = self.db.execute(
                    "SELECT * FROM notes ORDER BY recorded_at DESC, id DESC LIMIT ?", (limit,)
                ).fetchall()
        return [self._row(r) for r in rows]

    def delete(self, note_id: int) -> Note | None:
        note = self.get(note_id)
        if note:
            with self.lock, self.db:
                self.db.execute("DELETE FROM notes WHERE id = ?", (note_id,))
                self.db.execute("DELETE FROM notes_fts WHERE rowid = ?", (note_id,))
        return note
