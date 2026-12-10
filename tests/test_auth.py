from __future__ import annotations

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.auth import TokenCodec, hash_password, verify_password
from app.main import create_app
from app.models import User


SECRET = "test-secret-that-is-longer-than-thirty-two-characters"


def make_client(tmp_path) -> TestClient:
    app = create_app(
        f"sqlite:///{tmp_path / 'auth.db'}",
        jwt_secret=SECRET,
    )
    with app.state.session_factory() as db:
        db.add(
            User(
                username="admin",
                password_hash=hash_password("admin-pass"),
                role="admin",
            )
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


def test_password_hash_is_salted_and_verifiable() -> None:
    first = hash_password("same-password")
    second = hash_password("same-password")
    assert first != second
    assert verify_password("same-password", first)
    assert not verify_password("wrong-password", first)
    assert not verify_password("same-password", "invalid")


def test_token_rejects_tampering_and_expiry() -> None:
    codec = TokenCodec(SECRET)
    token = codec.issue(7, now=1_000)
    assert codec.decode(token, now=1_001)["sub"] == "7"
    with pytest.raises(HTTPException) as tampered:
        codec.decode(token[:-1] + ("A" if token[-1] != "A" else "B"), now=1_001)
    assert tampered.value.status_code == 401
    with pytest.raises(HTTPException) as expired:
        codec.decode(token, now=1_000 + 30 * 60)
    assert expired.value.status_code == 401


def test_login_rejects_wrong_password_and_missing_token(tmp_path) -> None:
    client = make_client(tmp_path)
    assert client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "wrong-pass"},
    ).status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_customer_cannot_see_another_customer_data(tmp_path) -> None:
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    customer_a = client.post(
        "/api/customers", json={"name": "客户 A"}, headers=admin
    ).json()["id"]
    customer_b = client.post(
        "/api/customers", json={"name": "客户 B"}, headers=admin
    ).json()["id"]
    for username, customer_id in (("client-a", customer_a), ("client-b", customer_b)):
        response = client.post(
            "/api/users",
            json={
                "username": username,
                "password": "client-pass",
                "role": "customer",
                "customer_id": customer_id,
            },
            headers=admin,
        )
        assert response.status_code == 201

    worker = client.post(
        "/api/users",
        json={
            "username": "worker",
            "password": "worker-pass",
            "role": "worker",
        },
        headers=admin,
    ).json()
    dispatcher = client.post(
        "/api/users",
        json={
            "username": "dispatcher",
            "password": "dispatcher-pass",
            "role": "dispatcher",
        },
        headers=admin,
    ).json()
    dispatcher_headers = login(client, "dispatcher", "dispatcher-pass")
    worker_headers = login(client, "worker", "worker-pass")
    site_a = client.post(
        "/api/sites",
        json={"customer_id": customer_a, "name": "A 点位"},
        headers=dispatcher_headers,
    ).json()["id"]
    site_b = client.post(
        "/api/sites",
        json={"customer_id": customer_b, "name": "B 点位"},
        headers=dispatcher_headers,
    ).json()["id"]
    plant_a = client.post(
        "/api/plants",
        json={"site_id": site_a, "species": "绿萝", "quantity": 1},
        headers=dispatcher_headers,
    ).json()["id"]
    plant_b = client.post(
        "/api/plants",
        json={"site_id": site_b, "species": "发财树", "quantity": 1},
        headers=dispatcher_headers,
    ).json()["id"]
    plan_a = client.post(
        "/api/plans",
        json={
            "species": "绿萝",
            "operation": "浇水",
            "cycle_days": 7,
            "effective_from": "2026-12-02",
        },
        headers=dispatcher_headers,
    ).json()["id"]
    plan_b = client.post(
        "/api/plans",
        json={
            "species": "发财树",
            "operation": "浇水",
            "cycle_days": 7,
            "effective_from": "2026-12-02",
        },
        headers=dispatcher_headers,
    ).json()["id"]
    for plan_id, plant_id in ((plan_a, plant_a), (plan_b, plant_b)):
        assert client.post(
            f"/api/plans/{plan_id}/apply",
            json={
                "plant_id": plant_id,
                "assignee_id": worker["id"],
                "start_date": "2026-12-02",
            },
            headers=dispatcher_headers,
        ).status_code == 201
    generated = client.post(
        "/api/tasks/generate",
        json={"target_date": "2026-12-02"},
        headers=dispatcher_headers,
    )
    assert generated.status_code == 200
    task_ids = [
        task["id"] for task in client.get("/api/tasks", headers=worker_headers).json()
    ]
    assert len(task_ids) == 2
    task_a, task_b = task_ids
    order_a = client.post(
        "/api/work-orders",
        json={
            "task_id": task_a,
            "work_time": "2026-12-02T09:00:00+08:00",
            "operation": "浇水",
            "dosage": "1L",
        },
        headers=worker_headers,
    ).json()["id"]
    order_b = client.post(
        "/api/work-orders",
        json={
            "task_id": task_b,
            "work_time": "2026-12-02T10:00:00+08:00",
            "operation": "浇水",
            "dosage": "1L",
        },
        headers=worker_headers,
    ).json()["id"]

    client_a = login(client, "client-a", "client-pass")
    assert client.get(
        f"/api/evidence/WORK_ORDER/{order_a}", headers=client_a
    ).status_code == 200
    assert client.get(
        f"/api/evidence/WORK_ORDER/{order_b}", headers=client_a
    ).status_code == 403
    assert client.post(
        "/api/work-orders",
        json={
            "task_id": task_b,
            "work_time": "2026-12-02T11:00:00+08:00",
            "operation": "浇水",
            "dosage": "1L",
        },
        headers=client_a,
    ).status_code == 403
    assert dispatcher["role"] == "dispatcher"


def test_worker_cannot_submit_someone_elses_task(tmp_path) -> None:
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    customer_id = client.post(
        "/api/customers", json={"name": "客户"}, headers=admin
    ).json()["id"]
    for username in ("worker-a", "worker-b"):
        assert client.post(
            "/api/users",
            json={
                "username": username,
                "password": "worker-pass",
                "role": "worker",
            },
            headers=admin,
        ).status_code == 201
    dispatcher = client.post(
        "/api/users",
        json={
            "username": "dispatcher",
            "password": "dispatcher-pass",
            "role": "dispatcher",
        },
        headers=admin,
    ).json()
    dispatcher_headers = login(client, "dispatcher", "dispatcher-pass")
    worker_a = client.post(
        "/api/auth/login",
        json={"username": "worker-a", "password": "worker-pass"},
    ).json()["user"]
    worker_b_headers = login(client, "worker-b", "worker-pass")
    site_id = client.post(
        "/api/sites",
        json={"customer_id": customer_id, "name": "点位"},
        headers=dispatcher_headers,
    ).json()["id"]
    plant_id = client.post(
        "/api/plants",
        json={"site_id": site_id, "species": "绿萝", "quantity": 1},
        headers=dispatcher_headers,
    ).json()["id"]
    plan_id = client.post(
        "/api/plans",
        json={
            "species": "绿萝",
            "operation": "浇水",
            "cycle_days": 7,
            "effective_from": "2026-12-03",
        },
        headers=dispatcher_headers,
    ).json()["id"]
    assert client.post(
        f"/api/plans/{plan_id}/apply",
        json={
            "plant_id": plant_id,
            "assignee_id": worker_a["id"],
            "start_date": "2026-12-03",
        },
        headers=dispatcher_headers,
    ).status_code == 201
    assert client.post(
        "/api/tasks/generate",
        json={"target_date": "2026-12-03"},
        headers=dispatcher_headers,
    ).status_code == 200
    worker_a_headers = login(client, "worker-a", "worker-pass")
    task_id = client.get("/api/tasks", headers=worker_a_headers).json()[0]["id"]
    assert client.post(
        "/api/work-orders",
        json={
            "task_id": task_id,
            "work_time": "2026-12-03T09:00:00+08:00",
            "operation": "浇水",
            "dosage": "1L",
        },
        headers=worker_b_headers,
    ).status_code == 403
    assert dispatcher["role"] == "dispatcher"
