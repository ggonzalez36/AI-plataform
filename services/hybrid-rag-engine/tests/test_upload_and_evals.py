from pathlib import Path

from fastapi.testclient import TestClient

from evals.run_evals import THRESHOLDS, run
from src.config import config
from src.core.qdrant_store import vector_store
from src.main import app

client = TestClient(app)
SAMPLE_PDF = Path(__file__).parents[1] / "samples" / "insurance" / "home_policy.pdf"


def upload(name, data, category="upload-test"):
    return client.post("/api/v1/documents/upload", files={"file": (name, data)}, data={"category": category})


def test_upload_pdf_then_ask_with_page_citation():
    response = upload("home_policy.pdf", SAMPLE_PDF.read_bytes())
    assert response.status_code == 201 and response.json()["pages"] == 2

    body = client.post("/api/v1/documents/query", json={
        "query": "Is flood damage covered?", "category_filter": "upload-test",
    }).json()
    assert body["answered"] is True and body["answer_mode"] == "extractive"
    assert (body["citations"][0]["title"], body["citations"][0]["page"]) == ("home_policy.pdf", 2)


def test_uploading_twice_does_not_duplicate():
    upload("same.txt", b"Glass repair has no deductible.")
    before = vector_store.count()
    upload("same.txt", b"Glass repair has no deductible.")
    assert vector_store.count() == before


def test_upload_redacts_pii():
    response = upload("contact.txt", b"Write to jane.doe@example.com about towing.", "pii-test")
    assert response.json()["redactions"] == {"emails": 1}
    body = client.post("/api/v1/documents/query", json={"query": "towing", "category_filter": "pii-test"})
    assert "jane.doe" not in body.text


def test_upload_rejections(monkeypatch):
    assert upload("photo.png", b"x").status_code == 415
    assert upload("broken.pdf", b"x").status_code == 422
    monkeypatch.setattr(config, "max_upload_bytes", 10)
    assert upload("big.txt", b"x" * 11).status_code == 413


def test_eval_scores_do_not_regress():
    scores = run()
    assert {k: v for k, v in scores.items() if v < THRESHOLDS[k]} == {}
