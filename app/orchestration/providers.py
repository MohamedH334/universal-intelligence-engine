"""Provider interfaces and safe offline provider stubs."""

from typing import Protocol

from app.orchestration.models import AgentTask, ProviderCapability


class AgentProvider(Protocol):
    name: str

    def capabilities(self) -> ProviderCapability: ...

    def submit(self, task: AgentTask) -> str:
        """Submit a task and return a provider-side reference."""

    def collect(self, reference: str) -> str:
        """Collect a completed provider result."""


class ManualProvider:
    """Offline provider; it never sends data to an external service."""

    name = "manual"

    def capabilities(self) -> ProviderCapability:
        return ProviderCapability(
            name=self.name,
            task_types=("research", "review", "implementation"),
            enabled=True,
        )

    def submit(self, task: AgentTask) -> str:
        if task.status.value != "pending":
            raise ValueError("Task must be approved and pending before submission.")
        return task.id

    def collect(self, reference: str) -> str:
        raise NotImplementedError("Manual tasks are completed by a human reviewer.")


class DisabledRemoteProvider:
    """Placeholder for remote vendors; disabled until explicitly configured."""

    def __init__(self, name: str, task_types: tuple[str, ...]) -> None:
        self.name = name
        self._task_types = task_types

    def capabilities(self) -> ProviderCapability:
        return ProviderCapability(self.name, self._task_types, enabled=False)

    def submit(self, task: AgentTask) -> str:
        raise RuntimeError(f"Provider '{self.name}' is disabled; no external call was made.")

    def collect(self, reference: str) -> str:
        raise RuntimeError(f"Provider '{self.name}' is disabled.")
