# Architecture

The system is organized as independent layers coordinated by a central application.

## Planned layers

1. **Ingestion** — file validation, format detection, text/layout extraction, OCR, page and section tracking, and coverage reporting.
2. **Domain engines** — specialized analysis workflows selected by subject and task.
3. **Knowledge** — source-aware records, metadata, indexing, and retrieval.
4. **Reasoning** — comparisons, evidence evaluation, contradiction detection, and knowledge-gap reporting.
5. **Production** — skill extraction and original work products based on generalized techniques.
6. **Safety** — policy checks, permissions, auditability, and human review for sensitive operations.
7. **Interface/API** — Arabic-first mobile-friendly access to the system.

## Design constraints

- Support an extensible range of book subjects and languages.
- Exclude the music domain entirely.
- Keep Quranic sciences and tajweed as an independent area within Islamic studies.
- Preserve source attribution and distinguish extracted facts from inference.
- Never report a document as fully processed unless measurable coverage supports that claim.
- Literary analysis may describe general craft techniques, but must not imitate a living or otherwise protected author's distinctive expressive style.
- Safety controls must evaluate request content and likely outcomes, not rely only on a user's stated intent.

This document describes the target architecture, not completed capabilities. Each layer must be implemented and tested before being marked complete.
