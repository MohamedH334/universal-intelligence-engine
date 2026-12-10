"""Safe worker readiness checks; this module does not execute providers.

The current orchestrator has no production worker lifecycle. This module only
identifies queued tasks whose providers are explicitly enabled, while always
excluding the manual provider. It never claims queue items or sends task data.
"""

from dataclasses import dataclass

from app.orchestration.models import AgentTask
from app.orchestration.providers import AgentProvider
from app.orchestration.queue import SQLiteTaskQueue
from app.orchestration.store import SQLiteTaskStore


@dataclass(frozen=True, slots=True)
class WorkerReadiness:
    """A read-only snapshot of tasks that could be dispatched safely."""

    eligible_task_ids: tuple[str, ...]
    blocked_task_ids: tuple[str, ...]


def inspect_worker_readiness(
    queue: SQLiteTaskQueue,
    store: SQLiteTaskStore,
    providers: dict[str, AgentProvider],
) -> WorkerReadiness:
    """Find queued tasks with enabled non-manual providers, without claiming them."""
    eligible: list[str] = []
    blocked: list[str] = []

    for task in store.list_tasks(limit=500):
        queue_item = queue.get(task.id)
        if queue_item is None or queue_item["status"] != "queued":
            continue

        provider = providers.get(task.assigned_provider)
        if (
            provider is not None
            and provider.name != "manual"
            and provider.capabilities().enabled
        ):
            eligible.append(task.id)
        else:
            blocked.append(task.id)

    return WorkerReadiness(
        eligible_task_ids=tuple(eligible),
        blocked_task_ids=tuple(blocked),
    )
