# Universal Intelligence Engine

A modular, Arabic-first, multilingual platform for reading books, extracting traceable knowledge, analyzing subject matter, comparing sources, and producing original work from generalized knowledge.

## Current status

This repository is an **early development foundation**, not a finished or production-ready platform.

Implemented:
- FastAPI service with health, root, document extraction, and document retrieval endpoints.
- Initial upload-format extraction for UTF-8 TXT/Markdown, text-based PDF, and DOCX paragraphs and table rows.
- Page/paragraph locators, extraction warnings, and conservative completeness reporting.
- PDF page coverage metrics, embedded-image counts, per-page extraction warnings, and standard PDF metadata capture.
- Optional, opt-in scanned-PDF OCR adapter using PDFium, PyTesseract, and a system Tesseract installation; Arabic and English are the default OCR languages, with a configurable page limit.
- Local SQLite persistence for original uploaded bytes, document metadata, extraction warnings, and ordered text sections.
- Baseline screening that excludes the music subject domain and blocks explicit requests to target or harm religious groups.
- Automated tests and GitHub Actions test workflow.

Not implemented yet:
- OCR for embedded DOCX images, full document layout reconstruction, and visual/table understanding.
- Authentication, multi-user permissions, encrypted storage, backups, and production audit logs.
- Semantic/vector search and knowledge graph.
- Real domain-specific analysis engines or LLM integration.
- Advanced evidence reasoning, contradiction detection, and gap analysis.
- Arabic mobile interface and cloud deployment.

## Optional PDF OCR

OCR is disabled by default. Install the optional Python dependency with:

```bash
python -m pip install -e ".[ocr]"
```

Also install the Tesseract system application and its Arabic and English language data. Then configure:

- `UIE_OCR_ENABLED=true`
- `UIE_OCR_LANGUAGES=ara+eng`
- `UIE_OCR_DPI=200` (maximum 300)
- `UIE_OCR_MAX_PAGES=20` (limits OCR work per document)

OCR increases CPU and memory use. Keep it disabled on small free hosting instances until resource limits are understood. A page that cannot be OCR-processed is reported as incomplete rather than silently treated as read.

## Storage notes

The current SQLite store is a local development foundation. It stores uploaded file bytes and extracted text in the configured database file. It is not yet suitable for public or multi-user deployment: authentication, authorization, encryption, backup/restore, retention controls, and operational monitoring are still required.

Set `UIE_DATABASE_URL` to a SQLite URL such as `sqlite:///./data/uie.sqlite3` to choose the database location.

## Project principles

- Support an extensible range of subjects and languages.
- Exclude music as a supported subject area.
- Keep Quranic sciences and tajweed as a distinct area within Islamic studies.
- Preserve source/page provenance and report processing gaps honestly.
- Analyze literary craft at a general level without imitating an author's distinctive expression.
- Protect people of every religion from targeted harm while allowing neutral scholarship and comparative religion.

## Run locally

```bash
python -m pip install -e ".[dev]"
uvicorn app.main:app --host 0.0.0.0 --port 8000
pytest
```

The baseline policy checks are not a complete safety guarantee. Do not upload sensitive or irreplaceable material until authentication, private storage, backups, and production security controls are implemented.
