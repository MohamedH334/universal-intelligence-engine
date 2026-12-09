# Implementation roadmap

- [x] Establish repository structure and minimal API entry point.
- [ ] Add configuration validation and structured logging.
- [ ] Implement secure upload controls, authentication, and document inventory.
- [x] Add initial PDF, DOCX, TXT, and Markdown extraction with page/section provenance, including DOCX table rows (headers, footers, images, and full layout coverage remain incomplete).
- [x] Add optional OCR for scanned PDF pages using PDFium and PyTesseract plus system Tesseract, Arabic/English defaults, configurable DPI, and a per-document page cap; OCR remains disabled by default and needs validation against a representative book corpus.
- [x] Add initial PDF page coverage metrics, embedded-image counts, per-page extraction warnings, and standard PDF metadata capture; visual layout inspection remains open.
- [x] Implement initial SQLite persistence for original uploads, metadata, and source-aware extracted sections (local development only; production security and backup controls remain open).
- [ ] Add OCR and extraction support for DOCX images, headers/footers, and layout-aware tables.
- [ ] Add semantic retrieval behind a replaceable interface.
- [ ] Implement subject routing and domain analysis contracts.
- [ ] Implement evidence comparison, contradiction, and gap analysis.
- [ ] Expand safety policy evaluation, audit logs, and adversarial test suites (baseline screening and starter tests exist).
- [ ] Add Arabic mobile-first user interface.
- [ ] Add deployment configuration and operational monitoring.

A roadmap item is complete only after implementation and tests exist. OCR requires a separate Tesseract system installation and consumes CPU/RAM; keep it disabled on constrained free hosting until representative performance tests are complete. Free hosting limits, sleep behavior, storage quotas, and resource constraints must be evaluated before deployment.
