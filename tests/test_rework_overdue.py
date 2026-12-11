from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.main import create_app
from app.models import MaintenanceTask, User


SECRET = "test-secret-that-is-longer-than-thirty-two-characters"


def make_client(tmp_path: Path) -> tuple[TestClient, object]:
    app = create_app(
        f"sqlite:///{tmp_path / 'rework.db'}",
        jwt_secret=SECRET,
        upload_dir=tmp_path / "uploads",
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
    return TestClient(app), app


def login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed_order(tmp_path: Path) -> dict:
    client, app = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    worker = login(client, "worker", "worker-pass")
    worker_id = client.get("/api/auth/me", headers=worker).json()["id"]
    suffix = tmp_path.name

    customer_a = client.post(
        "/api/customers", json={"name": f"客户A-{suffix}"}, headers=admin
    ).json()
    customer_b = client.post(
        "/api/customers", json={"name": f"客户B-{suffix}"}, headers=admin
    ).json()
    for username, customer_id in [
        ("customer-a", customer_a["id"]),
        ("customer-b", customer_b["id"]),
    ]:
        response = client.post(
            "/api/users",
            json={
                "username": username,
                "password": "customer-pass",
                "role": "customer",
                "customer_id": customer_id,
            },
            headers=admin,
        )
        assert response.status_code == 201, response.text

    site = client.post(
        "/api/sites",
        json={"customer_id": customer_a["id"], "name": f"点位-{suffix}"},
        headers=admin,
    )
    assert site.status_code == 201, site.text
    plant = client.post(
        "/api/plants",
        json={"site_id": site.json()["id"], "species": "绿萝", "quantity": 1},
        headers=admin,
    )
    assert plant.status_code == 201, plant.text
    plan = client.post(
        "/api/plans",
        json={
            "species": "绿萝",
            "operation": "浇水",
            "cycle_days": 7,
            "standard": "土壤湿润",
            "effective_from": date.today().isoformat(),
        },
        headers=admin,
    )
    assert plan.status_code == 201, plan.text
    applied = client.post(
        f"/api/plans/{plan.json()['id']}/apply",
        json={
            "plant_id": plant.json()["id"],
            "assignee_id": worker_id,
            "start_date": date.today().isoformat(),
        },
        headers=admin,
    )
    assert applied.status_code == 201, applied.text
    generated = client.post(
        "/api/tasks/generate",
        json={"target_date": date.today().isoformat()},
        headers=admin,
    )
    assert generated.status_code == 200, generated.text
    task_id = client.get("/api/tasks", headers=worker).json()[0]["id"]
    order = client.post(
        "/api/work-orders",
        json={
            "task_id": task_id,
            "work_time": datetime.now(timezone.utc).isoformat(),
            "operation": "浇水",
            "dosage": "2L",
            "remark": "补做/逾期测试",
        },
        headers=worker,
    )
    assert order.status_code == 201, order.text

    return {
        "client": client,
        "app": app,
        "admin": admin,
        "worker": worker,
        "customer_a": login(client, "customer-a", "customer-pass"),
        "customer_b": login(client, "customer-b", "customer-pass"),
        "task_id": task_id,
        "order_id": order.json()["id"],
        "worker_id": worker_id,
        "plant_id": plant.json()["id"],
    }


def test_rejected_acceptance_creates_rework_task(tmp_path: Path) -> None:
    ctx = seed_order(tmp_path)
    client = ctx["client"]
    accepted = client.post(
        f"/api/work-orders/{ctx['order_id']}/accept",
        json={"result": "rejected", "comment": "照片缺失"},
        headers=ctx["admin"],
    )
    assert accepted.status_code == 200, accepted.text
    body = accepted.json()
    assert body["rework_task_id"] is not None
    assert body["rework_plan_date"] >= date.today().isoformat()

    tasks = client.get("/api/tasks", headers=ctx["worker"]).json()
    original = next(task for task in tasks if task["id"] == ctx["task_id"])
    assert original["status"] == "rejected"
    rework = next(task for task in tasks if task["id"] == body["rework_task_id"])
    assert rework["status"] == "pending"
    assert rework["rework_of_task_id"] == ctx["task_id"]
    assert rework["plan_date"] == body["rework_plan_date"]

    accepted_again = client.post(
        f"/api/work-orders/{ctx['order_id']}/accept",
        json={"result": "rejected", "comment": "重复"},
        headers=ctx["admin"],
    )
    assert accepted_again.status_code == 409


def test_passed_acceptance_does_not_create_rework(tmp_path: Path) -> None:
    ctx = seed_order(tmp_path)
    accepted = ctx["client"].post(
        f"/api/work-orders/{ctx['order_id']}/accept",
        json={"result": "passed", "comment": "通过"},
        headers=ctx["admin"],
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["rework_task_id"] is None
    tasks = ctx["client"].get("/api/tasks", headers=ctx["worker"]).json()
    assert all(task["id"] != accepted.json()["rework_task_id"] for task in tasks)
    original = next(task for task in tasks if task["id"] == ctx["task_id"])
    assert original["status"] == "completed"


def test_overdue_marking_and_work_order_scope(tmp_path: Path) -> None:
    ctx = seed_order(tmp_path)
    client = ctx["client"]
    with ctx["app"].state.session_factory() as db:
        stale = MaintenanceTask(
            plan_item_id=None,
            plant_id=ctx["plant_id"],
            plan_date=date.today() - timedelta(days=1),
            assignee_id=ctx["worker_id"],
            operation="浇水",
            status="pending",
        )
        db.add(stale)
        db.commit()
        db.refresh(stale)
        stale_id = stale.id

    marked = client.post("/api/tasks/overdue", headers=ctx["admin"])
    assert marked.status_code == 200, marked.text
    assert marked.json()["marked"] >= 1
    tasks = client.get("/api/tasks", headers=ctx["worker"]).json()
    stale_task = next(task for task in tasks if task["id"] == stale_id)
    assert stale_task["status"] == "overdue"

    late_order = client.post(
        "/api/work-orders",
        json={
            "task_id": stale_id,
            "work_time": datetime.now(timezone.utc).isoformat(),
            "operation": "浇水",
            "dosage": "1L",
            "remark": "逾期补做",
        },
        headers=ctx["worker"],
    )
    assert late_order.status_code == 201, late_order.text

    again = client.post("/api/tasks/overdue", headers=ctx["admin"])
    assert again.status_code == 200
    assert again.json()["marked"] == 0

    worker_orders = client.get("/api/work-orders", headers=ctx["worker"]).json()
    expected_ids = {ctx["order_id"], late_order.json()["id"]}
    assert {order["id"] for order in worker_orders} == expected_ids
    customer_a_orders = client.get(
        "/api/work-orders", headers=ctx["customer_a"]
    ).json()
    assert {order["id"] for order in customer_a_orders} == expected_ids
    assert client.get(
        "/api/work-orders", headers=ctx["customer_b"]
    ).json() == []
