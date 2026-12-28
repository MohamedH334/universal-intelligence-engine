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


def test_readiness_is_paginated_and_reports_more_queued_tasks(tmp_path) -> None:
    database = tmp_path / "orchestrator.sqlite3"
    queue = SQLiteTaskQueue(database)
    store = SQLiteTaskStore(database)
    providers = {"manual": ManualProvider()}
    tasks = [
        AgentTask(
            objective=f"Human review {index}",
            assigned_provider="manual",
            requires_approval=False,
        )
        for index in range(3)
    ]
    for task in tasks:
        store.save(task)
        queue.enqueue(task.id, f"approved-task:{task.id}")

    first_page = inspect_worker_readiness(
        queue, store, providers, limit=2, offset=0
    )
    second_page = inspect_worker_readiness(
        queue, store, providers, limit=2, offset=2
    )

    assert first_page.blocked_task_ids == tuple(task.id for task in tasks[:2])
    assert first_page.has_more is True
    assert second_page.blocked_task_ids == (tasks[2].id,)
    assert second_page.has_more is False
    assert all(queue.get(task.id)["status"] == "queued" for task in tasks)

def test_readiness_marks_only_explicitly_enabled_remote_provider_eligible(tmp_path) -> None:
    class EnabledProvider:
        name = "test-provider"

        def capabilities(self):
            from app.orchestration.models import ProviderCapability

            return ProviderCapability(
                name=self.name,
                task_types=("research",),
                enabled=True,
            )

        def submit(self, task):
            raise AssertionError("Readiness inspection must not submit tasks.")

        def collect(self, reference):
            raise AssertionError("Readiness inspection must not collect results.")

    database = tmp_path / "orchestrator.sqlite3"
    queue = SQLiteTaskQueue(database)
    store = SQLiteTaskStore(database)
    task = AgentTask(
        objective="Compare two sources",
        assigned_provider="test-provider",
        requires_approval=False,
    )
    store.save(task)
    queue.enqueue(task.id, f"approved-task:{task.id}")

    readiness = inspect_worker_readiness(
        queue, store, {"test-provider": EnabledProvider()}
    )

    assert readiness.eligible_task_ids == (task.id,)
    assert readiness.blocked_task_ids == ()
    assert queue.get(task.id)["status"] == "queued"


def test_readiness_blocks_queue_items_without_a_saved_task(tmp_path) -> None:
    database = tmp_path / "orchestrator.sqlite3"
    queue = SQLiteTaskQueue(database)
    store = SQLiteTaskStore(database)
    queue.enqueue("missing-task", "missing-task-key")

    readiness = inspect_worker_readiness(queue, store, {})

    assert readiness.eligible_task_ids == ()
    assert readiness.blocked_task_ids == ("missing-task",)


def test_readiness_rejects_invalid_page_size_and_offset(tmp_path) -> None:
    database = tmp_path / "orchestrator.sqlite3"
    queue = SQLiteTaskQueue(database)
    store = SQLiteTaskStore(database)

    import pytest

    with pytest.raises(ValueError, match="limit"):
        inspect_worker_readiness(queue, store, {}, limit=0)
    with pytest.raises(ValueError, match="offset"):
        inspect_worker_readiness(queue, store, {}, offset=-1)

