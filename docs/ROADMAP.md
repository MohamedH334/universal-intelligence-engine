# Implementation roadmap

- [x] Establish repository structure and minimal API entry point.
- [ ] Add configuration validation and structured logging.
- [ ] Implement secure upload controls, authentication, and document inventory.
- [x] Add initial PDF, DOCX, TXT, and Markdown extraction with page/section provenance, including DOCX table rows (images, headers/footers, and full coverage remain incomplete).
- [ ] Add OCR and layout-aware extraction for scanned documents (embedded PDF image detection and OCR-candidate warnings are implemented; text recognition is not yet implemented).
- [x] Add initial PDF page coverage metrics, embedded-image counts, per-page extraction warnings, and standard PDF metadata capture; OCR text recognition and visual layout inspection remain open.
- [x] Implement initial SQLite persistence for original uploads, metadata, and source-aware extracted sections (local development only; production security and backup controls remain open).
- [ ] Add semantic retrieval behind a replaceable interface.
- [ ] Implement subject routing and domain analysis contracts.
- [ ] Implement evidence comparison, contradiction, and gap analysis.
- [ ] Expand safety policy evaluation, audit logs, and adversarial test suites (baseline screening and starter tests exist).
- [ ] Add Arabic mobile-first user interface.
- [ ] Add deployment configuration and operational monitoring.

A roadmap item is complete only after implementation and tests exist. Free hosting limits, sleep behavior, storage quotas, and resource constraints must be evaluated before deployment.
