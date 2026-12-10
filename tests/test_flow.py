from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from app.models import User
from app.auth import hash_password


def make_client(tmp_path) -> TestClient:
    app = create_app(
        f"sqlite:///{tmp_path / 'test.db'}",
        jwt_secret="test-secret-that-is-longer-than-thirty-two-characters",
        enable_test_routes=True,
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


def login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_end_to_end_flow_and_tamper_detection(tmp_path) -> None:
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    dispatcher = login(client, "dispatcher", "dispatcher-pass")
    worker = login(client, "worker", "worker-pass")

    assert client.get("/api/health").json() == {"status": "ok"}
    customer = client.post(
        "/api/customers", json={"name": "测试客户"}, headers=admin
    )
    assert customer.status_code == 201

    site = client.post(
        "/api/sites",
        json={"customer_id": customer.json()["id"], "name": "前台"},
        headers=dispatcher,
    )
    assert site.status_code == 201

    plant = client.post(
        "/api/plants",
        json={"site_id": site.json()["id"], "species": "绿萝", "quantity": 3},
        headers=dispatcher,
    )
    assert plant.status_code == 201

    worker_id = client.get("/api/auth/me", headers=worker).json()["id"]
    plan = client.post(
        "/api/plans",
        json={
            "species": "绿萝",
            "operation": "浇水",
            "cycle_days": 7,
            "standard": "土壤湿润但不积水",
            "effective_from": "2026-11-30",
        },
        headers=dispatcher,
    )
    assert plan.status_code == 201
    applied = client.post(
        f"/api/plans/{plan.json()['id']}/apply",
        json={
            "plant_id": plant.json()["id"],
            "assignee_id": worker_id,
            "start_date": "2026-11-30",
        },
        headers=dispatcher,
    )
    assert applied.status_code == 201
    first_generation = client.post(
        "/api/tasks/generate",
        json={"target_date": "2026-11-30"},
        headers=dispatcher,
    )
    assert first_generation.status_code == 200
    assert first_generation.json()["created"] == 1
    second_generation = client.post(
        "/api/tasks/generate",
        json={"target_date": "2026-11-30"},
        headers=dispatcher,
    )
    assert second_generation.status_code == 200
    assert second_generation.json()["created"] == 0
    tasks = client.get("/api/tasks", headers=worker).json()
    assert len(tasks) == 1
    assert tasks[0]["operation"] == "浇水"
    task_id = tasks[0]["id"]

    order = client.post(
        "/api/work-orders",
        json={
            "task_id": task_id,
            "worker_id": 7,
            "work_time": "2026-11-30T10:00:00+08:00",
            "operation": "浇水",
            "dosage": "2L",
            "remark": "叶片状态正常",
        },
        headers=worker,
    )
    assert order.status_code == 201
    order_id = order.json()["id"]

    accepted = client.post(
        f"/api/work-orders/{order_id}/accept",
        json={"result": "passed", "comment": "验收通过"},
        headers=dispatcher,
    )
    assert accepted.status_code == 200

    verify = client.post(
        f"/api/evidence/WORK_ORDER/{order_id}/verify", headers=admin
    )
    assert verify.status_code == 200
    assert verify.json()["consistent"] is True

    tampered = client.put(
        f"/api/_test/work-orders/{order_id}/remark",
        params={"remark": "已篡改"},
        headers=admin,
    )
    assert tampered.status_code == 200
    verify_after = client.post(
        f"/api/evidence/WORK_ORDER/{order_id}/verify", headers=admin
    )
    assert verify_after.status_code == 200
    assert verify_after.json()["consistent"] is False
    assert verify_after.json()["expected_hash"] != verify_after.json()["actual_hash"]

