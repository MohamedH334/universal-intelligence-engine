"""SQLite task persistence for development; not a production cloud database."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.orchestration.models import AgentTask, TaskStatus
from app.orchestration.queue import SQLiteTaskQueue


class SQLiteTaskStore:
    """Persist tasks and append-only audit events in one SQLite database."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS agent_tasks (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS task_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    event TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_audit_task_id ON task_audit(task_id)"
            )

    @staticmethod
    def _serialize(task: AgentTask) -> str:
        return json.dumps(
            {
                "objective": task.objective,
                "task_type": task.task_type,
                "constraints": task.constraints,
                "assigned_provider": task.assigned_provider,
                "requires_approval": task.requires_approval,
                "id": task.id,
                "status": task.status.value,
                "result": task.result,
                "error": task.error,
                "created_at": task.created_at.isoformat(),
                "updated_at": task.updated_at.isoformat(),
            },
            ensure_ascii=False,
        )

    @staticmethod
    def _deserialize(payload: str) -> AgentTask:
        from datetime import datetime

        data: dict[str, Any] = json.loads(payload)
        task = AgentTask(
            objective=data["objective"],
            task_type=data["task_type"],
            constraints=data["constraints"],
            assigned_provider=data["assigned_provider"],
            requires_approval=False,
            id=data["id"],
        )
        task.status = TaskStatus(data["status"])
        task.result = data["result"]
        task.error = data["error"]
        task.created_at = datetime.fromisoformat(data["created_at"])
        task.updated_at = datetime.fromisoformat(data["updated_at"])
        task.requires_approval = data["requires_approval"]
        return task

    def save(self, task: AgentTask, event: str = "task_saved") -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO agent_tasks(id, payload, created_at, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,
                     updated_at=excluded.updated_at""",
                (task.id, self._serialize(task), task.created_at.isoformat(), task.updated_at.isoformat()),
            )
            connection.execute(
                "INSERT INTO task_audit(task_id, event, details, created_at) VALUES (?, ?, ?, ?)",
                (task.id, event, "{}", task.updated_at.isoformat()),
            )

    def get(self, task_id: str) -> AgentTask | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return self._deserialize(row["payload"]) if row else None

    def list_tasks(self, limit: int = 100) -> list[AgentTask]:
        if not 1 <= limit <= 500:
            raise ValueError("Task list limit must be between 1 and 500.")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM agent_tasks ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._deserialize(row["payload"]) for row in rows]

    def audit_events(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT event_id, event, details, created_at FROM task_audit
                   WHERE task_id = ? ORDER BY event_id""",
                (task_id,),
            ).fetchall()
        return [dict(row) for row in rows]


    def start_leased_task(self, task_id: str, worker_id: str) -> AgentTask | None:
        """Move a task to running only while the caller owns a live queue lease."""
        from datetime import UTC, datetime

        now = datetime.now(UTC)
        now_text = now.isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            lease = connection.execute(
                """SELECT 1 FROM task_queue WHERE task_id = ?
                   AND status = 'leased' AND lease_owner = ?
                   AND lease_expires_at > ?""",
                (task_id, worker_id, now_text),
            ).fetchone()
            row = connection.execute(
                "SELECT payload FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if lease is None or row is None:
                connection.rollback()
                return None
            task = self._deserialize(row["payload"])
            if task.status not in (TaskStatus.PENDING, TaskStatus.RUNNING):
                connection.rollback()
                return None
            recovering = task.status is TaskStatus.RUNNING
            task.status = TaskStatus.RUNNING
            task.updated_at = now
            connection.execute(
                "UPDATE agent_tasks SET payload = ?, updated_at = ? WHERE id = ?",
                (self._serialize(task), now_text, task_id),
            )
            connection.execute(
                """INSERT INTO task_audit(task_id, event, details, created_at)
                   VALUES (?, ?, ?, ?)""",
                (
                    task_id,
                    "task_recovered" if recovering else "task_started",
                    json.dumps({"worker_id": worker_id}),
                    now_text,
                ),
            )
            connection.commit()
            return task

    def complete_leased_task(
        self, task_id: str, worker_id: str, result: str
    ) -> AgentTask | None:
        """Atomically complete a running task and acknowledge its live lease."""
        from datetime import UTC, datetime

        now = datetime.now(UTC)
        now_text = now.isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            lease = connection.execute(
                """SELECT 1 FROM task_queue WHERE task_id = ?
                   AND status = 'leased' AND lease_owner = ?
                   AND lease_expires_at > ?""",
                (task_id, worker_id, now_text),
            ).fetchone()
            row = connection.execute(
                "SELECT payload FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if lease is None or row is None:
                connection.rollback()
                return None
            task = self._deserialize(row["payload"])
            if task.status is not TaskStatus.RUNNING:
                connection.rollback()
                return None
            task.status = TaskStatus.COMPLETED
            task.result = result
            task.error = None
            task.updated_at = now
            connection.execute(
                """UPDATE task_queue SET status = 'completed', lease_owner = NULL,
                   lease_expires_at = NULL, updated_at = ? WHERE task_id = ?""",
                (now_text, task_id),
            )
            connection.execute(
                "UPDATE agent_tasks SET payload = ?, updated_at = ? WHERE id = ?",
                (self._serialize(task), now_text, task_id),
            )
            connection.execute(
                """INSERT INTO task_audit(task_id, event, details, created_at)
                   VALUES (?, 'task_completed', ?, ?)""",
                (task_id, json.dumps({"worker_id": worker_id}), now_text),
            )
            connection.commit()
            return task

    def fail_leased_task(
        self,
        task_id: str,
        worker_id: str,
        error: str,
        *,
        retry_delay_seconds: int = 30,
    ) -> AgentTask | None:
        """Atomically schedule a bounded retry or record terminal task failure."""
        from datetime import UTC, datetime, timedelta

        if not 0 <= retry_delay_seconds <= 86400:
            raise ValueError("retry_delay_seconds must be between 0 and 86400.")
        now = datetime.now(UTC)
        now_text = now.isoformat()
        retry_at = (now + timedelta(seconds=retry_delay_seconds)).isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            lease = connection.execute(
                """SELECT attempts, max_attempts FROM task_queue
                   WHERE task_id = ? AND status = 'leased' AND lease_owner = ?
                   AND lease_expires_at > ?""",
                (task_id, worker_id, now_text),
            ).fetchone()
            row = connection.execute(
                "SELECT payload FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if lease is None or row is None:
                connection.rollback()
                return None
            task = self._deserialize(row["payload"])
            if task.status is not TaskStatus.RUNNING:
                connection.rollback()
                return None
            terminal = lease["attempts"] >= lease["max_attempts"]
            task.status = TaskStatus.FAILED if terminal else TaskStatus.PENDING
            task.error = error[:2000]
            task.updated_at = now
            connection.execute(
                """UPDATE task_queue SET status = ?, available_at = ?,
                   lease_owner = NULL, lease_expires_at = NULL, last_error = ?,
                   updated_at = ? WHERE task_id = ?""",
                ("failed" if terminal else "queued", retry_at, error[:2000], now_text, task_id),
            )
            connection.execute(
                "UPDATE agent_tasks SET payload = ?, updated_at = ? WHERE id = ?",
                (self._serialize(task), now_text, task_id),
            )
            connection.execute(
                """INSERT INTO task_audit(task_id, event, details, created_at)
                   VALUES (?, ?, ?, ?)""",
                (
                    task_id,
                    "task_failed" if terminal else "task_retry_scheduled",
                    json.dumps({"worker_id": worker_id, "terminal": terminal}),
                    now_text,
                ),
            )
            connection.commit()
            return task

    def renew_leased_task(
        self,
        task_id: str,
        worker_id: str,
        *,
        lease_seconds: int = 60,
    ) -> bool:
        """Renew a running task's lease without allowing stale owners to revive it."""
        from datetime import UTC, datetime, timedelta

        if not worker_id.strip():
            raise ValueError("worker_id must not be empty.")
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600.")
        now = datetime.now(UTC)
        now_text = now.isoformat()
        expiry_text = (now + timedelta(seconds=lease_seconds)).isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT payload FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                connection.rollback()
                return False
            task = self._deserialize(row["payload"])
            if task.status is not TaskStatus.RUNNING:
                connection.rollback()
                return False
            cursor = connection.execute(
                """UPDATE task_queue SET lease_expires_at = ?, updated_at = ?
                   WHERE task_id = ? AND status = 'leased'
                     AND lease_owner = ? AND lease_expires_at > ?""",
                (expiry_text, now_text, task_id, worker_id, now_text),
            )
            if cursor.rowcount != 1:
                connection.rollback()
                return False
            connection.execute(
                """INSERT INTO task_audit(task_id, event, details, created_at)
                   VALUES (?, 'task_lease_renewed', ?, ?)""",
                (task_id, json.dumps({"worker_id": worker_id}), now_text),
            )
            connection.commit()
            return True

    def cancel_task(self, task_id: str) -> AgentTask | None:
        """Cancel a task only before a worker has leased it."""
        from datetime import UTC, datetime

        now_text = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            SQLiteTaskQueue.initialize(connection)
            row = connection.execute(
                "SELECT payload FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                connection.rollback()
                return None
            task = self._deserialize(row["payload"])
            if task.status not in (TaskStatus.PENDING, TaskStatus.AWAITING_APPROVAL):
                connection.rollback()
                return None
            queue_row = connection.execute(
                "SELECT status FROM task_queue WHERE task_id = ?", (task_id,)
            ).fetchone()
            if queue_row is not None and queue_row["status"] != "queued":
                connection.rollback()
                return None
            task.status = TaskStatus.CANCELLED
            task.updated_at = datetime.now(UTC)
            if queue_row is not None:
                connection.execute(
                    """UPDATE task_queue SET status = 'cancelled',
                       lease_owner = NULL, lease_expires_at = NULL, updated_at = ?
                       WHERE task_id = ? AND status = 'queued'""",
                    (now_text, task_id),
                )
            connection.execute(
                "UPDATE agent_tasks SET payload = ?, updated_at = ? WHERE id = ?",
                (self._serialize(task), now_text, task_id),
            )
            connection.execute(
                """INSERT INTO task_audit(task_id, event, details, created_at)
                   VALUES (?, 'task_cancelled', '{}', ?)""",
                (task_id, now_text),
            )
            connection.commit()
            return task

    def reconcile_terminal_queue_failures(self) -> int:
        """Mark running tasks failed when their queue exhausted expired leases."""
        from datetime import UTC, datetime

        now_text = datetime.now(UTC).isoformat()
        reconciled = 0
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                """SELECT t.id, t.payload, q.last_error FROM agent_tasks AS t
                   JOIN task_queue AS q ON q.task_id = t.id
                   WHERE q.status = 'failed'"""
            ).fetchall()
            for row in rows:
                task = self._deserialize(row["payload"])
                if task.status is not TaskStatus.RUNNING:
                    continue
                task.status = TaskStatus.FAILED
                task.error = row["last_error"] or (
                    "Worker lease expired and the retry limit was exhausted."
                )
                task.updated_at = datetime.now(UTC)
                connection.execute(
                    "UPDATE agent_tasks SET payload = ?, updated_at = ? WHERE id = ?",
                    (self._serialize(task), task.updated_at.isoformat(), task.id),
                )
                connection.execute(
                    """INSERT INTO task_audit(task_id, event, details, created_at)
                       VALUES (?, 'task_failed_after_worker_crashes', ?, ?)""",
                    (
                        task.id,
                        json.dumps({"reason": "lease_expired_retry_limit"}),
                        now_text,
                    ),
                )
                reconciled += 1
            connection.commit()
        return reconciled

    def approve_and_enqueue(self, task_id: str) -> AgentTask | None:
        """Atomically approve a task and place it in the durable queue."""
        from datetime import UTC, datetime

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT payload FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                connection.rollback()
                return None

            task = self._deserialize(row["payload"])
            task.approve()
            SQLiteTaskQueue.initialize(connection)
            inserted = SQLiteTaskQueue.enqueue_on(
                connection,
                task.id,
                f"approved-task:{task.id}",
            )
            if not inserted:
                connection.rollback()
                raise ValueError("Task already has a queue entry.")

            connection.execute(
                """UPDATE agent_tasks SET payload = ?, updated_at = ?
                   WHERE id = ?""",
                (self._serialize(task), task.updated_at.isoformat(), task.id),
            )
            connection.execute(
                """INSERT INTO task_audit(task_id, event, details, created_at)
                   VALUES (?, ?, ?, ?)""",
                (
                    task.id,
                    "task_approved_and_queued",
                    json.dumps({"queue_status": "queued"}),
                    datetime.now(UTC).isoformat(),
                ),
            )
            connection.commit()
            return task
