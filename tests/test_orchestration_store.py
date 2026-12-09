from app.orchestration.models import AgentTask, TaskStatus
from app.orchestration.store import SQLiteTaskStore


def test_task_round_trip_and_audit_history(tmp_path) -> None:
    store = SQLiteTaskStore(tmp_path / "tasks.sqlite3")
    task = AgentTask(objective="Review the extraction pipeline")

    store.save(task, event="task_created")
    loaded = store.get(task.id)

    assert loaded is not None
    assert loaded.id == task.id
    assert loaded.objective == task.objective
    assert loaded.status is TaskStatus.AWAITING_APPROVAL
    assert [event["event"] for event in store.audit_events(task.id)] == ["task_created"]


def test_approved_task_update_is_persisted(tmp_path) -> None:
    store = SQLiteTaskStore(tmp_path / "tasks.sqlite3")
    task = AgentTask(objective="Compare source evidence")
    store.save(task)

    task.approve()
    store.save(task, event="task_approved")

    assert store.get(task.id).status is TaskStatus.PENDING
    assert len(store.audit_events(task.id)) == 2


def test_task_list_limit_is_bounded(tmp_path) -> None:
    store = SQLiteTaskStore(tmp_path / "tasks.sqlite3")
    try:
        store.list_tasks(limit=0)
    except ValueError as exc:
        assert "between 1 and 500" in str(exc)
    else:
        raise AssertionError("Expected invalid task list limit to be rejected")
