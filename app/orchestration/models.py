"""Task contracts for the AI agent orchestrator."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4


class TaskStatus(StrEnum):
    PENDING = "pending"
    AWAITING_APPROVAL = "awaiting_approval"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(slots=True)
class AgentTask:
    objective: str
    task_type: str = "research"
    constraints: list[str] = field(default_factory=list)
    assigned_provider: str = "manual"
    requires_approval: bool = True
    id: str = field(default_factory=lambda: str(uuid4()))
    status: TaskStatus = TaskStatus.PENDING
    result: str | None = None
    error: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if not self.objective.strip():
            raise ValueError("Task objective must not be empty.")
        if not self.task_type.strip() or not self.assigned_provider.strip():
            raise ValueError("Task type and provider must not be empty.")
        if self.requires_approval:
            self.status = TaskStatus.AWAITING_APPROVAL

    def approve(self) -> None:
        if self.status is not TaskStatus.AWAITING_APPROVAL:
            raise ValueError("Only tasks awaiting approval can be approved.")
        self.status = TaskStatus.PENDING
        self.updated_at = datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class ProviderCapability:
    name: str
    task_types: tuple[str, ...]
    enabled: bool = False
