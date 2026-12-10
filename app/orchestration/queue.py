"""Durable SQLite queue primitives for local development only.

Claims are serialized with BEGIN IMMEDIATE. This is suitable for tests and a
single-host development setup, not a multi-instance production queue.
"""

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


class SQLiteTaskQueue:
    """Persist queue state, leases, retries, and idempotency keys."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            self.initialize(connection)

    @staticmethod
    def initialize(connection: sqlite3.Connection) -> None:
        """Create queue tables on an existing transaction connection."""
        connection.execute(
            """CREATE TABLE IF NOT EXISTS task_queue (
                task_id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL,
                available_at TEXT NOT NULL,
                lease_owner TEXT,
                lease_expires_at TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_task_queue_ready "
            "ON task_queue(status, available_at, created_at)"
        )

    @staticmethod
    def enqueue_on(
        connection: sqlite3.Connection,
        task_id: str,
        idempotency_key: str,
        *,
        max_attempts: int = 3,
        available_at: datetime | None = None,
    ) -> bool:
        """Enqueue within a caller-owned transaction."""
        if not task_id.strip() or not idempotency_key.strip():
            raise ValueError("Task ID and idempotency key must not be empty.")
        if not 1 <= max_attempts <= 10:
            raise ValueError("max_attempts must be between 1 and 10.")
        now = datetime.now(UTC)
        ready_at = available_at or now
        cursor = connection.execute(
            """INSERT OR IGNORE INTO task_queue(
                task_id, idempotency_key, status, attempts, max_attempts,
                available_at, created_at, updated_at
            ) VALUES (?, ?, 'queued', 0, ?, ?, ?, ?)""",
            (
                task_id,
                idempotency_key,
                max_attempts,
                SQLiteTaskQueue._timestamp(ready_at),
                SQLiteTaskQueue._timestamp(now),
                SQLiteTaskQueue._timestamp(now),
            ),
        )
        return cursor.rowcount == 1

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _timestamp(value: datetime) -> str:
        if value.tzinfo is None:
            raise ValueError("Queue timestamps must be timezone-aware.")
        return value.astimezone(UTC).isoformat()

    def enqueue(
        self,
        task_id: str,
        idempotency_key: str,
        *,
        max_attempts: int = 3,
        available_at: datetime | None = None,
    ) -> bool:
        """Insert once; duplicate task IDs or idempotency keys are ignored."""
        with self._connect() as connection:
            return self.enqueue_on(
                connection, task_id, idempotency_key,
                max_attempts=max_attempts, available_at=available_at,
            )

    def claim_next(
        self,
        worker_id: str,
        *,
        lease_seconds: int = 60,
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Atomically claim one ready job, reclaiming expired leases first."""
        if not worker_id.strip():
            raise ValueError("worker_id must not be empty.")
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600.")
        current = now or datetime.now(UTC)
        current_text = self._timestamp(current)
        expiry_text = self._timestamp(current + timedelta(seconds=lease_seconds))

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            expired = connection.execute(
                """SELECT task_id, attempts, max_attempts FROM task_queue
                   WHERE status = 'leased' AND lease_expires_at <= ?""",
                (current_text,),
            ).fetchall()
            for job in expired:
                next_status = "failed" if job["attempts"] >= job["max_attempts"] else "queued"
                connection.execute(
                    """UPDATE task_queue SET status = ?, lease_owner = NULL,
                       lease_expires_at = NULL, available_at = ?, updated_at = ?
                       WHERE task_id = ?""",
                    (next_status, current_text, current_text, job["task_id"]),
                )

            row = connection.execute(
                """SELECT task_id FROM task_queue
                   WHERE status = 'queued' AND available_at <= ?
                   ORDER BY created_at, task_id LIMIT 1""",
                (current_text,),
            ).fetchone()
            if row is None:
                connection.commit()
                return None

            cursor = connection.execute(
                """UPDATE task_queue SET status = 'leased', attempts = attempts + 1,
                   lease_owner = ?, lease_expires_at = ?, updated_at = ?
                   WHERE task_id = ? AND status = 'queued'""",
                (worker_id, expiry_text, current_text, row["task_id"]),
            )
            if cursor.rowcount != 1:
                connection.rollback()
                return None
            claimed = connection.execute(
                "SELECT * FROM task_queue WHERE task_id = ?", (row["task_id"],)
            ).fetchone()
            connection.commit()
            return dict(claimed)

    def renew_lease(
        self,
        task_id: str,
        worker_id: str,
        *,
        lease_seconds: int = 60,
        now: datetime | None = None,
    ) -> bool:
        """Extend an active, unexpired lease only for its current owner."""
        if not worker_id.strip():
            raise ValueError("worker_id must not be empty.")
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600.")
        current = now or datetime.now(UTC)
        current_text = self._timestamp(current)
        expiry_text = self._timestamp(current + timedelta(seconds=lease_seconds))
        with self._connect() as connection:
            cursor = connection.execute(
                """UPDATE task_queue SET lease_expires_at = ?, updated_at = ?
                   WHERE task_id = ? AND status = 'leased'
                     AND lease_owner = ? AND lease_expires_at > ?""",
                (expiry_text, current_text, task_id, worker_id, current_text),
            )
        return cursor.rowcount == 1

    def complete(self, task_id: str, worker_id: str, *, now: datetime | None = None) -> bool:
        """Acknowledge only the active lease owner."""
        current_text = self._timestamp(now or datetime.now(UTC))
        with self._connect() as connection:
            cursor = connection.execute(
                """UPDATE task_queue SET status = 'completed', lease_owner = NULL,
                   lease_expires_at = NULL, updated_at = ?
                   WHERE task_id = ? AND status = 'leased' AND lease_owner = ?
                     AND lease_expires_at > ?""",
                (current_text, task_id, worker_id, current_text),
            )
        return cursor.rowcount == 1

    def fail(
        self,
        task_id: str,
        worker_id: str,
        error: str,
        *,
        retry_delay_seconds: int = 30,
        now: datetime | None = None,
    ) -> bool:
        """Schedule a retry or mark terminal failure, if the lease is owned."""
        if not 0 <= retry_delay_seconds <= 86400:
            raise ValueError("retry_delay_seconds must be between 0 and 86400.")
        current = now or datetime.now(UTC)
        current_text = self._timestamp(current)
        retry_at = self._timestamp(current + timedelta(seconds=retry_delay_seconds))
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT attempts, max_attempts FROM task_queue
                   WHERE task_id = ? AND status = 'leased' AND lease_owner = ?
                     AND lease_expires_at > ?""",
                (task_id, worker_id, current_text),
            ).fetchone()
            if row is None:
                connection.rollback()
                return False
            next_status = "queued" if row["attempts"] < row["max_attempts"] else "failed"
            connection.execute(
                """UPDATE task_queue SET status = ?, available_at = ?,
                   lease_owner = NULL, lease_expires_at = NULL, last_error = ?,
                   updated_at = ? WHERE task_id = ?""",
                (next_status, retry_at, error[:2000], current_text, task_id),
            )
            connection.commit()
            return True

    def list_queued_task_ids(self, *, limit: int = 501, offset: int = 0) -> list[str]:
        """Return queued task IDs in stable order for paginated inspection."""
        if not 1 <= limit <= 501:
            raise ValueError("limit must be between 1 and 501.")
        if offset < 0:
            raise ValueError("offset must not be negative.")
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT task_id FROM task_queue WHERE status = 'queued'
                   ORDER BY created_at, task_id LIMIT ? OFFSET ?""",
                (limit, offset),
            ).fetchall()
        return [row["task_id"] for row in rows]

    def get(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM task_queue WHERE task_id = ?", (task_id,)
            ).fetchone()
        return dict(row) if row else None
