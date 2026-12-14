from __future__ import annotations

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.main import create_app
from app.models import User


def make_client(tmp_path) -> TestClient:
    app = create_app(
        f"sqlite:///{tmp_path / 'boundaries.db'}",
        jwt_secret="test-secret-that-is-longer-than-thirty-two-characters",
    )
    with app.state.session_factory() as db:
        db.add_all(
            [
                User(
                    username="admin",
                    password_hash=hash_password("admin-pass"),
                    role="admin",
                ),
                User(
                    username="dispatcher",
                    password_hash=hash_password("dispatcher-pass"),
                    role="dispatcher",
                ),
                User(
                    username="worker",
                    password_hash=hash_password("worker-pass"),
                    role="worker",
                ),
            ]
        )
        db.commit()
    return TestClient(app)


def headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed(client: TestClient) -> tuple[int, int, int, dict[str, str]]:
    admin = headers(client, "admin", "admin-pass")
    dispatcher = headers(client, "dispatcher", "dispatcher-pass")
    worker = headers(client, "worker", "worker-pass")
    customer_id = client.post(
        "/api/customers", json={"name": "边界测试客户"}, headers=admin
    ).json()["id"]
    site_id = client.post(
        "/api/sites",
        json={"customer_id": customer_id, "name": "北门"},
        headers=dispatcher,
    ).json()["id"]
    plant_id = client.post(
        "/api/plants",
        json={"site_id": site_id, "species": "发财树", "quantity": 1},
        headers=dispatcher,
    ).json()["id"]
    worker_id = client.get("/api/auth/me", headers=worker).json()["id"]
    plan_id = client.post(
        "/api/plans",
        json={
            "species": "发财树",
            "operation": "施肥",
            "cycle_days": 7,
            "effective_from": "2026-12-01",
        },
        headers=dispatcher,
    ).json()["id"]
    assert client.post(
        f"/api/plans/{plan_id}/apply",
        json={
            "plant_id": plant_id,
            "assignee_id": worker_id,
            "start_date": "2026-12-01",
        },
        headers=dispatcher,
    ).status_code == 201
    generated = client.post(
        "/api/tasks/generate",
        json={"target_date": "2026-12-01"},
        headers=dispatcher,
    )
    assert generated.status_code == 200
    task_id = client.get("/api/tasks", headers=worker).json()[0]["id"]
    return customer_id, site_id, task_id, worker


def order_payload(task_id: int) -> dict:
    return {
        "task_id": task_id,
        "work_time": "2026-12-01T09:30:00+08:00",
        "operation": "施肥",
        "dosage": "50g",
        "remark": "",
    }


def test_missing_parents_return_404(tmp_path) -> None:
    client = make_client(tmp_path)
    admin = headers(client, "admin", "admin-pass")
    dispatcher = headers(client, "dispatcher", "dispatcher-pass")
    assert client.post(
        "/api/sites",
        json={"customer_id": 999, "name": "不存在"},
        headers=dispatcher,
    ).status_code == 404
    assert client.post(
        "/api/plants",
        json={"site_id": 999, "species": "绿萝", "quantity": 1},
        headers=dispatcher,
    ).status_code == 404
    assert client.post(
        "/api/plans/999/apply",
        json={"plant_id": 999, "assignee_id": 1, "start_date": "2026-12-01"},
        headers=dispatcher,
    ).status_code == 404
    assert client.post("/api/customers", json={"name": "无令牌"}).status_code == 401
    assert client.post(
        "/api/customers", json={"name": "无权限"}, headers=dispatcher
    ).status_code == 403


def test_task_cannot_submit_twice(tmp_path) -> None:
    client = make_client(tmp_path)
    _, _, task_id, worker = seed(client)
    first = client.post(
        "/api/work-orders", json=order_payload(task_id), headers=worker
    )
    assert first.status_code == 201
    second = client.post(
        "/api/work-orders", json=order_payload(task_id), headers=worker
    )
    assert second.status_code == 409


def test_rejected_acceptance_marks_task_rejected(tmp_path) -> None:
    client = make_client(tmp_path)
    _, _, task_id, worker = seed(client)
    dispatcher = headers(client, "dispatcher", "dispatcher-pass")
    order_id = client.post(
        "/api/work-orders", json=order_payload(task_id), headers=worker
    ).json()["id"]
    accepted = client.post(
        f"/api/work-orders/{order_id}/accept",
        json={"result": "rejected", "comment": "照片缺失"},
        headers=dispatcher,
    )
    assert accepted.status_code == 200
    assert accepted.json()["result"] == "rejected"
    evidence = client.post(
        f"/api/evidence/ACCEPTANCE/{accepted.json()['id']}/verify",
        headers=dispatcher,
    )
    assert evidence.json()["consistent"] is True


def test_unknown_evidence_type_is_rejected(tmp_path) -> None:
    client = make_client(tmp_path)
    admin = headers(client, "admin", "admin-pass")
    assert client.post(
        "/api/evidence/UNKNOWN/1/verify", headers=admin
    ).status_code == 404


def test_task_generation_and_reassignment_are_role_scoped(tmp_path) -> None:
    client = make_client(tmp_path)
    _, _, task_id, worker_a = seed(client)
    admin = headers(client, "admin", "admin-pass")
    worker_b = client.post(
        "/api/users",
        json={
            "username": "worker-b",
            "password": "worker-pass",
            "role": "worker",
        },
        headers=admin,
    ).json()
    dispatcher = headers(client, "dispatcher", "dispatcher-pass")
    reassigned = client.put(
        f"/api/tasks/{task_id}/dispatch",
        json={"assignee_id": worker_b["id"]},
        headers=dispatcher,
    )
    assert reassigned.status_code == 200
    assert client.get("/api/tasks", headers=worker_a).json() == []
    worker_b_headers = headers(client, "worker-b", "worker-pass")
    tasks = client.get("/api/tasks", headers=worker_b_headers).json()
    assert len(tasks) == 1
    assert tasks[0]["id"] == task_id
    assert client.put(
        f"/api/tasks/{task_id}/dispatch",
        json={"assignee_id": worker_b["id"]},
        headers=worker_b_headers,
    ).status_code == 403


def test_user_list_role_filter(tmp_path) -> None:
    client = make_client(tmp_path)
    admin = headers(client, "admin", "admin-pass")
    worker = headers(client, "worker", "worker-pass")

    users = client.get("/api/users?role=worker", headers=admin)
    assert users.status_code == 200
    assert users.json()
    assert all(user["role"] == "worker" for user in users.json())

    assert client.get("/api/users", headers=worker).status_code == 403

