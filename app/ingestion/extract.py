"""Small, provenance-aware document extraction foundation."""
from __future__ import annotations

import io
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

MAX_FILE_BYTES = 25 * 1024 * 1024
SUPPORTED_SUFFIXES = {".txt", ".md", ".pdf", ".docx"}


@dataclass(frozen=True)
class ExtractedSection:
    locator: str
    text: str


@dataclass(frozen=True)
class ExtractionResult:
    filename: str
    media_type: str
    sections: tuple[ExtractedSection, ...]
    extracted_characters: int
    complete: bool
    warnings: tuple[str, ...]
    coverage: dict[str, int | float | None] = field(default_factory=dict)
    metadata: dict[str, str] = field(default_factory=dict)


class ExtractionError(ValueError):
    """Raised when an upload is unsupported or cannot be safely extracted."""


def _check_file(path: Path, content: bytes) -> str:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ExtractionError(f"Unsupported file type: {suffix or 'unknown'}")
    if not content:
        raise ExtractionError("The uploaded file is empty.")
    if len(content) > MAX_FILE_BYTES:
        raise ExtractionError("The file exceeds the 25 MiB processing limit.")
    return suffix


def _iter_docx_blocks(document: object) -> Iterator[object]:
    """Yield top-level paragraphs and tables in their original document order."""
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    body = document.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, document)
        elif isinstance(child, CT_Tbl):
            yield Table(child, document)


def extract_document(
    filename: str,
    content: bytes,
    *,
    ocr_enabled: bool = False,
    ocr_languages: str = "ara+eng",
    ocr_dpi: int = 200,
    ocr_max_pages: int = 20,
) -> ExtractionResult:
    """Extract text while retaining page/section locators and uncertainty."""
    path = Path(filename)
    suffix = _check_file(path, content)
    warnings: list[str] = []
    sections: list[ExtractedSection] = []

    if suffix in {".txt", ".md"}:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ExtractionError("Text files must be UTF-8 encoded.") from exc
        sections = [
            ExtractedSection(locator=f"line-block:{i + 1}", text=block)
            for i, block in enumerate(part.strip() for part in text.split("\n\n"))
            if block
        ]
        if not sections and text.strip():
            sections = [ExtractedSection(locator="document", text=text.strip())]

    elif suffix == ".pdf":
        try:
            from pypdf import PdfReader
            from pypdf.errors import PdfReadError

            reader = PdfReader(io.BytesIO(content), strict=False)
            if reader.is_encrypted:
                try:
                    decrypted = reader.decrypt("")
                except Exception as exc:
                    raise ExtractionError(
                        "Encrypted PDF requires a supported password workflow."
                    ) from exc
                if not decrypted:
                    raise ExtractionError("Encrypted PDF requires a supported password workflow.")

            page_count = len(reader.pages)
            pages_with_text = 0
            pages_without_text = 0
            page_errors = 0
            pages_with_images = 0
            embedded_image_count = 0
            image_inspection_errors = 0
            pages_with_ocr = 0
            ocr_failures = 0
            ocr_attempted_pages = 0
            for page_number, page in enumerate(reader.pages, start=1):
                image_count = 0
                try:
                    page_text = (page.extract_text() or "").strip()
                except (PdfReadError, KeyError, TypeError, ValueError):
                    page_text = ""
                    page_errors += 1
                    warnings.append(
                        f"Page {page_number} could not be extracted; manual review or OCR may be required."
                    )

                try:
                    page_images = page.images
                    image_count = len(page_images)
                    embedded_image_count += image_count
                    if image_count:
                        pages_with_images += 1
                except (PdfReadError, KeyError, TypeError, ValueError, AttributeError):
                    image_inspection_errors += 1
                    warnings.append(
                        f"Embedded images on page {page_number} could not be inspected."
                    )

                if page_text:
                    pages_with_text += 1
                    sections.append(ExtractedSection(f"page:{page_number}", page_text))
                else:
                    pages_without_text += 1
                    if ocr_enabled and ocr_attempted_pages < ocr_max_pages:
                        from app.ingestion.ocr import extract_pdf_page_ocr

                        ocr_attempted_pages += 1
                        try:
                            page_text = extract_pdf_page_ocr(
                                content,
                                page_number,
                                languages=ocr_languages,
                                dpi=ocr_dpi,
                            )
                        except (RuntimeError, ValueError) as exc:
                            ocr_failures += 1
                            warnings.append(str(exc))
                        if page_text:
                            pages_with_ocr += 1
                            sections.append(
                                ExtractedSection(f"page:{page_number}:ocr", page_text)
                            )
                    if not page_text:
                        if image_count:
                            warnings.append(
                                f"Page {page_number} contains embedded images but no extractable text; "
                                "it is a scanned-page OCR candidate."
                            )
                        else:
                            warnings.append(
                                f"Page {page_number} contains no extractable text; "
                                "it may be scanned or blank."
                            )
                image_count = 0

            if pages_without_text > pages_with_ocr and not page_errors:
                warnings.append(
                    "Some pages still have no extracted text; visual review or OCR may be needed."
                )
            coverage = {
                "page_count": page_count,
                "pages_with_text": pages_with_text,
                "pages_without_text": pages_without_text,
                "page_errors": page_errors,
                "pages_with_images": pages_with_images,
                "embedded_image_count": embedded_image_count,
                "image_inspection_errors": image_inspection_errors,
                "pages_with_ocr_text": pages_with_ocr,
                "ocr_attempted_pages": ocr_attempted_pages,
                "ocr_failures": ocr_failures,
                "text_page_ratio": (
                    round((pages_with_text + pages_with_ocr) / page_count, 4)
                    if page_count
                    else 0.0
                ),
            }
            info = reader.metadata
            metadata = {
                key: str(value)
                for key, value in (
                    ("title", info.title if info else None),
                    ("author", info.author if info else None),
                    ("subject", info.subject if info else None),
                    ("creator", info.creator if info else None),
                    ("producer", info.producer if info else None),
                )
                if value
            }
        except Exception as exc:
            raise ExtractionError(f"Could not parse PDF: {exc}") from exc

    elif suffix == ".docx":
        try:
            from docx import Document
            from docx.table import Table
            from docx.text.paragraph import Paragraph

            document = Document(io.BytesIO(content))
            paragraph_number = 0
            table_number = 0
            for block in _iter_docx_blocks(document):
                if isinstance(block, Paragraph):
                    paragraph_text = block.text.strip()
                    if paragraph_text:
                        paragraph_number += 1
                        sections.append(
                            ExtractedSection(f"paragraph:{paragraph_number}", paragraph_text)
                        )
                elif isinstance(block, Table):
                    table_number += 1
                    for row_number, row in enumerate(block.rows, start=1):
                        cell_texts = [
                            " ".join(part.strip() for part in cell.text.splitlines() if part.strip())
                            for cell in row.cells
                        ]
                        row_text = " | ".join(value for value in cell_texts if value)
                        if row_text:
                            sections.append(
                                ExtractedSection(
                                    f"table:{table_number}:row:{row_number}", row_text
                                )
                            )
            warnings.append(
                "DOCX headers, footers, images, and embedded objects are not yet included "
                "in coverage."
            )
        except Exception as exc:
            raise ExtractionError(f"Could not parse DOCX: {exc}") from exc

    extracted = sum(len(section.text) for section in sections)
    complete = bool(sections) and not warnings

    return ExtractionResult(
        filename=path.name,
        media_type=suffix.lstrip("."),
        sections=tuple(sections),
        extracted_characters=extracted,
        complete=complete,
        warnings=tuple(warnings),
        coverage=coverage if suffix == ".pdf" else {"section_count": len(sections)},
        metadata=metadata if suffix == ".pdf" else {},
    )
