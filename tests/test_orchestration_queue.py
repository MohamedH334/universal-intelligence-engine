from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from app.orchestration.queue import SQLiteTaskQueue


def test_enqueue_is_idempotent_by_task_and_key(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")

    assert queue.enqueue("task-1", "request-1") is True
    assert queue.enqueue("task-1", "request-1") is False
    assert queue.enqueue("task-2", "request-1") is False
    assert queue.get("task-1")["status"] == "queued"
    assert queue.get("task-2") is None


def test_only_one_worker_can_claim_a_ready_task(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")
    queue.enqueue("task-1", "request-1")

    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(queue.claim_next, ["worker-a", "worker-b"]))

    successful = [claim for claim in claims if claim is not None]
    assert len(successful) == 1
    assert successful[0]["task_id"] == "task-1"
    assert successful[0]["attempts"] == 1


def test_only_lease_owner_can_complete_task(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")
    queue.enqueue("task-1", "request-1")
    claim = queue.claim_next("worker-a")

    assert claim is not None
    assert queue.complete("task-1", "worker-b") is False
    assert queue.complete("task-1", "worker-a") is True
    assert queue.get("task-1")["status"] == "completed"


def test_failure_waits_before_retry_and_stops_at_attempt_limit(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")
    now = datetime(2026, 1, 1, tzinfo=UTC)
    queue.enqueue("task-1", "request-1", max_attempts=2, available_at=now)

    first = queue.claim_next("worker-a", now=now)
    assert first is not None
    assert queue.fail(
        "task-1", "worker-a", "temporary issue",
        retry_delay_seconds=30, now=now,
    ) is True
    assert queue.claim_next("worker-b", now=now + timedelta(seconds=29)) is None

    second = queue.claim_next("worker-b", now=now + timedelta(seconds=30))
    assert second is not None
    assert second["attempts"] == 2
    assert queue.fail("task-1", "worker-b", "still failing", now=now) is True
    assert queue.get("task-1")["status"] == "failed"


def test_expired_lease_is_reclaimed_for_another_worker(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")
    now = datetime(2026, 1, 1, tzinfo=UTC)
    queue.enqueue("task-1", "request-1", max_attempts=2, available_at=now)

    first = queue.claim_next("worker-a", lease_seconds=10, now=now)
    second = queue.claim_next(
        "worker-b", lease_seconds=10, now=now + timedelta(seconds=11)
    )

    assert first is not None
    assert second is not None
    assert second["task_id"] == "task-1"
    assert second["attempts"] == 2
    assert second["lease_owner"] == "worker-b"


def test_expired_final_attempt_becomes_failed(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")
    now = datetime(2026, 1, 1, tzinfo=UTC)
    queue.enqueue("task-1", "request-1", max_attempts=1, available_at=now)

    assert queue.claim_next("worker-a", lease_seconds=5, now=now) is not None
    assert queue.claim_next(
        "worker-b", now=now + timedelta(seconds=6)
    ) is None
    assert queue.get("task-1")["status"] == "failed"


def test_only_active_lease_owner_can_renew_lease(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")
    now = datetime(2026, 1, 1, tzinfo=UTC)
    queue.enqueue("task-1", "request-1", available_at=now)
    claim = queue.claim_next("worker-a", lease_seconds=10, now=now)

    assert claim is not None
    assert queue.renew_lease(
        "task-1", "worker-b", lease_seconds=30, now=now
    ) is False
    assert queue.renew_lease(
        "task-1", "worker-a", lease_seconds=30, now=now + timedelta(seconds=5)
    ) is True
    renewed = queue.get("task-1")
    assert renewed["lease_expires_at"] == (now + timedelta(seconds=35)).isoformat()


def test_expired_lease_cannot_be_renewed(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")
    now = datetime(2026, 1, 1, tzinfo=UTC)
    queue.enqueue("task-1", "request-1", available_at=now)
    assert queue.claim_next("worker-a", lease_seconds=5, now=now) is not None

    assert queue.renew_lease(
        "task-1", "worker-a", lease_seconds=30, now=now + timedelta(seconds=5)
    ) is False


def test_expired_worker_cannot_complete_or_fail_task(tmp_path) -> None:
    queue = SQLiteTaskQueue(tmp_path / "queue.sqlite3")
    now = datetime(2026, 1, 1, tzinfo=UTC)
    queue.enqueue("task-1", "request-1", max_attempts=2, available_at=now)
    assert queue.claim_next("worker-a", lease_seconds=5, now=now) is not None
    expired_at = now + timedelta(seconds=5)

    assert queue.complete("task-1", "worker-a", now=expired_at) is False
    assert queue.fail("task-1", "worker-a", "late result", now=expired_at) is False
    reclaimed = queue.claim_next("worker-b", now=expired_at)

    assert reclaimed is not None
    assert reclaimed["lease_owner"] == "worker-b"
    assert reclaimed["attempts"] == 2
