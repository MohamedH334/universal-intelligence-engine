import io

import pytest
from docx import Document

from app.ingestion.extract import ExtractionError, extract_document


def test_extracts_utf8_text_with_locators() -> None:
    result = extract_document("sample.txt", b"First paragraph.\\n\\nSecond paragraph.")
    assert len(result.sections) == 2
    assert result.sections[0].locator == "line-block:1"
    assert result.complete


def test_rejects_unsupported_file() -> None:
    with pytest.raises(ExtractionError):
        extract_document("audio.mp3", b"not supported")


def test_rejects_empty_file() -> None:
    with pytest.raises(ExtractionError):
        extract_document("empty.txt", b"")


def test_rejects_oversized_file() -> None:
    with pytest.raises(ExtractionError):
        extract_document("large.txt", b"x" * (25 * 1024 * 1024 + 1))


def test_extracts_docx_paragraphs_and_table_rows_in_order() -> None:
    document = Document()
    document.add_paragraph("Introduction")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Term"
    table.cell(0, 1).text = "Meaning"
    table.cell(1, 0).text = "OCR"
    table.cell(1, 1).text = "Text recognition"
    document.add_paragraph("Conclusion")
    buffer = io.BytesIO()
    document.save(buffer)

    result = extract_document("sample.docx", buffer.getvalue())

    assert [section.locator for section in result.sections] == [
        "paragraph:1",
        "table:1:row:1",
        "table:1:row:2",
        "paragraph:2",
    ]
    assert result.sections[1].text == "Term | Meaning"
    assert result.sections[2].text == "OCR | Text recognition"
    assert not result.complete
    assert any("headers, footers, images" in warning for warning in result.warnings)
