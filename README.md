# Universal Intelligence Engine

A modular, Arabic-first, multilingual platform for reading books, extracting traceable knowledge, analyzing subject matter, comparing sources, and producing original work from generalized knowledge.

## Current status

This repository is an **early development foundation**, not a finished or production-ready platform.

Implemented:
- FastAPI service with health, root, and temporary document extraction endpoints.
- Initial upload-format extraction for UTF-8 TXT/Markdown, text-based PDF, and DOCX paragraphs.
- Page/paragraph locators, extraction warnings, and conservative completeness reporting.
- Baseline screening that excludes the music subject domain and blocks explicit requests to target or harm religious groups.
- Initial automated tests and GitHub Actions test workflow.

Not implemented yet:
- OCR for scanned books and layout/table/image extraction.
- Persistent user accounts, permissions, document storage, and audit logs.
- Semantic/vector search and knowledge graph.
- Real domain-specific analysis engines or LLM integration.
- Advanced evidence reasoning, contradiction detection, and gap analysis.
- Arabic mobile interface and cloud deployment.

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
