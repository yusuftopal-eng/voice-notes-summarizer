.PHONY: install test lint serve models eval-audio eval

install:
	uv sync

test:
	uv run pytest -q

lint:
	uv run ruff check . && uv run ruff format --check .

serve:          ## http://127.0.0.1:8000 (models download on first upload)
	uv run sesnot serve

models:         ## download Whisper + VAD now (SESNOT_WHISPER=tiny|base|small)
	uv run sesnot download

eval-audio:     ## synthesise eval/audio with Piper (VOICE=path/to/tr_TR-fahrettin-medium.onnx)
	uv run --with piper-tts python scripts/make_eval_audio.py --voice $(VOICE)

eval:           ## WER and task recall for every Whisper size
	uv run python scripts/evaluate.py
