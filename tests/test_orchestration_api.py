from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.orchestration.api import create_orchestration_router
from app.orchestration.store import SQLiteTaskStore


def make_client(tmp_path) -> TestClient:
    app = FastAPI()
    app.include_router(create_orchestration_router(SQLiteTaskStore(tmp_path / "tasks.sqlite3")))
    return TestClient(app)


def test_create_task_requires_approval_and_persists_it(tmp_path) -> None:
    client = make_client(tmp_path)
    response = client.post(
        "/orchestration/tasks",
        json={"objective": "Review book extraction", "task_type": "review"},
    )

    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "awaiting_approval"
    assert task["assigned_provider"] == "manual"
    assert client.get(f"/orchestration/tasks/{task['id']}").json()["id"] == task["id"]


def test_approval_changes_state_and_records_audit_without_execution(tmp_path) -> None:
    client = make_client(tmp_path)
    created = client.post(
        "/orchestration/tasks",
        json={"objective": "Research a topic", "provider": "gemini"},
    ).json()

    approved = client.post(f"/orchestration/tasks/{created['id']}/approve")

    assert approved.status_code == 200
    assert approved.json()["status"] == "pending"
    assert approved.json()["assigned_provider"] == "gemini"
    events = client.get(f"/orchestration/tasks/{created['id']}/audit").json()
    assert [event["event"] for event in events] == ["task_created", "task_approved"]


def test_unknown_provider_is_rejected(tmp_path) -> None:
    client = make_client(tmp_path)
    response = client.post(
        "/orchestration/tasks",
        json={"objective": "Research", "provider": "unknown"},
    )
    assert response.status_code == 422


def test_missing_task_returns_not_found(tmp_path) -> None:
    client = make_client(tmp_path)
    assert client.get("/orchestration/tasks/not-real").status_code == 404
    assert client.post("/orchestration/tasks/not-real/approve").status_code == 404
