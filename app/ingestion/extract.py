"""Small, provenance-aware document extraction foundation."""
from __future__ import annotations

import io
from collections.abc import Iterator
from dataclasses import dataclass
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


def extract_document(filename: str, content: bytes) -> ExtractionResult:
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

            reader = PdfReader(io.BytesIO(content), strict=False)
            for page_number, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    sections.append(ExtractedSection(f"page:{page_number}", page_text))
            if not sections:
                warnings.append("No embedded text found; scanned pages require OCR.")
            elif len(sections) < len(reader.pages):
                warnings.append("Some pages yielded no text; OCR may be required.")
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
    )
