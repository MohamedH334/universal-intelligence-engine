import io

from pypdf import PdfWriter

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



def test_store_persists_pdf_coverage_and_metadata(tmp_path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_metadata({"/Title": "Stored PDF"})
    buffer = io.BytesIO()
    writer.write(buffer)
    content = buffer.getvalue()

    store = SQLiteDocumentStore(tmp_path / "pdf.sqlite3")
    document_id = store.save(extract_document("book.pdf", content), content)
    saved = store.get(document_id)

    assert saved is not None
    assert saved["coverage"]["page_count"] == 1
    assert saved["coverage"]["pages_without_text"] == 1
    assert saved["metadata"]["title"] == "Stored PDF"
