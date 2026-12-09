from dataclasses import FrozenInstanceError

import pytest

from app.orchestration.models import AgentTask, ProviderCapability, TaskStatus
from app.orchestration.providers import DisabledRemoteProvider, ManualProvider
from app.orchestration.registry import build_default_registry


def test_task_requires_approval_by_default() -> None:
    task = AgentTask(objective="Review the ingestion module")
    assert task.status is TaskStatus.AWAITING_APPROVAL


def test_task_cannot_be_submitted_before_approval() -> None:
    task = AgentTask(objective="Review extraction")
    with pytest.raises(ValueError, match="approved"):
        ManualProvider().submit(task)


def test_approval_moves_task_to_pending() -> None:
    task = AgentTask(objective="Review extraction")
    task.approve()
    assert task.status is TaskStatus.PENDING
    assert ManualProvider().submit(task) == task.id


def test_empty_objective_is_rejected() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        AgentTask(objective="  ")


def test_remote_provider_is_disabled_without_external_calls() -> None:
    provider = DisabledRemoteProvider("gemini", ("research",))
    assert provider.capabilities().enabled is False
    with pytest.raises(RuntimeError, match="no external call was made"):
        provider.submit(AgentTask(objective="Research", requires_approval=False))


def test_registry_contains_expected_disabled_providers() -> None:
    registry = build_default_registry()
    assert set(registry) == {"manual", "gemini", "claude", "opencode"}
    assert registry["manual"].capabilities().enabled is True
    assert registry["gemini"].capabilities().enabled is False
    assert registry["claude"].capabilities().enabled is False
    assert registry["opencode"].capabilities().enabled is False


def test_capability_contract_is_immutable() -> None:
    capability = ProviderCapability("manual", ("review",), enabled=True)
    with pytest.raises(FrozenInstanceError):
        capability.enabled = False  # type: ignore[misc]
