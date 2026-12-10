"""Safe worker readiness checks; this module does not execute providers.

The current orchestrator has no production worker lifecycle. This module only
identifies queued tasks whose providers are explicitly enabled, while always
excluding the manual provider. It never claims queue items or sends task data.
"""

from dataclasses import dataclass

from app.orchestration.providers import AgentProvider
from app.orchestration.queue import SQLiteTaskQueue
from app.orchestration.store import SQLiteTaskStore


@dataclass(frozen=True, slots=True)
class WorkerReadiness:
    """A paginated, read-only snapshot of queued task readiness."""

    eligible_task_ids: tuple[str, ...]
    blocked_task_ids: tuple[str, ...]
    has_more: bool


def inspect_worker_readiness(
    queue: SQLiteTaskQueue,
    store: SQLiteTaskStore,
    providers: dict[str, AgentProvider],
    *,
    limit: int = 100,
    offset: int = 0,
) -> WorkerReadiness:
    """Inspect one page of queued tasks without claiming or dispatching them."""
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500.")
    if offset < 0:
        raise ValueError("offset must not be negative.")

    task_ids = queue.list_queued_task_ids(limit=limit + 1, offset=offset)
    has_more = len(task_ids) > limit
    eligible: list[str] = []
    blocked: list[str] = []

    for task_id in task_ids[:limit]:
        task = store.get(task_id)
        if task is None:
            blocked.append(task_id)
            continue
        provider = providers.get(task.assigned_provider)
        if (
            provider is not None
            and provider.name != "manual"
            and provider.capabilities().enabled
        ):
            eligible.append(task_id)
        else:
            blocked.append(task_id)

    return WorkerReadiness(
        eligible_task_ids=tuple(eligible),
        blocked_task_ids=tuple(blocked),
        has_more=has_more,
    )
