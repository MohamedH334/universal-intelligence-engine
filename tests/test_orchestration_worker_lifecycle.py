from app.orchestration.models import AgentTask, TaskStatus
from app.orchestration.queue import SQLiteTaskQueue
from app.orchestration.store import SQLiteTaskStore


def _queued_task(tmp_path, *, max_attempts: int = 2):
    database = tmp_path / "worker-lifecycle.sqlite3"
    store = SQLiteTaskStore(database)
    queue = SQLiteTaskQueue(database)
    task = AgentTask(
        objective="Process an approved research task",
        assigned_provider="test-provider",
        requires_approval=False,
    )
    store.save(task)
    queue.enqueue(task.id, f"task:{task.id}", max_attempts=max_attempts)
    return task, store, queue


def test_start_and_complete_update_task_queue_and_audit_atomically(tmp_path):
    task, store, queue = _queued_task(tmp_path)
    claimed = queue.claim_next("worker-a")
    assert claimed is not None

    running = store.start_leased_task(task.id, "worker-a")
    assert running is not None
    assert running.status is TaskStatus.RUNNING

    completed = store.complete_leased_task(
        task.id, "worker-a", "Evidence reviewed."
    )

    assert completed is not None
    assert completed.status is TaskStatus.COMPLETED
    assert completed.result == "Evidence reviewed."
    assert queue.get(task.id)["status"] == "completed"
    assert [event["event"] for event in store.audit_events(task.id)] == [
        "task_saved",
        "task_started",
        "task_completed",
    ]


def test_failed_attempt_schedules_retry_and_keeps_task_pending(tmp_path):
    task, store, queue = _queued_task(tmp_path, max_attempts=2)
    queue.claim_next("worker-a")
    assert store.start_leased_task(task.id, "worker-a") is not None

    failed = store.fail_leased_task(
        task.id, "worker-a", "Temporary provider error", retry_delay_seconds=0
    )

    assert failed is not None
    assert failed.status is TaskStatus.PENDING
    assert failed.error == "Temporary provider error"
    assert queue.get(task.id)["status"] == "queued"
    assert store.audit_events(task.id)[-1]["event"] == "task_retry_scheduled"


def test_final_failure_marks_task_and_queue_failed(tmp_path):
    task, store, queue = _queued_task(tmp_path, max_attempts=1)
    queue.claim_next("worker-a")
    assert store.start_leased_task(task.id, "worker-a") is not None

    failed = store.fail_leased_task(
        task.id, "worker-a", "Permanent provider error"
    )

    assert failed is not None
    assert failed.status is TaskStatus.FAILED
    assert queue.get(task.id)["status"] == "failed"
    assert store.audit_events(task.id)[-1]["event"] == "task_failed"


def test_expired_or_wrong_worker_cannot_change_task_state(tmp_path):
    task, store, queue = _queued_task(tmp_path)
    queue.claim_next("worker-a")

    assert store.start_leased_task(task.id, "worker-b") is None
    assert store.complete_leased_task(task.id, "worker-b", "invalid") is None
    assert store.get(task.id).status is TaskStatus.PENDING
    assert queue.get(task.id)["status"] == "leased"



def test_expired_worker_lease_can_be_recovered_by_new_owner(tmp_path):
    from datetime import UTC, datetime, timedelta

    task, store, queue = _queued_task(tmp_path, max_attempts=2)
    now = datetime.now(UTC)
    first = queue.claim_next("worker-a", lease_seconds=1, now=now)
    assert first is not None
    assert store.start_leased_task(task.id, "worker-a") is not None

    recovered_claim = queue.claim_next(
        "worker-b", lease_seconds=60, now=now + timedelta(seconds=2)
    )
    assert recovered_claim is not None
    assert recovered_claim["task_id"] == task.id
    assert recovered_claim["attempts"] == 2

    recovered = store.start_leased_task(task.id, "worker-b")

    assert recovered is not None
    assert recovered.status is TaskStatus.RUNNING
    assert store.audit_events(task.id)[-1]["event"] == "task_recovered"


def test_exhausted_crash_retries_reconcile_running_task_to_failed(tmp_path):
    from datetime import UTC, datetime, timedelta

    task, store, queue = _queued_task(tmp_path, max_attempts=1)
    now = datetime.now(UTC)
    first = queue.claim_next("worker-a", lease_seconds=1, now=now)
    assert first is not None
    assert store.start_leased_task(task.id, "worker-a") is not None

    assert queue.claim_next(
        "worker-b", now=now + timedelta(seconds=2)
    ) is None
    assert queue.get(task.id)["status"] == "failed"

    assert store.reconcile_terminal_queue_failures() == 1
    failed = store.get(task.id)
    assert failed is not None
    assert failed.status is TaskStatus.FAILED
    assert "retry limit" in failed.error
    assert store.audit_events(task.id)[-1]["event"] == (
        "task_failed_after_worker_crashes"
    )
    assert store.reconcile_terminal_queue_failures() == 0



def test_running_task_renews_only_current_live_lease_and_audits(tmp_path):
    task, store, queue = _queued_task(tmp_path)
    queue.claim_next("worker-a", lease_seconds=60)
    assert store.start_leased_task(task.id, "worker-a") is not None

    assert store.renew_leased_task(task.id, "worker-b") is False
    assert store.renew_leased_task(task.id, "worker-a", lease_seconds=120) is True

    events = [event["event"] for event in store.audit_events(task.id)]
    assert events[-1] == "task_lease_renewed"
    assert queue.get(task.id)["lease_owner"] == "worker-a"


def test_cancellation_updates_queued_task_and_queue_atomically(tmp_path):
    task, store, queue = _queued_task(tmp_path)
    assert queue.get(task.id)["status"] == "queued"

    cancelled = store.cancel_task(task.id)

    assert cancelled is not None
    assert cancelled.status is TaskStatus.CANCELLED
    assert queue.get(task.id)["status"] == "cancelled"
    assert store.audit_events(task.id)[-1]["event"] == "task_cancelled"


def test_running_or_leased_task_cannot_be_cancelled(tmp_path):
    task, store, queue = _queued_task(tmp_path)
    queue.claim_next("worker-a")
    assert store.start_leased_task(task.id, "worker-a") is not None

    assert store.cancel_task(task.id) is None
    assert store.get(task.id).status is TaskStatus.RUNNING
    assert queue.get(task.id)["status"] == "leased"


def test_awaiting_approval_task_can_be_cancelled(tmp_path):
    database = tmp_path / "cancel-pending.sqlite3"
    store = SQLiteTaskStore(database)
    task = AgentTask(
        objective="Cancel before approval",
        assigned_provider="test-provider",
        requires_approval=True,
    )
    store.save(task)

    cancelled = store.cancel_task(task.id)

    assert cancelled is not None
    assert cancelled.status is TaskStatus.CANCELLED
