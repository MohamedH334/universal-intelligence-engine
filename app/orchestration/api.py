"""Human-approved task management endpoints; no background provider execution."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.orchestration.models import AgentTask
from app.orchestration.queue import SQLiteTaskQueue
from app.orchestration.registry import build_default_registry
from app.orchestration.store import SQLiteTaskStore
from app.orchestration.worker import inspect_worker_readiness


class CreateTaskRequest(BaseModel):
    objective: str = Field(min_length=1, max_length=10_000)
    task_type: str = Field(default="research", min_length=1, max_length=100)
    constraints: list[str] = Field(default_factory=list, max_length=50)
    provider: str = Field(default="manual", min_length=1, max_length=50)


def create_orchestration_router(store: SQLiteTaskStore) -> APIRouter:
    """Create task routes around an injected development store."""
    router = APIRouter(prefix="/orchestration", tags=["orchestration"])
    registry = build_default_registry()
    queue = SQLiteTaskQueue(store.database_path)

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

    @router.get("/worker/readiness")
    def worker_readiness(
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict[str, object]:
        """Report one page of readiness without claiming or dispatching work."""
        readiness = inspect_worker_readiness(
            queue, store, registry, limit=limit, offset=offset
        )
        return {
            "mode": "inspection_only",
            "worker_running": False,
            "provider_calls_enabled": False,
            "limit": limit,
            "offset": offset,
            "has_more": readiness.has_more,
            "eligible_task_ids": list(readiness.eligible_task_ids),
            "blocked_task_ids": list(readiness.blocked_task_ids),
        }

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
        try:
            task = store.approve_and_enqueue(task_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        # Approval enqueues the task atomically; no provider is called here.
        return task

    @router.get("/tasks/{task_id}/audit")
    def get_task_audit(task_id: str) -> list[dict[str, object]]:
        if store.get(task_id) is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        return store.audit_events(task_id)

    return router
