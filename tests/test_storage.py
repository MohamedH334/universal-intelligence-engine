from app.ingestion.extract import extract_document
from app.knowledge.store import SQLiteDocumentStore


def test_store_persists_document_and_sections(tmp_path) -> None:
    database = tmp_path / "library" / "documents.sqlite3"
    content = b"First paragraph.\n\nSecond paragraph."
    extraction = extract_document("book.txt", content)

    store = SQLiteDocumentStore(database)
    document_id = store.save(extraction, content)

    # Reopen the database to verify that data survives beyond one store instance.
    reopened_store = SQLiteDocumentStore(database)
    saved = reopened_store.get(document_id)

    assert saved is not None
    assert saved["filename"] == "book.txt"
    assert saved["media_type"] == "txt"
    assert saved["byte_size"] == len(content)
    assert saved["sha256"]
    assert saved["complete"] is True
    assert saved["coverage"] == {"section_count": 2}
    assert saved["metadata"] == {}
    assert [section["locator"] for section in saved["sections"]] == [
        "line-block:1",
        "line-block:2",
    ]
    assert [section["text"] for section in saved["sections"]] == [
        "First paragraph.",
        "Second paragraph.",
    ]


def test_store_returns_none_for_unknown_document(tmp_path) -> None:
    store = SQLiteDocumentStore(tmp_path / "documents.sqlite3")
    assert store.get("missing-id") is None
