from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_extract_endpoint_persists_text_and_provenance() -> None:
    response = client.post(
        "/documents/extract",
        files={"file": ("sample.txt", b"alpha\n\nbeta", "text/plain")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["persisted"] is True
    assert body["document_id"]
    assert body["complete"] is True
    assert body["coverage"] == {"section_count": 2}
    assert body["metadata"] == {}
    assert [item["locator"] for item in body["sections"]] == [
        "line-block:1",
        "line-block:2",
    ]

    retrieved = client.get(f"/documents/{body['document_id']}")
    assert retrieved.status_code == 200
    assert retrieved.json()["filename"] == "sample.txt"
    assert [item["text"] for item in retrieved.json()["sections"]] == ["alpha", "beta"]


def test_extract_endpoint_rejects_unsupported_type() -> None:
    response = client.post(
        "/documents/extract",
        files={"file": ("sound.mp3", b"nope", "audio/mpeg")},
    )
    assert response.status_code == 400


def test_document_endpoint_returns_404_for_unknown_id() -> None:
    response = client.get("/documents/not-a-real-document")
    assert response.status_code == 404
