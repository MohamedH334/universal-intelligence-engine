# Security baseline

- Never commit passwords, API keys, authentication seeds, recovery codes, or private tokens.
- Keep uploaded books private by default.
- Validate file type, size, and content before processing.
- Store uploads outside the public web root.
- Apply least-privilege access to repositories, storage, and deployment services.
- Record security-relevant actions without logging secrets or full private document contents.
- Test abuse cases and sensitive workflows before production use.

The current scaffold is not production-hardened and must not be used to store sensitive material.
