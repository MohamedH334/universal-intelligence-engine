"""Local SQLite persistence for uploaded documents and extracted sections."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.ingestion.extract import ExtractionResult


class SQLiteDocumentStore:
    """Persist original upload bytes and extraction metadata in a local SQLite database."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    byte_size INTEGER NOT NULL,
                    extracted_characters INTEGER NOT NULL,
                    complete INTEGER NOT NULL,
                    warnings_json TEXT NOT NULL,
                    coverage_json TEXT NOT NULL DEFAULT '{}',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    original_content BLOB NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS document_sections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    ordinal INTEGER NOT NULL,
                    locator TEXT NOT NULL,
                    text TEXT NOT NULL,
                    UNIQUE(document_id, ordinal)
                );
                CREATE INDEX IF NOT EXISTS idx_document_sections_document
                    ON document_sections(document_id, ordinal);
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(documents)").fetchall()
            }
            if "coverage_json" not in columns:
                connection.execute(
                    "ALTER TABLE documents ADD COLUMN coverage_json TEXT NOT NULL DEFAULT '{}'"
                )
            if "metadata_json" not in columns:
                connection.execute(
                    "ALTER TABLE documents ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}'"
                )

    def save(self, result: ExtractionResult, original_content: bytes) -> str:
        """Save a document and its extracted sections in one transaction."""
        document_id = str(uuid.uuid4())
        created_at = datetime.now(UTC).isoformat()
        digest = hashlib.sha256(original_content).hexdigest()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO documents (
                    id, filename, media_type, sha256, byte_size,
                    extracted_characters, complete, warnings_json,
                    coverage_json, metadata_json, original_content, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    result.filename,
                    result.media_type,
                    digest,
                    len(original_content),
                    result.extracted_characters,
                    int(result.complete),
                    json.dumps(result.warnings, ensure_ascii=False),
                    json.dumps(result.coverage, ensure_ascii=False),
                    json.dumps(result.metadata, ensure_ascii=False),
                    sqlite3.Binary(original_content),
                    created_at,
                ),
            )
            connection.executemany(
                """
                INSERT INTO document_sections (document_id, ordinal, locator, text)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (document_id, ordinal, section.locator, section.text)
                    for ordinal, section in enumerate(result.sections)
                ],
            )
        return document_id

    def get(self, document_id: str) -> dict[str, Any] | None:
        """Return document metadata and ordered extracted sections, not the original bytes."""
        with self._connect() as connection:
            document = connection.execute(
                """
                SELECT id, filename, media_type, sha256, byte_size,
                       extracted_characters, complete, warnings_json,
                       coverage_json, metadata_json, created_at
                FROM documents WHERE id = ?
                """,
                (document_id,),
            ).fetchone()
            if document is None:
                return None
            sections = connection.execute(
                """
                SELECT locator, text FROM document_sections
                WHERE document_id = ? ORDER BY ordinal
                """,
                (document_id,),
            ).fetchall()

        record = dict(document)
        record["complete"] = bool(record["complete"])
        record["warnings"] = json.loads(record.pop("warnings_json"))
        record["coverage"] = json.loads(record.pop("coverage_json"))
        record["metadata"] = json.loads(record.pop("metadata_json"))
        record["sections"] = [dict(section) for section in sections]
        return record
