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
