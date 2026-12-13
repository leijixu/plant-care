from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.main import create_app
from app.models import (
    Customer,
    MaintenanceTask,
    Plant,
    PlantTransfer,
    Settlement,
    Site,
    User,
)


SECRET = "test-secret-that-is-longer-than-thirty-two-characters"


def make_client(tmp_path: Path):
    app = create_app(
        f"sqlite:///{tmp_path / 'transfer.db'}",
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
        customer_a = Customer(name="流转客户A")
        customer_b = Customer(name="流转客户B")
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
        site_a1 = Site(customer_id=customer_a.id, name="A点位1", assignee_id=admin.id)
        site_a2 = Site(customer_id=customer_a.id, name="A点位2", assignee_id=admin.id)
        site_b1 = Site(customer_id=customer_b.id, name="B点位1", assignee_id=admin.id)
        db.add_all([site_a1, site_a2, site_b1])
        db.flush()
        plant_a = Plant(
            site_id=site_a1.id, species="绿萝", quantity=5, status="alive"
        )
        plant_b = Plant(
            site_id=site_b1.id, species="发财树", quantity=2, status="alive"
        )
        db.add_all([plant_a, plant_b])
        db.flush()
        today = date.today()
        db.add_all(
            [
                MaintenanceTask(
                    plant_id=plant_a.id,
                    plan_date=today,
                    assignee_id=admin.id,
                    operation="浇水",
                    status="completed",
                ),
                MaintenanceTask(
                    plant_id=plant_a.id,
                    plan_date=today - timedelta(days=1),
                    assignee_id=admin.id,
                    operation="浇水",
                    status="pending",
                ),
                MaintenanceTask(
                    plant_id=plant_b.id,
                    plan_date=today,
                    assignee_id=admin.id,
                    operation="浇水",
                    status="completed",
                ),
            ]
        )
        db.commit()
        ids = {
            "customer_a": customer_a.id,
            "customer_b": customer_b.id,
            "site_a1": site_a1.id,
            "site_a2": site_a2.id,
            "site_b1": site_b1.id,
            "plant_a": plant_a.id,
            "plant_b": plant_b.id,
        }
    return TestClient(app), app, ids


def login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_transfer_scope_evidence_and_exit(tmp_path: Path) -> None:
    client, app, ids = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    customer_a = login(client, "customer-a", "customer-pass")
    customer_b = login(client, "customer-b", "customer-pass")

    forbidden = client.post(
        "/api/transfers",
        json={
            "plant_id": ids["plant_a"],
            "to_site_id": ids["site_a2"],
            "transfer_type": "move",
            "quantity": 5,
        },
        headers=customer_a,
    )
    assert forbidden.status_code == 403

    cross_customer = client.post(
        "/api/transfers",
        json={
            "plant_id": ids["plant_a"],
            "to_site_id": ids["site_b1"],
            "transfer_type": "move",
            "quantity": 5,
        },
        headers=admin,
    )
    assert cross_customer.status_code == 409

    moved = client.post(
        "/api/transfers",
        json={
            "plant_id": ids["plant_a"],
            "to_site_id": ids["site_a2"],
            "transfer_type": "move",
            "quantity": 5,
            "reason": "调整点位",
        },
        headers=admin,
    )
    assert moved.status_code == 201, moved.text
    transfer_id = moved.json()["id"]
    assert moved.json()["from_site_id"] == ids["site_a1"]
    assert moved.json()["to_site_id"] == ids["site_a2"]

    customer_list = client.get("/api/transfers", headers=customer_a)
    assert customer_list.status_code == 200
    assert [item["id"] for item in customer_list.json()] == [transfer_id]
    assert client.get("/api/transfers", headers=customer_b).json() == []

    verify = client.post(
        f"/api/evidence/TRANSFER/{transfer_id}/verify", headers=customer_a
    )
    assert verify.status_code == 200
    assert verify.json()["consistent"] is True
    assert (
        client.post(
            f"/api/evidence/TRANSFER/{transfer_id}/verify", headers=customer_b
        ).status_code
        == 403
    )

    with app.state.session_factory() as db:
        record = db.get(PlantTransfer, transfer_id)
        record.reason = "篡改后的原因"
        db.commit()
    tampered = client.post(
        f"/api/evidence/TRANSFER/{transfer_id}/verify", headers=admin
    )
    assert tampered.json()["consistent"] is False

    exited = client.post(
        "/api/transfers",
        json={
            "plant_id": ids["plant_a"],
            "transfer_type": "exit",
            "quantity": 5,
            "reason": "退场",
        },
        headers=admin,
    )
    assert exited.status_code == 201, exited.text
    plants = client.get("/api/plants", headers=admin).json()
    plant_a = next(plant for plant in plants if plant["id"] == ids["plant_a"])
    assert plant_a["status"] == "removed"


def test_settlement_scope_confirm_and_tamper(tmp_path: Path) -> None:
    client, app, ids = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    customer_a = login(client, "customer-a", "customer-pass")
    customer_b = login(client, "customer-b", "customer-pass")
    period_start = (date.today() - timedelta(days=7)).isoformat()
    period_end = date.today().isoformat()

    created = client.post(
        "/api/settlements",
        json={
            "customer_id": ids["customer_a"],
            "period_start": period_start,
            "period_end": period_end,
            "amount": 100.50,
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    settlement_id = created.json()["id"]
    assert created.json()["task_count"] == 2
    assert created.json()["status"] == "draft"

    duplicate = client.post(
        "/api/settlements",
        json={
            "customer_id": ids["customer_a"],
            "period_start": period_start,
            "period_end": period_end,
            "amount": 100.50,
        },
        headers=admin,
    )
    assert duplicate.status_code == 409

    customer_list = client.get("/api/settlements", headers=customer_a)
    assert [item["id"] for item in customer_list.json()] == [settlement_id]
    assert client.get("/api/settlements", headers=customer_b).json() == []

    verify = client.post(
        f"/api/evidence/SETTLEMENT/{settlement_id}/verify", headers=customer_a
    )
    assert verify.status_code == 200
    assert verify.json()["consistent"] is True
    assert (
        client.post(
            f"/api/evidence/SETTLEMENT/{settlement_id}/verify", headers=customer_b
        ).status_code
        == 403
    )

    customer_confirm = client.put(
        f"/api/settlements/{settlement_id}/confirm", headers=customer_a
    )
    assert customer_confirm.status_code == 403
    confirmed = client.put(
        f"/api/settlements/{settlement_id}/confirm", headers=admin
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert (
        client.put(
            f"/api/settlements/{settlement_id}/confirm", headers=admin
        ).status_code
        == 409
    )

    with app.state.session_factory() as db:
        record = db.get(Settlement, settlement_id)
        record.amount = Decimal("999.99")
        db.commit()
    tampered = client.post(
        f"/api/evidence/SETTLEMENT/{settlement_id}/verify", headers=admin
    )
    assert tampered.json()["consistent"] is False
