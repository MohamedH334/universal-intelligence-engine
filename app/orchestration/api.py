"""Human-approved task management endpoints; no background provider execution."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.orchestration.models import AgentTask
from app.orchestration.registry import build_default_registry
from app.orchestration.store import SQLiteTaskStore


class CreateTaskRequest(BaseModel):
    objective: str = Field(min_length=1, max_length=10_000)
    task_type: str = Field(default="research", min_length=1, max_length=100)
    constraints: list[str] = Field(default_factory=list, max_length=50)
    provider: str = Field(default="manual", min_length=1, max_length=50)


def create_orchestration_router(store: SQLiteTaskStore) -> APIRouter:
    """Create task routes around an injected development store."""
    router = APIRouter(prefix="/orchestration", tags=["orchestration"])
    registry = build_default_registry()

    @router.get("/providers")
    def list_providers() -> list[dict[str, object]]:
        """Expose provider availability without revealing credentials or secrets."""
        return [
            {
                "name": provider.name,
                "enabled": capability.enabled,
                "task_types": list(capability.task_types),
            }
            for provider in registry.values()
            for capability in [provider.capabilities()]
        ]

    @router.post("/tasks", status_code=201)
    def create_task(request: CreateTaskRequest) -> AgentTask:
        if request.provider not in registry:
            raise HTTPException(status_code=422, detail="Unknown provider.")
        capability = registry[request.provider].capabilities()
        if request.task_type not in capability.task_types:
            raise HTTPException(status_code=422, detail="Provider does not support this task type.")
        task = AgentTask(
            objective=request.objective,
            task_type=request.task_type,
            constraints=request.constraints,
            assigned_provider=request.provider,
            requires_approval=True,
        )
        store.save(task, event="task_created")
        return task

    @router.get("/tasks")
    def list_tasks(
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> list[AgentTask]:
        return store.list_tasks(limit=limit)

    @router.get("/tasks/{task_id}")
    def get_task(task_id: str) -> AgentTask:
        task = store.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        return task

    @router.post("/tasks/{task_id}/approve")
    def approve_task(task_id: str) -> AgentTask:
        task = store.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        try:
            task.approve()
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        store.save(task, event="task_approved")
        # Approval only changes task state. It deliberately does not call a provider.
        return task

    @router.get("/tasks/{task_id}/audit")
    def get_task_audit(task_id: str) -> list[dict[str, object]]:
        if store.get(task_id) is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        return store.audit_events(task_id)

    return router
