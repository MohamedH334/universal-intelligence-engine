import sys
import types

import pytest

from app.ingestion.ocr import extract_pdf_page_ocr


def test_pdf_ocr_renders_page_and_closes_resources(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []

    class FakeImage:
        def close(self) -> None:
            events.append("image")

    class FakeBitmap:
        def to_pil(self) -> FakeImage:
            return FakeImage()

        def close(self) -> None:
            events.append("bitmap")

    class FakePage:
        def render(self, *, scale: float) -> FakeBitmap:
            assert scale == pytest.approx(200 / 72)
            return FakeBitmap()

        def close(self) -> None:
            events.append("page")

    class FakeDocument:
        def __init__(self, content: bytes) -> None:
            assert content == b"%PDF-test"

        def __len__(self) -> int:
            return 1

        def __getitem__(self, index: int) -> FakePage:
            assert index == 0
            return FakePage()

        def close(self) -> None:
            events.append("document")

    class FakeTesseractNotFoundError(Exception):
        pass

    def image_to_string(
        image: FakeImage, *, lang: str, timeout: int
    ) -> str:
        assert isinstance(image, FakeImage)
        assert lang == "ara+eng"
        assert timeout == 30
        return "  extracted text  "

    pdfium = types.ModuleType("pypdfium2")
    pdfium.PdfDocument = FakeDocument  # type: ignore[attr-defined]
    tesseract = types.ModuleType("pytesseract")
    tesseract.TesseractNotFoundError = FakeTesseractNotFoundError  # type: ignore[attr-defined]
    tesseract.image_to_string = image_to_string  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pypdfium2", pdfium)
    monkeypatch.setitem(sys.modules, "pytesseract", tesseract)

    result = extract_pdf_page_ocr(b"%PDF-test", 1)

    assert result == "extracted text"
    assert events == ["image", "bitmap", "page", "document"]


def test_pdf_ocr_rejects_invalid_dpi_and_language() -> None:
    with pytest.raises(ValueError, match="DPI"):
        extract_pdf_page_ocr(b"%PDF-test", 1, dpi=400)
    with pytest.raises(ValueError, match="languages"):
        extract_pdf_page_ocr(b"%PDF-test", 1, languages="ara;rm -rf")


def test_pdf_ocr_reports_tesseract_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeImage:
        def close(self) -> None:
            pass

    class FakeBitmap:
        def to_pil(self) -> FakeImage:
            return FakeImage()

        def close(self) -> None:
            pass

    class FakePage:
        def render(self, *, scale: float) -> FakeBitmap:
            return FakeBitmap()

        def close(self) -> None:
            pass

    class FakeDocument:
        def __init__(self, _content: bytes) -> None:
            pass

        def __len__(self) -> int:
            return 1

        def __getitem__(self, _index: int) -> FakePage:
            return FakePage()

        def close(self) -> None:
            pass

    pdfium = types.ModuleType("pypdfium2")
    pdfium.PdfDocument = FakeDocument  # type: ignore[attr-defined]
    tesseract = types.ModuleType("pytesseract")
    tesseract.TesseractNotFoundError = type("TesseractNotFoundError", (Exception,), {})

    def fail_ocr(*_args: object, **_kwargs: object) -> str:
        raise RuntimeError("execution timed out")

    tesseract.image_to_string = fail_ocr  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pypdfium2", pdfium)
    monkeypatch.setitem(sys.modules, "pytesseract", tesseract)

    with pytest.raises(RuntimeError, match="timed out"):
        extract_pdf_page_ocr(b"%PDF-test", 1)
