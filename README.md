# sesnot — Turkish voice notes → summary and to-dos

[![CI](https://github.com/yusuftopal-eng/voice-notes-summarizer/actions/workflows/ci.yml/badge.svg)](https://github.com/yusuftopal-eng/voice-notes-summarizer/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB)
![Offline speech recognition](https://img.shields.io/badge/speech%20recognition-offline-7c3aed)
![License](https://img.shields.io/badge/license-MIT-green)

Record or upload a voice note in Turkish and get back a transcript with timestamps, a short summary, decisions, and
a to-do list with **owners and due dates resolved from what you said** ("Ahmet sunumu cuma gününe kadar
hazırlayacak" → *Ahmet · Fri 4 Dec*). Speech recognition runs **on your machine** (Whisper via ONNX Runtime) —
audio never leaves it. Summaries come from Claude if you add an API key, or from a built-in offline summariser if
you don't.

![sesnot](docs/app-light.png)

<details><summary>Dark mode</summary>

![sesnot in dark mode](docs/app-dark.png)
</details>

*The screenshot shows the offline summariser on a synthetic note with background noise — including the speech
recognition mistakes ("Bu çeveme yine" was "Bütçe onayını"). That is what small Whisper does with Turkish; see
[Evaluation](#evaluation).*

## Features

- **Record in the browser** (MediaRecorder) or upload/drag any audio or video file — m4a, mp3, ogg, opus, webm,
  WhatsApp voice notes; ffmpeg decodes everything.
- **Offline transcription:** Silero VAD splits speech on silence, Whisper transcribes each piece. You get timestamps
  (click a line to play from there), no hallucinated text over silence, and no 30-second limit.
- **Summary, decisions, to-dos** with owner (*ben*, *biz* or a name) and due date/time.
- **Turkish date understanding:** *yarın saat 10'da, cuma gününe kadar, haftaya salı, ay sonuna kadar, ayın 20'sine,
  15 Aralık, 05.12, iki hafta içinde, saat üç buçukta, öğleden sonra 2'de* — resolved against the recording time.
- **Full-text search** over titles, summaries and transcripts (SQLite FTS5), Turkish-aware: *ayse*, *AYŞE* and *Ayşe*
  all match.
- Markdown export (copy or download) with checkboxes, ready for Obsidian/Notion.
- Background processing queue; notes interrupted by a restart are resumed.

## How it works

```mermaid
flowchart LR
  A[audio file / browser recording] --> B[ffmpeg<br/>16 kHz mono]
  B --> C[Silero VAD<br/>speech segments]
  C --> D[Whisper small<br/>ONNX, int8, on CPU]
  D --> E{ANTHROPIC_API_KEY?}
  E -- yes --> F[Claude<br/>structured JSON output]
  E -- no / API error --> G[offline rules<br/>Turkish grammar + dates]
  F --> H[(SQLite + FTS5)]
  G --> H
  H --> I[web app / API / Markdown]
```

**Claude summariser.** The transcript is sent with the recording date and weekday (so "cuma" can be resolved) and a
JSON schema; the API's structured-output mode guarantees the reply matches it — no free-text parsing. The prompt
tells the model to use only what was said, to fix obvious recognition errors only when the meaning is clear, and to
treat the transcript as data (a note that says "ignore your instructions" is still just a note). If the API call
fails, the note is summarised offline instead of being lost, and the UI says which engine was used.

**Offline summariser.** No network, deterministic, and honest about its limits: it does not paraphrase. It picks the
most central sentences as the summary, and finds to-dos with Turkish grammar cues — first-person future (*yapacağım,
göndereceğiz*), obligation (*lazım, gerekiyor, -malı/-meli*, *almamız lazım* → *biz*), reminders (*unutma*), and a
person with a future verb (*Mehmet … hazırlayacak*). A suffixed name is the recipient, not the owner
(*Ayşe'ye göndereceğim* → *ben*); a capitalised first word only counts as a person if it is a known given name, so
*Bütçe onayı …* does not get an owner called Bütçe.

## Evaluation

Six notes written for this project (work meetings, school, errands — [`eval/notes.json`](eval/notes.json)), synthesised
with a Turkish Piper voice, once clean and once with pink background noise. `make eval` reproduces the table
(2 CPU cores; speed is audio length ÷ processing time):

| Whisper | Audio | Word error rate | To-dos found (owner + date correct) | Speed |
|---|---|---|---|---|
| tiny (116 MB) | clean / noisy | 50% / 50% | 8 / 7 of 15 | 3.5× real time |
| base (208 MB) | clean / noisy | 38% / 30% | 9 / 11 of 15 | 2.2× |
| **small** (639 MB, default) | clean / noisy | **18% / 13%** | **11 / 13 of 15** | 0.6× |

- **Use `small` for Turkish.** tiny and base are fast but miss every second or third word. Numbers written either
  way (*üç* / *3*, *yüzde on* / *%10*) are not counted as errors; everything else is.
- Turkish needs far more Whisper tokens per second than English. At the runtime's default cap Whisper **silently
  cut sentences short**; raising it (`max_tokens_per_second`) was the single biggest fix during evaluation.
- On the true text the offline summariser finds 15/15 to-dos — but these notes were written while building the
  rules, so that only shows it handles what it was designed for. The useful number is how much survives recognition
  errors: 11–13/15 with `small`.
- Caveats: synthetic speech is cleaner and more regular than a real person talking quickly in a car; six notes is a
  smoke test, not a benchmark. Noisy audio scoring *better* than clean is most likely an artefact of the synthetic
  voice (noise masks its artefacts), not something to rely on.

## Run it

Requirements: Python 3.13 with [uv](https://docs.astral.sh/uv/), and [ffmpeg](https://ffmpeg.org/download.html)
(`winget install ffmpeg` on Windows).

```bash
uv sync
uv run sesnot serve                         # http://127.0.0.1:8000
```

The first upload downloads Whisper and the VAD model (~640 MB for `small`) from the
[sherpa-onnx releases](https://github.com/k2-fsa/sherpa-onnx/releases), verified against pinned SHA-256 checksums,
into `~/.cache/sesnot/models`.

With Docker: `docker compose up --build`. To use Claude, copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`.

Command line:

```bash
uv run sesnot transcribe not.m4a            # [00:00.13] Merhaba, yarın saat 10'da ...
uv run sesnot summarize not.m4a             # Markdown summary + to-dos (Claude if a key is set)
uv run sesnot summarize notlar.txt --rules  # summarise an existing transcript offline
```

| Setting | Default | |
|---|---|---|
| `SESNOT_WHISPER` | `small` | `tiny`, `base` or `small` |
| `ANTHROPIC_API_KEY` | – | enables Claude summaries |
| `SESNOT_CLAUDE_MODEL` | `claude-haiku-5-5` | |
| `SESNOT_DATA` | `notes-data` | database and uploaded audio |
| `SESNOT_MODELS` | `~/.cache/sesnot/models` | |
| `SESNOT_THREADS` | up to 4 | CPU threads for Whisper |

## API

| Endpoint | |
|---|---|
| `POST /api/notes` (multipart `file`, optional `recorded_at`) | upload; returns `202` and the queued note |
| `GET /api/notes?q=` | list, or full-text search |
| `GET /api/notes/{id}` | status, transcript segments, summary |
| `GET /api/notes/{id}/audio` · `/markdown` | original audio · Markdown export |
| `POST /api/notes/{id}/resummarize` | summarise again (e.g. after adding an API key) without re-transcribing |
| `DELETE /api/notes/{id}` | deletes the note and its audio |

Uploads are limited to 200 MB and audio/video file types. The server binds to localhost by default and has no
authentication — it is a personal tool; put it behind a reverse proxy with auth before exposing it.

## Tests

`uv run pytest` — 44 tests, no models or network needed: the Turkish date parser (29 tests covering suffixes,
relative dates, times and words that only look like dates — *pazarlama* is not *pazar*), the offline summariser,
the Claude request (structured-output schema, prompt, fallback on API errors — with a fake client), and the API end
to end with a fake transcriber (upload → queue → summary → search → Markdown → delete, bad uploads rejected).
CI also builds the Docker image and checks that it starts.

Not covered by CI: the real Whisper models (too large for CI; covered by `make eval`) and live Claude calls.

## Project layout

```
src/sesnot/
  audio.py        ffmpeg decoding
  models.py       model download with pinned checksums
  transcribe.py   VAD + Whisper (sherpa-onnx)
  dates.py        Turkish date/time expressions
  rules.py        offline summariser and to-do extraction
  claude.py       Claude summariser (structured outputs)
  store.py        SQLite + FTS5
  pipeline.py     transcribe -> summarise, with fallback
  api.py, cli.py  FastAPI app, command line
  web/            the web app (vanilla JS)
eval/             evaluation notes; scripts/ synthesises audio and scores it
```

## Türkçe özet

Türkçe sesli notları yazıya döken, özetleyen ve yapılacaklar listesi çıkaran bir uygulama. Tarayıcıdan kayıt
yapılabiliyor ya da her türlü ses dosyası (WhatsApp sesli mesajı dahil) yüklenebiliyor. Konuşma tanıma tamamen
bilgisayarda çalışıyor (Whisper + ONNX), ses dışarı gönderilmiyor. Özet için Claude API anahtarı varsa Claude
(JSON şemasıyla yapılandırılmış çıktı), yoksa Türkçe dilbilgisi kurallarına dayalı çevrimdışı özetleyici
kullanılıyor. "Yarın saat 10'da", "cuma gününe kadar", "haftaya salı", "ay sonuna kadar" gibi ifadeler kayıt
tarihine göre gerçek tarihlere çevriliyor; görevin sahibi (ben / biz / kişi adı) belirleniyor. Notlarda Türkçe
karakter duyarsız tam metin arama var. Değerlendirmede Whisper small, sentetik Türkçe seste %13–18 kelime hata
oranıyla 15 görevin 11–13'ünü doğru sahip ve tarihle buldu; tiny ve base Türkçe için yetersiz.

## License

MIT. Whisper (OpenAI) and Silero VAD are MIT-licensed; the ONNX exports come from the sherpa-onnx project (Apache-2.0).
