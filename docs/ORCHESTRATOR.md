# AI Agent Orchestrator — development foundation

This module defines provider-neutral tasks, human approval, an audit trail, and a development-only queue. It does not currently run a background worker or contact external AI services.

## Current behavior

- Tasks carry an objective, type, constraints, assigned provider, status, timestamps, and result/error fields.
- New tasks require approval by default.
- Approval and queue insertion happen in one SQLite transaction; duplicate approvals are rejected.
- Queue records have idempotency keys, bounded attempts, delayed retries, and time-limited leases. An active lease can be renewed only by its current owner before expiry; expired workers cannot renew, complete, or fail a task after their lease expires. Task start, completion, retry scheduling, terminal failure, and queued-task cancellation update task state, queue state, and audit history in one SQLite transaction. Running tasks can renew a live lease only as its current owner; cancellation is deliberately rejected after a task has been leased because cooperative in-flight cancellation is not implemented yet. A new lease owner can recover a task left in `running` after a worker crash; exhausted crash retries can be reconciled into a terminal task failure. Delivery is **at-least-once**, not exactly-once: any future provider-side effects must use stable idempotency keys.
- The manual provider is offline and never sends data externally.
- Gemini, Claude, and OpenCode are disabled placeholders. They make no network calls and require no API keys.
- `GET /orchestration/providers` reports provider names, supported task types, and enabled status without exposing credentials.

## Worker readiness inspection

`app/orchestration/worker.py` currently provides a read-only readiness check:

- It identifies queued tasks assigned to explicitly enabled, non-manual providers.
- It classifies manual, missing, and disabled providers as blocked.
- It reads directly from the queue in stable, paginated order rather than relying on the newest 500 stored tasks; callers can use `limit` (1–500), `offset`, and `has_more` to inspect every queued task.
- It does not claim queue items, change task state, start a background process, or send task content anywhere.
- This is intentional: the project has tested persistence primitives for lifecycle transitions and crash recovery, but it still has no running worker process, automatic heartbeat loop, bounded provider timeouts, cooperative in-flight cancellation, or authenticated worker identity.

The readiness check is not a running worker and does not mean Gemini, Claude, or OpenCode are connected.

## Local development API

- `GET /orchestration/providers` lists provider availability.
- `GET /orchestration/worker/readiness?limit=100&offset=0` reports a page of queued task IDs that are blocked or eligible, plus `has_more`; it never claims tasks or calls providers.
- `POST /orchestration/tasks` creates a task in `awaiting_approval`.
- `GET /orchestration/tasks` and `GET /orchestration/tasks/{task_id}` list and retrieve tasks.
- `POST /orchestration/tasks/{task_id}/approve` moves a task to `pending` and queues it atomically; it does not execute it.
- `GET /orchestration/tasks/{task_id}/audit` returns the task audit history.

## Security boundary

This is not a deployed service. The local API has no authentication or authorization and must not be exposed to the public internet. Before deployment, implement and review authentication, authorization, rate limits, encrypted secret management, managed persistent storage, audit retention, backups, monitoring, and authenticated worker identities. Never commit provider API keys. Uploaded books and extracted text must not be sent to an external provider without explicit per-task approval and a documented data-handling decision.

SQLite queue/storage are for local development and tests only; they are not suitable as a multi-instance production queue or database. GitHub Actions is for short CI jobs, not a permanent orchestrator or private book storage.

## Next stages

1. Build a worker lifecycle with lease renewal, timeouts, cancellation, bounded retries, and idempotent side-effect handling.
2. Implement an execution lifecycle with bounded provider timeouts and cancellation semantics; do not treat a lease as proof that an external side effect happened exactly once.
3. Add authentication and authorization plus secure secret handling.
4. Select managed cloud storage/queue only after checking current free-tier limits and security requirements.
5. Implement remote adapters and a mobile-first dashboard only after provider permissions and data-handling rules are explicit.
