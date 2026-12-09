import pytest

from app.ingestion.extract import ExtractionError, extract_document


def test_extracts_utf8_text_with_locators() -> None:
    result = extract_document("sample.txt", "First paragraph.\n\nSecond paragraph.".encode())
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
