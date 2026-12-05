"""
Speech to text, fully offline: Silero VAD finds speech, Whisper transcribes each piece.

Splitting on silence first gives timestamps for every segment (the UI jumps to them), keeps each piece within
Whisper's 30-second window, and skips silence instead of letting Whisper invent text for it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .audio import SAMPLE_RATE
from .models import vad_file, whisper_files


@dataclass(frozen=True)
class Segment:
    start: float  # seconds
    end: float
    text: str


class Transcriber(Protocol):
    def transcribe(self, samples: np.ndarray) -> list[Segment]: ...


def transcript_text(segments: list[Segment]) -> str:
    return " ".join(s.text for s in segments if s.text).strip()


class WhisperTranscriber:
    def __init__(self, models_dir: Path, size: str = "small", language: str = "tr", threads: int = 4) -> None:
        import sherpa_onnx

        files = whisper_files(models_dir, size)
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(files["encoder"]),
            decoder=str(files["decoder"]),
            tokens=str(files["tokens"]),
            language=language,
            task="transcribe",
            num_threads=threads,
        )
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = str(vad_file(models_dir))
        config.silero_vad.min_silence_duration = 0.5
        config.silero_vad.min_speech_duration = 0.25
        config.silero_vad.max_speech_duration = 25  # stay inside Whisper's 30 s window
        config.sample_rate = SAMPLE_RATE
        config.num_threads = 1
        self._vad_config = config
        self._sherpa = sherpa_onnx

    def _speech(self, samples: np.ndarray) -> list[tuple[int, np.ndarray]]:
        vad = self._sherpa.VoiceActivityDetector(self._vad_config, buffer_size_in_seconds=60)
        window = self._vad_config.silero_vad.window_size
        pieces: list[tuple[int, np.ndarray]] = []

        def drain() -> None:
            while not vad.empty():
                pieces.append((vad.front.start, np.array(vad.front.samples, dtype=np.float32)))
                vad.pop()

        for i in range(0, len(samples), window):
            vad.accept_waveform(samples[i : i + window])
            drain()
        vad.flush()
        drain()
        return pieces

    def transcribe(self, samples: np.ndarray) -> list[Segment]:
        segments = []
        for start, chunk in self._speech(samples):
            stream = self.recognizer.create_stream()
            # The default cap (6 tokens/s) is tuned for English; agglutinative Turkish needs far more tokens per
            # second of speech, and at the default Whisper silently cuts sentences short.
            stream.set_option("max_tokens_per_second", "30")
            # Whisper drops the last words of a piece that ends exactly at speech offset; pad with silence.
            stream.accept_waveform(SAMPLE_RATE, np.concatenate([chunk, np.zeros(SAMPLE_RATE // 2, np.float32)]))
            self.recognizer.decode_stream(stream)
            text = stream.result.text.strip()
            if text:
                segments.append(
                    Segment(round(start / SAMPLE_RATE, 2), round((start + len(chunk)) / SAMPLE_RATE, 2), text)
                )
        return segments
