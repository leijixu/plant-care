from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.main import create_app
from app.models import Customer, MaintenanceTask, Plant, Site, User


SECRET = "test-secret-that-is-longer-than-thirty-two-characters"


def seed(tmp_path: Path) -> tuple[TestClient, object, int, int]:
    app = create_app(
        f"sqlite:///{tmp_path / 'statistics.db'}",
        jwt_secret=SECRET,
        upload_dir=tmp_path / "uploads",
    )
    with app.state.session_factory() as db:
        admin = User(
            username="admin",
            password_hash=hash_password("admin-pass"),
            role="admin",
        )
        db.add(admin)
        db.flush()
        customer_a = Customer(name="统计客户A")
        customer_b = Customer(name="统计客户B")
        db.add_all([customer_a, customer_b])
        db.flush()
        db.add_all(
            [
                User(
                    username="customer-a",
                    password_hash=hash_password("customer-pass"),
                    role="customer",
                    customer_id=customer_a.id,
                ),
                User(
                    username="customer-b",
                    password_hash=hash_password("customer-pass"),
                    role="customer",
                    customer_id=customer_b.id,
                ),
            ]
        )
        site_a = Site(customer_id=customer_a.id, name="统计点位A", assignee_id=admin.id)
        site_b = Site(customer_id=customer_b.id, name="统计点位B", assignee_id=admin.id)
        db.add_all([site_a, site_b])
        db.flush()
        plant_a_alive = Plant(
            site_id=site_a.id, species="绿萝", quantity=3, status="alive"
        )
        plant_a_dead = Plant(
            site_id=site_a.id, species="绿萝", quantity=2, status="dead"
        )
        plant_b_alive = Plant(
            site_id=site_b.id, species="发财树", quantity=4, status="alive"
        )
        db.add_all([plant_a_alive, plant_a_dead, plant_b_alive])
        db.flush()
        db.add_all(
            [
                MaintenanceTask(
                    plant_id=plant_a_alive.id,
                    plan_date=date.today(),
                    assignee_id=admin.id,
                    operation="浇水",
                    status="completed",
                ),
                MaintenanceTask(
                    plant_id=plant_a_dead.id,
                    plan_date=date.today(),
                    assignee_id=admin.id,
                    operation="浇水",
                    status="pending",
                ),
                MaintenanceTask(
                    plant_id=plant_b_alive.id,
                    plan_date=date.today(),
                    assignee_id=admin.id,
                    operation="浇水",
                    status="completed",
                ),
            ]
        )
        db.commit()
        dead_plant_id = plant_a_dead.id
    return TestClient(app), app, dead_plant_id, customer_a.id


def login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_statistics_summary_and_customer_scope(tmp_path: Path) -> None:
    client, _, _, _ = seed(tmp_path)
    admin = login(client, "admin", "admin-pass")
    customer_a = login(client, "customer-a", "customer-pass")
    customer_b = login(client, "customer-b", "customer-pass")

    all_stats = client.get("/api/statistics/summary", headers=admin)
    assert all_stats.status_code == 200, all_stats.text
    assert all_stats.json() == {
        "customer_count": 2,
        "site_count": 2,
        "task_completion_rate": 66.67,
        "plant_survival_rate": 77.78,
        "task_total": 3,
        "task_completed": 2,
        "plant_total": 9,
        "plant_alive": 7,
    }

    stats_a = client.get("/api/statistics/summary", headers=customer_a)
    assert stats_a.status_code == 200
    assert stats_a.json()["customer_count"] == 1
    assert stats_a.json()["site_count"] == 1
    assert stats_a.json()["task_total"] == 2
    assert stats_a.json()["task_completed"] == 1
    assert stats_a.json()["plant_total"] == 5
    assert stats_a.json()["plant_alive"] == 3
    assert stats_a.json()["task_completion_rate"] == 50.0
    assert stats_a.json()["plant_survival_rate"] == 60.0

    stats_b = client.get("/api/statistics/summary", headers=customer_b)
    assert stats_b.status_code == 200
    assert stats_b.json()["customer_count"] == 1
    assert stats_b.json()["site_count"] == 1
    assert stats_b.json()["task_completion_rate"] == 100.0
    assert stats_b.json()["plant_survival_rate"] == 100.0


def test_plant_status_update_changes_survival_rate(tmp_path: Path) -> None:
    client, _, dead_plant_id, _ = seed(tmp_path)
    admin = login(client, "admin", "admin-pass")
    customer = login(client, "customer-a", "customer-pass")

    forbidden = client.put(
        f"/api/plants/{dead_plant_id}/status",
        json={"status": "alive"},
        headers=customer,
    )
    assert forbidden.status_code == 403

    updated = client.put(
        f"/api/plants/{dead_plant_id}/status",
        json={"status": "alive"},
        headers=admin,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "alive"

    stats = client.get("/api/statistics/summary", headers=admin).json()
    assert stats["plant_total"] == 9
    assert stats["plant_alive"] == 9
    assert stats["plant_survival_rate"] == 100.0
