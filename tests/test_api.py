import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from sesnot.api import create_app
from sesnot.config import Settings
from sesnot.rules import RuleSummarizer
from sesnot.transcribe import Segment

WAV = Path(__file__).parent / "data" / "tone.wav"


class FakeTranscriber:
    def __init__(self):
        self.calls = 0

    def transcribe(self, samples: np.ndarray) -> list[Segment]:
        self.calls += 1
        assert samples.dtype == np.float32 and len(samples) > 0
        return [
            Segment(0.0, 3.2, "Merhaba, yarın saat 10'da müşteriyle görüşmemiz var."),
            Segment(3.8, 7.5, "Ayşe teklifi cuma gününe kadar hazırlayacak."),
        ]


@pytest.fixture
def client(tmp_path):
    settings = Settings(tmp_path / "models", tmp_path / "data", "tiny", None, "none", 1)
    fake = FakeTranscriber()
    app = create_app(settings, transcriber_factory=lambda: fake, summarizer=RuleSummarizer())
    with TestClient(app) as c:
        c.fake = fake
        yield c


def wait_done(client, note_id, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        note = client.get(f"/api/notes/{note_id}").json()
        if note["status"] in {"done", "failed"}:
            return note
        time.sleep(0.05)
    raise AssertionError("note was not processed")


def upload(client, name="not.wav", data=None):
    return client.post(
        "/api/notes",
        files={"file": (name, data if data is not None else WAV.read_bytes(), "audio/wav")},
        data={"recorded_at": "2026-11-30T09:00"},
    )


def test_upload_is_transcribed_summarised_and_searchable(client):
    r = upload(client)
    assert r.status_code == 202 and r.json()["status"] in {"queued", "transcribing", "summarizing", "done"}
    note = wait_done(client, r.json()["id"])
    assert note["status"] == "done", note["error"]
    assert note["duration"] == pytest.approx(1.0, abs=0.05)
    tasks = {a["owner"]: a for a in note["summary"]["action_items"]}
    assert tasks["Ayşe"]["due"] == "2026-12-04"
    assert [n["id"] for n in client.get("/api/notes", params={"q": "ayse teklif"}).json()] == [note["id"]]
    assert client.get("/api/notes", params={"q": "TEKLİF"}).json()  # Turkish-aware, case-insensitive
    assert client.get("/api/notes", params={"q": "zzz"}).json() == []
    md = client.get(f"/api/notes/{note['id']}/markdown").text
    assert "- [ ] Ayşe teklifi" in md and "[00:03] Ayşe" in md


def test_resummarize_reuses_the_transcript(client):
    note = wait_done(client, upload(client).json()["id"])
    r = client.post(f"/api/notes/{note['id']}/resummarize")
    assert r.status_code == 200 and client.fake.calls == 1


def test_rejects_bad_uploads(client):
    assert upload(client, name="virus.exe").status_code == 415
    note = wait_done(client, upload(client, name="bozuk.mp3", data=b"not audio").json()["id"])
    assert note["status"] == "failed" and "could not decode" in note["error"]


def test_delete_removes_audio(client):
    note = wait_done(client, upload(client).json()["id"])
    assert client.get(f"/api/notes/{note['id']}/audio").status_code == 200
    assert client.delete(f"/api/notes/{note['id']}").status_code == 204
    assert client.get(f"/api/notes/{note['id']}").status_code == 404
    assert not list(client.app.state.store.db.execute("SELECT 1 FROM notes").fetchall())


def test_health_and_web(client):
    assert client.get("/api/health").json()["summarizer"] == "rules"
    assert "sesnot" in client.get("/").text
