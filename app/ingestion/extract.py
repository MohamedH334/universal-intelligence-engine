"""Small, provenance-aware document extraction foundation."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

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
            import io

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
            import io

            document = Document(io.BytesIO(content))
            paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
            if paragraphs:
                sections = [
                    ExtractedSection(f"paragraph:{i + 1}", paragraph)
                    for i, paragraph in enumerate(paragraphs)
                ]
            else:
                warnings.append("No paragraph text found; tables and embedded objects are not yet extracted.")
        except Exception as exc:
            raise ExtractionError(f"Could not parse DOCX: {exc}") from exc

    extracted = sum(len(section.text) for section in sections)
    complete = bool(sections) and not warnings
    if suffix == ".docx":
        warnings.append("DOCX tables, images, and embedded objects are not yet included in coverage.")
        complete = False

    return ExtractionResult(
        filename=path.name,
        media_type=suffix.lstrip("."),
        sections=tuple(sections),
        extracted_characters=extracted,
        complete=complete,
        warnings=tuple(warnings),
    )
