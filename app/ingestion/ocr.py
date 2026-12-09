"""Optional OCR adapter for scanned PDF pages.

Install the `ocr` extra and the system Tesseract executable to enable it.
OCR is deliberately opt-in because it consumes additional CPU and memory.
"""
from __future__ import annotations

import shutil


class OCRUnavailableError(RuntimeError):
    """Raised when optional OCR dependencies or language data are unavailable."""


def extract_pdf_page_ocr(
    content: bytes,
    page_number: int,
    *,
    languages: str = "ara+eng",
    dpi: int = 200,
) -> str:
    """OCR one 1-based PDF page using optional PyMuPDF and system Tesseract."""
    if not shutil.which("tesseract"):
        raise OCRUnavailableError(
            "Tesseract is not installed; install it with Arabic and English language data."
        )
    try:
        import fitz
    except ImportError as exc:
        raise OCRUnavailableError(
            "Optional OCR support is missing; install the project with the 'ocr' extra."
        ) from exc

    if not 1 <= dpi <= 300:
        raise ValueError("OCR DPI must be between 1 and 300.")
    if not languages or len(languages) > 64:
        raise ValueError("OCR languages must be a non-empty language code list.")

    try:
        with fitz.open(stream=content, filetype="pdf") as document:
            if page_number < 1 or page_number > document.page_count:
                raise ValueError("OCR page number is outside the document.")
            page = document.load_page(page_number - 1)
            text_page = page.get_textpage_ocr(
                language=languages,
                dpi=dpi,
                full=True,
            )
            return page.get_text(textpage=text_page).strip()
    except OCRUnavailableError:
        raise
    except Exception as exc:
        raise RuntimeError(f"OCR failed on PDF page {page_number}: {exc}") from exc
