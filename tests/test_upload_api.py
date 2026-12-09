from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_extract_endpoint_returns_text_and_provenance() -> None:
    response = client.post(
        "/documents/extract",
        files={"file": ("sample.txt", b"alpha\n\nbeta", "text/plain")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["persisted"] is False
    assert body["complete"] is True
    assert [item["locator"] for item in body["sections"]] == [
        "line-block:1",
        "line-block:2",
    ]


def test_extract_endpoint_rejects_unsupported_type() -> None:
    response = client.post(
        "/documents/extract",
        files={"file": ("sound.mp3", b"nope", "audio/mpeg")},
    )
    assert response.status_code == 400
