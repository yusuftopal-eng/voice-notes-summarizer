"""Settings from environment variables (all optional)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    models_dir: Path
    data_dir: Path
    whisper: str  # tiny | base | small
    anthropic_api_key: str | None
    claude_model: str
    threads: int

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            models_dir=Path(os.environ.get("SESNOT_MODELS", Path.home() / ".cache" / "sesnot" / "models")),
            data_dir=Path(os.environ.get("SESNOT_DATA", "notes-data")),
            whisper=os.environ.get("SESNOT_WHISPER", "small"),
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
            claude_model=os.environ.get("SESNOT_CLAUDE_MODEL", "claude-haiku-5-5"),
            threads=int(os.environ.get("SESNOT_THREADS", min(4, os.cpu_count() or 1))),
        )
