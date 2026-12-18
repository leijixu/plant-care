"""Scale and concurrency test against a running API backed by MySQL.

Target scale from the proposal: 50 sites, 200 plants, one weekly plan,
4 weeks -> about 800 tasks. Test data is removed afterwards unless --keep.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy import bindparam, create_engine, text


ROOT = Path(__file__).resolve().parent.parent


def load_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"')
    return values


def stats(values: list[float]) -> dict[str, float]:
    if not values:
        return {"count": 0, "mean_ms": 0, "p50_ms": 0, "p95_ms": 0, "max_ms": 0}
    ordered = sorted(values)
    n = len(ordered)
    return {
        "count": n,
        "mean_ms": round(sum(ordered) / n, 1),
        "p50_ms": round(ordered[int(0.50 * (n - 1))], 1),
        "p95_ms": round(ordered[int(0.95 * (n - 1))], 1),
        "max_ms": round(ordered[-1], 1),
    }


class Api:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(base_url=self.base_url, timeout=120)
        self.latencies: dict[str, list[float]] = {}

    def call(
        self,
        method: str,
        path: str,
        token: str | None = None,
        body: dict | None = None,
        bucket: str | None = None,
    ) -> tuple[int, dict]:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        started = time.perf_counter()
        response = self.client.request(method, path, headers=headers, json=body)
        elapsed = (time.perf_counter() - started) * 1000
        if bucket:
            self.latencies.setdefault(bucket, []).append(elapsed)
        try:
            payload = response.json()
        except ValueError:
            payload = {"raw": response.text[:200]}
        return response.status_code, payload

    def must(
        self,
        method: str,
        path: str,
        token: str | None = None,
        body: dict | None = None,
        bucket: str | None = None,
        expect: int = 200,
    ) -> dict:
        status, payload = self.call(method, path, token, body, bucket)
        if status != expect:
            raise RuntimeError(f"{method} {path} -> {status}: {payload}")
        return payload

    def login(self, username: str, password: str) -> str:
        payload = self.must(
            "POST", "/api/auth/login", body={"username": username, "password": password}
        )
        return payload["access_token"]


def cleanup(env: dict[str, str], created: dict[str, list[int]]) -> None:
    def delete_in(connection, sql: str, ids: list[int]) -> None:
        if ids:
            connection.execute(
                text(sql).bindparams(bindparam("ids", expanding=True)),
                {"ids": list(ids)},
            )

    engine = create_engine(env["PLANT_CARE_DB_URL"])
    with engine.begin() as connection:
        delete_in(
            connection,
            "DELETE FROM evidence WHERE biz_type='WORK_ORDER' AND biz_id IN :ids",
            created["orders"],
        )
        delete_in(connection, "DELETE FROM work_order WHERE id IN :ids", created["orders"])
        delete_in(
            connection,
            "DELETE FROM maintenance_task WHERE plant_id IN :ids",
            created["plants"],
        )
        delete_in(connection, "DELETE FROM plan_item WHERE id IN :ids", created["plan_items"])
        delete_in(
            connection,
            "DELETE FROM maintenance_plan WHERE id IN :ids",
            created["plans"],
        )
        delete_in(connection, "DELETE FROM plant WHERE id IN :ids", created["plants"])
        delete_in(connection, "DELETE FROM site WHERE id IN :ids", created["sites"])
        delete_in(connection, "DELETE FROM customer WHERE id IN :ids", created["customers"])
        delete_in(connection, "DELETE FROM sys_user WHERE id IN :ids", created["users"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--sites", type=int, default=50)
    parser.add_argument("--plants-per-site", type=int, default=4)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--weeks", type=int, default=4)
    parser.add_argument("--submit-tasks", type=int, default=40)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--duplicate-race", type=int, default=10)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--report", default="")
    args = parser.parse_args()

    env = load_env()
    api = Api(args.base_url)
    tag = "scale_" + datetime.now().strftime("%m%d%H%M%S")
    token = api.login("admin", env["PLANT_CARE_ADMIN_PASSWORD"])
    created: dict[str, list[int]] = {
        "customers": [],
        "sites": [],
        "users": [],
        "plants": [],
        "plans": [],
        "plan_items": [],
        "orders": [],
    }
    report: dict = {"tag": tag, "scale": {
        "sites": args.sites,
        "plants": args.sites * args.plants_per_site,
        "weeks": args.weeks,
        "concurrency": args.concurrency,
    }}
    started_all = time.perf_counter()
    try:
        customer = api.must(
            "POST", "/api/customers", token, {"name": f"规模测试客户_{tag}"}, "create_customer", 201
        )
        created["customers"].append(customer["id"])

        worker_ids: list[int] = []
        worker_tokens: dict[int, str] = {}
        for index in range(args.workers):
            username = f"{tag}_w{index}"
            password = f"{tag}Pass123"
            user = api.must(
                "POST",
                "/api/users",
                token,
                {"username": username, "password": password, "role": "worker"},
                "create_worker",
                201,
            )
            created["users"].append(user["id"])
            worker_ids.append(user["id"])
            worker_tokens[user["id"]] = api.login(username, password)

        for index in range(args.sites):
            site = api.must(
                "POST",
                "/api/sites",
                token,
                {
                    "customer_id": customer["id"],
                    "name": f"规模点位_{tag}_{index}",
                    "assignee_id": worker_ids[index % len(worker_ids)],
                },
                "create_site",
                201,
            )
            created["sites"].append(site["id"])

        site_index = 0
        for _ in range(args.plants_per_site):
            for site_id in created["sites"]:
                site_index += 1
                plant = api.must(
                    "POST",
                    "/api/plants",
                    token,
                    {
                        "site_id": site_id,
                        "species": "绿萝",
                        "quantity": 1,
                        "status": "alive",
                    },
                    "create_plant",
                    201,
                )
                created["plants"].append(plant["id"])

        today = date.today()
        plan = api.must(
            "POST",
            "/api/plans",
            token,
            {
                "species": "绿萝",
                "operation": "浇水",
                "cycle_days": 7,
                "effective_from": today.isoformat(),
                "standard": "土壤湿润但不积水",
            },
            "create_plan",
            201,
        )
        created["plans"].append(plan["id"])

        for index, plant_id in enumerate(created["plants"]):
            applied = api.must(
                "POST",
                f"/api/plans/{plan['id']}/apply",
                token,
                {
                    "plant_id": plant_id,
                    "assignee_id": worker_ids[index % len(worker_ids)],
                    "start_date": today.isoformat(),
                },
                "apply_plan",
                201,
            )
            created["plan_items"].append(applied["id"])

        generate_results = []
        for week in range(args.weeks):
            target = today + timedelta(days=7 * week)
            result = api.must(
                "POST",
                "/api/tasks/generate",
                token,
                {"target_date": target.isoformat()},
                "generate_tasks",
            )
            generate_results.append(
                {"target": target.isoformat(), "created": result["created"]}
            )
        repeat = api.must(
            "POST",
            "/api/tasks/generate",
            token,
            {"target_date": (today + timedelta(days=7 * (args.weeks - 1))).isoformat()},
            "generate_tasks",
        )
        report["generation"] = {
            "calls": generate_results,
            "total_created": sum(item["created"] for item in generate_results),
            "repeat_created": repeat["created"],
        }

        tasks = api.must("GET", "/api/tasks", token, bucket="list_tasks")
        our_plants = set(created["plants"])
        our_tasks = [task for task in tasks if task["plant_id"] in our_plants]
        pending = [task for task in our_tasks if task["status"] == "pending"]
        report["tasks"] = {
            "our_tasks": len(our_tasks),
            "pending": len(pending),
            "list_tasks_ms": api.latencies["list_tasks"][-1],
        }

        concurrency = max(1, args.concurrency)
        submit_slice = pending[: args.submit_tasks]
        worker_events = [
            (task, worker_tokens[task["assignee_id"]]) for task in submit_slice
        ]
        submit_latencies: list[float] = []
        submit_statuses: dict[str, int] = {}
        lock = threading.Lock()

        def submit_one(item: tuple[dict, str], barrier: threading.Barrier | None = None) -> None:
            task, worker_token = item
            if barrier is not None:
                barrier.wait()
            client = httpx.Client(base_url=api.base_url, timeout=120)
            started = time.perf_counter()
            response = client.post(
                "/api/work-orders",
                headers={"Authorization": f"Bearer {worker_token}"},
                json={
                    "task_id": task["id"],
                    "work_time": datetime.now().astimezone().isoformat(),
                    "operation": task["operation"],
                    "dosage": "500ml",
                    "remark": f"并发规模测试 {tag}",
                },
            )
            elapsed = (time.perf_counter() - started) * 1000
            client.close()
            with lock:
                submit_latencies.append(elapsed)
                submit_statuses[str(response.status_code)] = (
                    submit_statuses.get(str(response.status_code), 0) + 1
                )
                if response.status_code == 201:
                    created["orders"].append(response.json()["id"])

        started_batch = time.perf_counter()
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            list(pool.map(submit_one, worker_events))
        batch_seconds = time.perf_counter() - started_batch
        report["concurrent_submit"] = {
            "attempted": len(worker_events),
            "status_counts": submit_statuses,
            "wall_seconds": round(batch_seconds, 2),
            "throughput_per_second": round(len(worker_events) / batch_seconds, 1)
            if batch_seconds
            else 0,
            "latency": stats(submit_latencies),
        }

        duplicate_statuses: dict[str, int] = {}
        if len(pending) > args.submit_tasks and args.duplicate_race > 1:
            duplicate_task = pending[args.submit_tasks]
            duplicate_token = worker_tokens[duplicate_task["assignee_id"]]
            barrier = threading.Barrier(args.duplicate_race)
            duplicate_created: list[int] = []

            def race() -> None:
                barrier.wait()
                client = httpx.Client(base_url=api.base_url, timeout=120)
                response = client.post(
                    "/api/work-orders",
                    headers={"Authorization": f"Bearer {duplicate_token}"},
                    json={
                        "task_id": duplicate_task["id"],
                        "work_time": datetime.now().astimezone().isoformat(),
                        "operation": duplicate_task["operation"],
                        "dosage": "500ml",
                        "remark": f"重复提交并发测试 {tag}",
                    },
                )
                client.close()
                with lock:
                    key = str(response.status_code)
                    duplicate_statuses[key] = duplicate_statuses.get(key, 0) + 1
                    if response.status_code == 201:
                        duplicate_created.append(response.json()["id"])

            with ThreadPoolExecutor(max_workers=args.duplicate_race) as pool:
                list(pool.map(lambda _: race(), range(args.duplicate_race)))
            created["orders"].extend(duplicate_created)
            report["duplicate_race"] = {
                "task_id": duplicate_task["id"],
                "attempts": args.duplicate_race,
                "status_counts": duplicate_statuses,
            }

        if created["orders"]:
            evidence_statuses: dict[str, int] = {}
            for order_id in created["orders"][:10]:
                status, payload = api.call(
                    "GET", f"/api/evidence/WORK_ORDER/{order_id}", token
                )
                key = f"{status}:{payload.get('status')}:sim={payload.get('simulated')}"
                evidence_statuses[key] = evidence_statuses.get(key, 0) + 1
            report["evidence_sample"] = evidence_statuses
        report["reconcile"] = api.must("POST", "/api/evidence/reconcile", token)
    finally:
        report["total_wall_seconds"] = round(time.perf_counter() - started_all, 2)
        report["setup_and_ops_latency"] = {
            name: stats(values) for name, values in api.latencies.items()
        }
        if not args.keep:
            cleanup(env, created)
            report["cleaned_up"] = True
        report_path = (
            Path(args.report)
            if args.report
            else ROOT / ".work" / f"scale-report-{tag}.json"
        )
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print(f"report: {report_path}")


if __name__ == "__main__":
    main()
