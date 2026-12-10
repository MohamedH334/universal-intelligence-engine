from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.orchestration.api import create_orchestration_router
from app.orchestration.queue import SQLiteTaskQueue
from app.orchestration.store import SQLiteTaskStore


def make_client(tmp_path) -> TestClient:
    app = FastAPI()
    app.include_router(create_orchestration_router(SQLiteTaskStore(tmp_path / "tasks.sqlite3")))
    return TestClient(app)


def test_provider_list_reports_remote_providers_disabled(tmp_path) -> None:
    client = make_client(tmp_path)

    response = client.get("/orchestration/providers")

    assert response.status_code == 200
    providers = {provider["name"]: provider for provider in response.json()}
    assert providers["manual"]["enabled"] is True
    assert providers["gemini"]["enabled"] is False
    assert providers["claude"]["enabled"] is False
    assert providers["opencode"]["enabled"] is False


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


def test_task_list_returns_created_tasks(tmp_path) -> None:
    client = make_client(tmp_path)
    first = client.post(
        "/orchestration/tasks",
        json={"objective": "First task"},
    ).json()
    second = client.post(
        "/orchestration/tasks",
        json={"objective": "Second task"},
    ).json()

    response = client.get("/orchestration/tasks")

    assert response.status_code == 200
    task_ids = {task["id"] for task in response.json()}
    assert task_ids == {first["id"], second["id"]}


def test_task_list_limit_is_validated(tmp_path) -> None:
    client = make_client(tmp_path)

    assert client.get("/orchestration/tasks?limit=1").status_code == 200
    assert client.get("/orchestration/tasks?limit=0").status_code == 422
    assert client.get("/orchestration/tasks?limit=501").status_code == 422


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
    assert [event["event"] for event in events] == ["task_created", "task_approved_and_queued"]
    queued = SQLiteTaskQueue(tmp_path / "tasks.sqlite3").get(created["id"])
    assert queued is not None
    assert queued["status"] == "queued"
    assert client.post(f"/orchestration/tasks/{created['id']}/approve").status_code == 409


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


def test_worker_readiness_is_read_only_and_reports_blocked_manual_task(tmp_path) -> None:
    client = make_client(tmp_path)
    created = client.post(
        "/orchestration/tasks",
        json={"objective": "Human review"},
    ).json()
    assert client.post(f"/orchestration/tasks/{created['id']}/approve").status_code == 200

    response = client.get("/orchestration/worker/readiness")

    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "inspection_only"
    assert payload["worker_running"] is False
    assert payload["provider_calls_enabled"] is False
    assert payload["eligible_task_ids"] == []
    assert payload["blocked_task_ids"] == [created["id"]]
    queued = SQLiteTaskQueue(tmp_path / "tasks.sqlite3").get(created["id"])
    assert queued["status"] == "queued"


def test_worker_readiness_validates_pagination_parameters(tmp_path) -> None:
    client = make_client(tmp_path)

    assert client.get("/orchestration/worker/readiness?limit=1&offset=0").status_code == 200
    assert client.get("/orchestration/worker/readiness?limit=0").status_code == 422
    assert client.get("/orchestration/worker/readiness?limit=501").status_code == 422
    assert client.get("/orchestration/worker/readiness?offset=-1").status_code == 422
