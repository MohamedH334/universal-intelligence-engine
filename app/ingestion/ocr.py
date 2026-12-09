"""Optional, resource-bounded OCR adapter for scanned PDF pages.

Install the optional PDFium/PyTesseract dependencies and the system Tesseract
executable with the required language data. OCR remains opt-in.
"""
from __future__ import annotations

import re

OCR_TIMEOUT_SECONDS = 30
_LANGUAGE_PATTERN = re.compile(r"^[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*$")


class OCRUnavailableError(RuntimeError):
    """Raised when optional OCR dependencies or language data are unavailable."""


def extract_pdf_page_ocr(
    content: bytes,
    page_number: int,
    *,
    languages: str = "ara+eng",
    dpi: int = 200,
) -> str:
    """Render and OCR one 1-based PDF page, with a bounded Tesseract timeout."""
    if not 72 <= dpi <= 300:
        raise ValueError("OCR DPI must be between 72 and 300.")
    if not _LANGUAGE_PATTERN.fullmatch(languages):
        raise ValueError("OCR languages must be Tesseract codes separated by '+'.")
    try:
        import pypdfium2 as pdfium
        import pytesseract
    except ImportError as exc:
        raise OCRUnavailableError(
            "Optional OCR support is missing; install the project with the 'ocr' extra."
        ) from exc

    document = None
    page = None
    bitmap = None
    image = None
    try:
        document = pdfium.PdfDocument(content)
        if page_number < 1 or page_number > len(document):
            raise ValueError("OCR page number is outside the document.")
        page = document[page_number - 1]
        bitmap = page.render(scale=dpi / 72)
        image = bitmap.to_pil()
        try:
            return pytesseract.image_to_string(
                image,
                lang=languages,
                timeout=OCR_TIMEOUT_SECONDS,
            ).strip()
        except pytesseract.TesseractNotFoundError as exc:
            raise OCRUnavailableError(
                "Tesseract is not installed; install it with Arabic and English language data."
            ) from exc
        except RuntimeError as exc:
            raise RuntimeError(
                f"OCR timed out or failed on PDF page {page_number}: {exc}"
            ) from exc
    except (OCRUnavailableError, ValueError, RuntimeError):
        raise
    except Exception as exc:
        raise RuntimeError(f"OCR failed on PDF page {page_number}: {exc}") from exc
    finally:
        if image is not None:
            image.close()
        if bitmap is not None:
            bitmap.close()
        if page is not None:
            page.close()
        if document is not None:
            document.close()
