from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.evidence import Receipt, retry_pending_evidence
from app.main import create_app
from app.models import User


class FlakyBackend:
    simulated = True
    requires_remote_hash = True

    def __init__(self) -> None:
        self.fail_writes = True
        self.records: dict[tuple[str, int], str] = {}
        self.tx_counter = 0

    def write(self, biz_type: str, biz_id: int, data_hash: str) -> Receipt:
        if self.fail_writes:
            raise RuntimeError("rpc down")
        self.tx_counter += 1
        self.records[(biz_type, biz_id)] = data_hash
        return Receipt(
            tx_hash=f"0x{self.tx_counter:064x}",
            block_number=self.tx_counter,
            simulated=True,
            backend="flaky_mock",
        )

    def read_hash(self, biz_type: str, biz_id: int) -> str | None:
        return self.records.get((biz_type, biz_id))


def make_client(tmp_path: Path, backend: FlakyBackend) -> TestClient:
    app = create_app(
        f"sqlite:///{tmp_path / 'evidence.db'}",
        backend=backend,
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
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed_order(
    client: TestClient,
    disease_id: int | None = None,
    customer_name: str = "证据客户",
    expect_status: int = 201,
) -> tuple[dict[str, str], dict[str, str], int | None]:
    admin = login(client, "admin", "admin-pass")
    dispatcher = login(client, "dispatcher", "dispatcher-pass")
    worker = login(client, "worker", "worker-pass")
    customer = client.post(
        "/api/customers", json={"name": customer_name}, headers=admin
    ).json()
    site = client.post(
        "/api/sites",
        json={"customer_id": customer["id"], "name": "前台"},
        headers=dispatcher,
    ).json()
    plant = client.post(
        "/api/plants",
        json={"site_id": site["id"], "species": "绿萝", "quantity": 2},
        headers=dispatcher,
    ).json()
    worker_id = client.get("/api/auth/me", headers=worker).json()["id"]
    plan = client.post(
        "/api/plans",
        json={
            "species": "绿萝",
            "operation": "浇水",
            "cycle_days": 7,
            "effective_from": "2026-12-18",
        },
        headers=dispatcher,
    ).json()
    assert client.post(
        f"/api/plans/{plan['id']}/apply",
        json={"plant_id": plant["id"], "assignee_id": worker_id, "start_date": "2026-12-18"},
        headers=dispatcher,
    ).status_code == 201
    assert client.post(
        "/api/tasks/generate",
        json={"target_date": "2026-12-18"},
        headers=dispatcher,
    ).json()["created"] == 1
    tasks = client.get("/api/tasks", headers=worker).json()
    task_id = next(task["id"] for task in tasks if task["status"] == "pending")
    payload = {
        "task_id": task_id,
        "work_time": "2026-12-18T10:00:00+08:00",
        "operation": "浇水",
        "dosage": "1L",
        "remark": "状态正常",
    }
    if disease_id is not None:
        payload["disease_id"] = disease_id
    order = client.post("/api/work-orders", json=payload, headers=worker)
    assert order.status_code == expect_status, order.text
    return admin, dispatcher, order.json().get("id")


def test_backend_failure_keeps_business_data_and_backoff(tmp_path: Path) -> None:
    backend = FlakyBackend()
    client = make_client(tmp_path, backend)
    admin, dispatcher, order_id = seed_order(client)

    evidence = client.get(f"/api/evidence/WORK_ORDER/{order_id}", headers=admin).json()
    assert evidence["status"] == "failed"
    assert evidence["tx_hash"] is None
    assert evidence["retry_count"] == 0
    assert evidence["next_retry_at"] is not None
    assert "RuntimeError" in evidence["last_error"]
    assert evidence["simulated"] is True
    assert client.get("/api/work-orders", headers=admin).json()[0]["id"] == order_id

    not_due = client.post("/api/evidence/retry", headers=dispatcher).json()
    assert not_due["due"] == 0

    base = datetime.now(timezone.utc)
    with client.app.state.session_factory() as db:
        first = retry_pending_evidence(db, backend, now=base + timedelta(hours=1))
        db.commit()
        assert first == {"due": 1, "confirmed": 0, "failed": 1, "manual": 0}
        row = client.get(f"/api/evidence/WORK_ORDER/{order_id}", headers=admin).json()
        assert row["retry_count"] == 1
        second = retry_pending_evidence(db, backend, now=base + timedelta(hours=2))
        db.commit()
        assert second["failed"] == 1
        row = client.get(f"/api/evidence/WORK_ORDER/{order_id}", headers=admin).json()
        assert row["retry_count"] == 2
        third = retry_pending_evidence(db, backend, now=base + timedelta(hours=3))
        db.commit()
        assert third["manual"] == 1
        row = client.get(f"/api/evidence/WORK_ORDER/{order_id}", headers=admin).json()
        assert row["status"] == "manual"
        assert row["retry_count"] == 3
        assert row["next_retry_at"] is None

    backend.fail_writes = False
    forced = client.post("/api/evidence/retry", params={"force": "true"}, headers=dispatcher)
    assert forced.status_code == 200, forced.text
    assert forced.json()["confirmed"] == 1
    recovered = client.get(f"/api/evidence/WORK_ORDER/{order_id}", headers=admin).json()
    assert recovered["status"] == "confirmed"
    assert recovered["tx_hash"] == f"0x{1:064x}"
    assert recovered["receipt"]["backend"] == "flaky_mock"
    assert recovered["receipt"]["simulated"] is True
    assert recovered["last_error"] is None

    verify = client.post(f"/api/evidence/WORK_ORDER/{order_id}/verify", headers=admin)
    assert verify.status_code == 200
    assert verify.json()["consistent"] is True
    assert verify.json()["evidence_status"] == "confirmed"
    assert verify.json()["simulated"] is True


def test_retry_success_and_reconcile_detects_remote_mismatch(tmp_path: Path) -> None:
    backend = FlakyBackend()
    client = make_client(tmp_path, backend)
    admin, _, order_id = seed_order(client)

    backend.fail_writes = False
    retried = client.post("/api/evidence/retry", params={"force": "true"}, headers=admin)
    assert retried.status_code == 200
    assert retried.json()["confirmed"] == 1

    report = client.post("/api/evidence/reconcile", headers=admin).json()
    assert report["checked"] == 1
    assert report["mismatched_count"] == 0
    assert report["remote_missing"] == 0

    backend.records[("WORK_ORDER", order_id)] = "0" * 64
    tampered = client.post("/api/evidence/reconcile", headers=admin).json()
    assert tampered["mismatched_count"] == 1
    assert tampered["mismatched"][0]["reasons"] == ["remote_hash_mismatch"]

    worker = login(client, "worker", "worker-pass")
    assert client.post("/api/evidence/retry", headers=worker).status_code == 403
    assert client.post("/api/evidence/reconcile", headers=worker).status_code == 403


def test_work_order_disease_link_and_species_check(tmp_path: Path) -> None:
    backend = FlakyBackend()
    backend.fail_writes = False
    client = make_client(tmp_path, backend)
    admin = login(client, "admin", "admin-pass")
    entry = client.post(
        "/api/disease-kb",
        json={
            "species": "绿萝",
            "name": "叶斑病",
            "symptom": "叶片褐色斑点",
            "cause": "高温高湿",
            "treatment": "剪除病叶，喷施多菌灵",
        },
        headers=admin,
    ).json()
    admin, dispatcher, order_id = seed_order(client, disease_id=entry["id"])
    orders = client.get("/api/work-orders", headers=admin).json()
    assert orders[0]["disease_id"] == entry["id"]
    verify = client.post(
        f"/api/evidence/WORK_ORDER/{order_id}/verify", headers=admin
    ).json()
    assert verify["consistent"] is True
    stored = client.get(f"/api/evidence/WORK_ORDER/{order_id}", headers=admin).json()
    assert stored["status"] == "confirmed"

    wrong = client.post(
        "/api/disease-kb",
        json={
            "species": "龟背竹",
            "name": "叶缘焦枯",
            "symptom": "叶缘干枯",
            "cause": "湿度低",
            "treatment": "提高湿度",
        },
        headers=admin,
    ).json()
    seed_order(
        client,
        disease_id=wrong["id"],
        customer_name="证据客户B",
        expect_status=400,
    )
