# AI Agent Orchestrator — initial foundation

This module introduces a provider-neutral task contract without enabling network calls.

## Current behavior

- Tasks have an ID, type, objective, constraints, provider, status, timestamps, and result/error fields.
- New tasks require approval by default. Only approved tasks become pending/submittable.
- A manual/offline provider is available for contract testing.
- Gemini, Claude, and OpenCode are registered as disabled placeholders. They make no network calls and require no API keys.
- Provider capabilities are explicit and remote providers remain disabled by default.
- A development SQLite repository persists task records and append-only audit events; it is not a production cloud database.

## Security boundary

This is not a deployed service and has no public orchestration endpoint. Do not expose it publicly until authentication, authorization, rate limits, encrypted secret management, persistent managed task storage, audit logging, and retention controls are implemented and reviewed. Never commit provider API keys. Uploaded books and extracted text must not be sent to a provider without explicit per-task approval and a documented data-handling decision.

## Next stages

1. Add a managed cloud database and deployment after checking current free-tier limits and security requirements.
2. Add a durable queue, worker lifecycle, retries, timeouts, rate limits, and idempotency.
3. Add authenticated mobile-first task dashboard and provider connection status.
4. Implement remote adapters only after secure secrets are configured and explicit provider/data permissions exist.
5. Run integration tests with each provider before enabling background execution.

GitHub Actions remains for short CI jobs, not as a permanent orchestrator or private book storage.
