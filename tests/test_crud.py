from __future__ import annotations

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.main import create_app
from app.models import User


def make_client(tmp_path) -> TestClient:
    app = create_app(
        f"sqlite:///{tmp_path / 'crud.db'}",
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
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_customer_site_plant_update_and_delete_guards(tmp_path) -> None:
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    worker = login(client, "worker", "worker-pass")

    customer = client.post(
        "/api/customers", json={"name": "甲客户"}, headers=admin
    ).json()
    other = client.post(
        "/api/customers", json={"name": "乙客户"}, headers=admin
    ).json()

    renamed = client.put(
        f"/api/customers/{customer['id']}",
        json={"name": "甲客户改名"},
        headers=admin,
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "甲客户改名"
    duplicate = client.put(
        f"/api/customers/{customer['id']}",
        json={"name": other["name"]},
        headers=admin,
    )
    assert duplicate.status_code == 409

    site = client.post(
        "/api/sites",
        json={"customer_id": customer["id"], "name": "前台"},
        headers=admin,
    ).json()
    blocked = client.delete(f"/api/customers/{customer['id']}", headers=admin)
    assert blocked.status_code == 409

    updated_site = client.put(
        f"/api/sites/{site['id']}",
        json={"customer_id": other["id"], "name": "大堂", "assignee_id": 1},
        headers=admin,
    )
    assert updated_site.status_code == 200
    assert updated_site.json()["customer_id"] == other["id"]

    plant = client.post(
        "/api/plants",
        json={
            "site_id": site["id"],
            "species": "绿萝",
            "quantity": 2,
            "entry_date": "2026-12-01",
            "position": "前台靠窗",
        },
        headers=admin,
    ).json()
    assert plant["entry_date"] == "2026-12-01"
    assert plant["position"] == "前台靠窗"
    assert client.delete(f"/api/sites/{site['id']}", headers=admin).status_code == 409

    updated_plant = client.put(
        f"/api/plants/{plant['id']}",
        json={
            "site_id": site["id"],
            "species": "龟背竹",
            "quantity": 5,
            "status": "dead",
            "entry_date": "2026-12-10",
            "position": "3F 走廊",
        },
        headers=admin,
    )
    assert updated_plant.status_code == 200
    assert updated_plant.json()["species"] == "龟背竹"
    assert updated_plant.json()["quantity"] == 5
    assert updated_plant.json()["position"] == "3F 走廊"
    assert updated_plant.json()["entry_date"] == "2026-12-10"

    assert client.delete(f"/api/plants/{plant['id']}", headers=worker).status_code == 403
    assert client.delete(f"/api/plants/{plant['id']}", headers=admin).status_code == 204
    assert client.delete(f"/api/sites/{site['id']}", headers=admin).status_code == 204
    assert client.delete(f"/api/customers/{customer['id']}", headers=admin).status_code == 204


def test_plan_update_and_delete_rules(tmp_path) -> None:
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    worker = login(client, "worker", "worker-pass")
    worker_id = client.get("/api/auth/me", headers=worker).json()["id"]

    customer = client.post(
        "/api/customers", json={"name": "丙客户"}, headers=admin
    ).json()
    site = client.post(
        "/api/sites",
        json={"customer_id": customer["id"], "name": "走廊"},
        headers=admin,
    ).json()
    plant = client.post(
        "/api/plants",
        json={"site_id": site["id"], "species": "绿萝", "quantity": 1},
        headers=admin,
    ).json()
    plan = client.post(
        "/api/plans",
        json={
            "species": "绿萝",
            "operation": "浇水",
            "cycle_days": 7,
            "effective_from": "2026-12-16",
        },
        headers=admin,
    ).json()

    updated = client.put(
        f"/api/plans/{plan['id']}",
        json={
            "species": "绿萝",
            "operation": "浇水",
            "cycle_days": 10,
            "effective_from": "2026-12-16",
            "active": False,
        },
        headers=admin,
    )
    assert updated.status_code == 200
    assert updated.json()["cycle_days"] == 10
    assert updated.json()["active"] is False

    applied = client.post(
        f"/api/plans/{plan['id']}/apply",
        json={
            "plant_id": plant["id"],
            "assignee_id": worker_id,
            "start_date": "2026-12-16",
        },
        headers=admin,
    )
    assert applied.status_code == 201, applied.text
    assert client.delete(f"/api/plans/{plan['id']}", headers=admin).status_code == 204
    remaining = client.get("/api/plans", headers=admin).json()
    assert all(item["id"] != plan["id"] for item in remaining)


def test_plan_list_returns_standard_for_edit_round_trip(tmp_path) -> None:
    """编辑页从列表回显后原样 PUT，作业标准不能被清空。"""
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")

    created = client.post(
        "/api/plans",
        json={
            "species": "绿萝",
            "operation": "浇水",
            "cycle_days": 7,
            "effective_from": "2026-01-01",
            "standard": "土壤湿润但不积水",
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text

    listed = client.get("/api/plans", headers=admin).json()[0]
    assert listed["standard"] == "土壤湿润但不积水"

    payload = {key: listed[key] for key in (
        "species", "operation", "cycle_days", "effective_from", "standard", "active"
    )}
    payload["cycle_days"] = 5
    updated = client.put(f"/api/plans/{listed['id']}", json=payload, headers=admin)
    assert updated.status_code == 200, updated.text
    assert client.get("/api/plans", headers=admin).json()[0]["standard"] == "土壤湿润但不积水"
