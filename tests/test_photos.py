from __future__ import annotations

import io
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.auth import hash_password
from app.main import create_app
from app.models import User


SECRET = "test-secret-that-is-longer-than-thirty-two-characters"


def png_bytes(color: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buffer, format="PNG")
    return buffer.getvalue()


def make_client(tmp_path: Path) -> tuple[TestClient, object]:
    app = create_app(
        f"sqlite:///{tmp_path / 'photos.db'}",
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


def seed_order(
    client: TestClient, tmp_path: Path
) -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, str], int]:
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
        created = client.post(
            "/api/users",
            json={
                "username": username,
                "password": "customer-pass",
                "role": "customer",
                "customer_id": customer_id,
            },
            headers=admin,
        )
        assert created.status_code == 201, created.text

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
            "remark": "照片测试",
        },
        headers=worker,
    )
    assert order.status_code == 201, order.text
    customer_a_headers = login(client, "customer-a", "customer-pass")
    customer_b_headers = login(client, "customer-b", "customer-pass")
    return admin, worker, customer_a_headers, customer_b_headers, order.json()["id"]


def test_photo_upload_download_and_tamper_detection(tmp_path: Path) -> None:
    client, app = make_client(tmp_path)
    admin, worker, customer_a, customer_b, order_id = seed_order(client, tmp_path)
    red = png_bytes("red")
    blue = png_bytes("blue")

    uploaded = client.post(
        f"/api/work-orders/{order_id}/photos",
        files=[
            ("photos", ("red.png", red, "image/png")),
            ("photos", ("blue.png", blue, "image/png")),
        ],
        headers=worker,
    )
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert len(body["photos"]) == 2
    assert len(body["photo_hash"]) == 64
    photos = body["photos"]
    assert {photo["mime_type"] for photo in photos} == {"image/png"}
    assert all(len(photo["sha256"]) == 64 for photo in photos)

    listed = client.get(f"/api/work-orders/{order_id}/photos", headers=worker)
    assert listed.status_code == 200
    assert len(listed.json()["photos"]) == 2

    first = photos[0]
    downloaded = client.get(
        f"/api/work-orders/{order_id}/photos/{first['id']}",
        headers=worker,
    )
    assert downloaded.status_code == 200
    assert downloaded.content == red
    assert (
        client.get(
            f"/api/work-orders/{order_id}/photos/{first['id']}",
            headers=customer_a,
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/work-orders/{order_id}/photos/{first['id']}",
            headers=customer_b,
        ).status_code
        == 403
    )

    photo_verify = client.get(
        f"/api/work-orders/{order_id}/photos/verify", headers=admin
    )
    assert photo_verify.status_code == 200
    assert photo_verify.json()["consistent"] is True

    evidence = client.post(
        f"/api/evidence/WORK_ORDER/{order_id}/verify", headers=admin
    )
    assert evidence.status_code == 200
    assert evidence.json()["consistent"] is True
    assert evidence.json()["photos_consistent"] is True

    order_dir = app.state.upload_dir / str(order_id)
    files = sorted(order_dir.glob("*.png"))
    assert len(files) == 2
    tampered = bytearray(files[0].read_bytes())
    tampered[-1] ^= 0xFF
    files[0].write_bytes(tampered)

    photo_verify_after = client.get(
        f"/api/work-orders/{order_id}/photos/verify", headers=admin
    )
    assert photo_verify_after.json()["consistent"] is False
    evidence_after = client.post(
        f"/api/evidence/WORK_ORDER/{order_id}/verify", headers=admin
    )
    assert evidence_after.json()["consistent"] is False
    assert evidence_after.json()["photos_consistent"] is False


def test_photo_rejects_invalid_oversize_duplicate_and_over_limit(
    tmp_path: Path,
) -> None:
    client, _ = make_client(tmp_path)
    admin, worker, _, _, order_id = seed_order(client, tmp_path)
    url = f"/api/work-orders/{order_id}/photos"

    invalid = client.post(
        url,
        files=[("photos", ("note.txt", b"not an image", "text/plain"))],
        headers=worker,
    )
    assert invalid.status_code == 400

    oversize = b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024)
    too_big = client.post(
        url,
        files=[("photos", ("big.png", oversize, "image/png"))],
        headers=worker,
    )
    assert too_big.status_code == 413

    too_many = client.post(
        url,
        files=[
            ("photos", (f"{index}.png", png_bytes("green"), "image/png"))
            for index in range(6)
        ],
        headers=worker,
    )
    assert too_many.status_code == 400

    duplicate = client.post(
        url,
        files=[
            ("photos", ("one.png", png_bytes("red"), "image/png")),
            ("photos", ("two.png", png_bytes("red"), "image/png")),
        ],
        headers=worker,
    )
    assert duplicate.status_code == 409

    accepted = client.post(
        f"/api/work-orders/{order_id}/accept",
        json={"result": "passed", "comment": "通过"},
        headers=admin,
    )
    assert accepted.status_code == 200
    after_acceptance = client.post(
        url,
        files=[("photos", ("late.png", png_bytes("blue"), "image/png"))],
        headers=worker,
    )
    assert after_acceptance.status_code == 409
