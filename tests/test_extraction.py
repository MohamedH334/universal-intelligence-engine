import io

import pytest
from docx import Document
from pypdf import PdfWriter

from app.ingestion.extract import ExtractionError, extract_document


def test_extracts_utf8_text_with_locators() -> None:
    result = extract_document("sample.txt", b"First paragraph.\n\nSecond paragraph.")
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



def test_pdf_reports_page_coverage_and_metadata() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)
    writer.add_metadata({"/Title": "Coverage test", "/Author": "Test Author"})
    buffer = io.BytesIO()
    writer.write(buffer)

    result = extract_document("sample.pdf", buffer.getvalue())

    assert result.coverage == {
        "page_count": 2,
        "pages_with_text": 0,
        "pages_without_text": 2,
        "page_errors": 0,
        "pages_with_images": 0,
        "embedded_image_count": 0,
        "image_inspection_errors": 0,
        "pages_with_ocr_text": 0,
        "ocr_attempted_pages": 0,
        "ocr_failures": 0,
        "text_page_ratio": 0.0,
    }
    assert result.metadata["title"] == "Coverage test"
    assert result.metadata["author"] == "Test Author"
    assert not result.complete
    assert any("OCR may be needed" in warning for warning in result.warnings)



def test_pdf_identifies_embedded_images_as_ocr_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    import pypdf

    class FakePage:
        def __init__(self) -> None:
            self.images = [object()]

        def extract_text(self) -> str:
            return ""

    class FakeReader:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            self.is_encrypted = False
            self.pages = [FakePage()]
            self.metadata = None

    monkeypatch.setattr(pypdf, "PdfReader", FakeReader)

    result = extract_document("scanned.pdf", b"%PDF-test")

    assert result.coverage["pages_with_images"] == 1
    assert result.coverage["embedded_image_count"] == 1
    assert result.coverage["image_inspection_errors"] == 0
    assert any("scanned-page OCR candidate" in warning for warning in result.warnings)
    assert not result.complete



def test_pdf_uses_optional_ocr_for_pages_without_native_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import pypdf

    import app.ingestion.ocr

    class FakePage:
        images = ()

        def extract_text(self) -> str:
            return ""

    class FakeReader:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            self.is_encrypted = False
            self.pages = [FakePage()]
            self.metadata = None

    monkeypatch.setattr(pypdf, "PdfReader", FakeReader)
    monkeypatch.setattr(
        app.ingestion.ocr,
        "extract_pdf_page_ocr",
        lambda *_args, **_kwargs: "نص تمت قراءته ضوئياً",
    )

    result = extract_document("scanned.pdf", b"%PDF-test", ocr_enabled=True)

    assert result.sections[0].locator == "page:1:ocr"
    assert result.sections[0].text == "نص تمت قراءته ضوئياً"
    assert result.coverage["pages_with_ocr_text"] == 1
    assert result.coverage["ocr_attempted_pages"] == 1
    assert result.coverage["ocr_failures"] == 0
    assert result.coverage["text_page_ratio"] == 1.0
    assert result.complete


def test_pdf_ocr_failure_is_reported_without_losing_native_extraction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import pypdf

    import app.ingestion.ocr

    class FakePage:
        images = ()

        def extract_text(self) -> str:
            return ""

    class FakeReader:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            self.is_encrypted = False
            self.pages = [FakePage()]
            self.metadata = None

    def fail_ocr(*_args: object, **_kwargs: object) -> str:
        raise RuntimeError("OCR engine unavailable")

    monkeypatch.setattr(pypdf, "PdfReader", FakeReader)
    monkeypatch.setattr(app.ingestion.ocr, "extract_pdf_page_ocr", fail_ocr)

    result = extract_document("scanned.pdf", b"%PDF-test", ocr_enabled=True)

    assert result.coverage["ocr_failures"] == 1
    assert any("OCR engine unavailable" in warning for warning in result.warnings)
    assert not result.complete
