from app.orchestration.models import AgentTask
from app.orchestration.providers import DisabledRemoteProvider, ManualProvider
from app.orchestration.queue import SQLiteTaskQueue
from app.orchestration.store import SQLiteTaskStore
from app.orchestration.worker import inspect_worker_readiness


def test_readiness_does_not_claim_manual_or_disabled_provider_tasks(tmp_path) -> None:
    database = tmp_path / "orchestrator.sqlite3"
    queue = SQLiteTaskQueue(database)
    store = SQLiteTaskStore(database)
    providers = {
        "manual": ManualProvider(),
        "gemini": DisabledRemoteProvider("gemini", ("research",)),
    }
    manual_task = AgentTask(
        objective="Review a source",
        assigned_provider="manual",
        requires_approval=False,
    )
    remote_task = AgentTask(
        objective="Compare sources",
        assigned_provider="gemini",
        requires_approval=False,
    )
    store.save(manual_task)
    store.save(remote_task)
    queue.enqueue(manual_task.id, f"approved-task:{manual_task.id}")
    queue.enqueue(remote_task.id, f"approved-task:{remote_task.id}")

    readiness = inspect_worker_readiness(queue, store, providers)

    assert readiness.eligible_task_ids == ()
    assert set(readiness.blocked_task_ids) == {manual_task.id, remote_task.id}
    assert queue.get(manual_task.id)["status"] == "queued"
    assert queue.get(remote_task.id)["status"] == "queued"


def test_readiness_only_reports_queued_tasks(tmp_path) -> None:
    database = tmp_path / "orchestrator.sqlite3"
    queue = SQLiteTaskQueue(database)
    store = SQLiteTaskStore(database)
    providers = {"manual": ManualProvider()}
    task = AgentTask(
        objective="Human review",
        assigned_provider="manual",
        requires_approval=False,
    )
    store.save(task)

    readiness = inspect_worker_readiness(queue, store, providers)

    assert readiness.eligible_task_ids == ()
    assert readiness.blocked_task_ids == ()
