"""Rebuild the demo database with realistic plant-care data.

Destructive: requires --reset. Keeps the four demo accounts and customer_demo's
customer row; deletes other business rows and recreates a realistic dataset.
"""

from __future__ import annotations

import argparse
import json
from datetime import date

import httpx
from sqlalchemy import bindparam, create_engine, text


BASE = "http://127.0.0.1:8000"
DEMO_PASSWORD = "demo-pass-123"
WORKER_PASSWORD = "DemoWorker123"


def load_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in open(".env", encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"')
    return values


class Api:
    def __init__(self) -> None:
        self.client = httpx.Client(base_url=BASE, timeout=300)

    def login(self, username: str, password: str) -> dict[str, str]:
        response = self.client.post(
            "/api/auth/login", json={"username": username, "password": password}
        )
        response.raise_for_status()
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def call(self, method: str, path: str, headers: dict, body=None, expect=(200, 201)):
        if isinstance(expect, int):
            expect = (expect,)
        response = self.client.request(method, path, headers=headers, json=body)
        if response.status_code not in expect:
            raise RuntimeError(f"{method} {path} -> {response.status_code}: {response.text[:300]}")
        return response.json() if response.content else None


def cleanup(env: dict[str, str]) -> None:
    engine = create_engine(env["PLANT_CARE_DB_URL"])

    def delete(sql: str, ids: list[int] | None = None) -> None:
        if ids is not None and not ids:
            return
        with engine.begin() as connection:
            if ids is None:
                connection.execute(text(sql))
            else:
                connection.execute(
                    text(sql).bindparams(bindparam("ids", expanding=True)),
                    {"ids": ids},
                )

    keep_worker = 7  # worker_demo
    with engine.begin() as connection:
        worker_ids = [
            row[0]
            for row in connection.execute(
                text(
                    "SELECT id FROM sys_user WHERE role='worker' AND id <> :keep"
                ),
                {"keep": keep_worker},
            ).all()
        ]
        customer_ids = [
            row[0]
            for row in connection.execute(text("SELECT id FROM customer WHERE id <> 4")).all()
        ]

    delete("DELETE FROM work_photo")
    delete("DELETE FROM acceptance")
    delete("DELETE FROM evidence")
    delete("DELETE FROM work_order")
    delete("DELETE FROM task_assignment_log")
    delete("DELETE FROM maintenance_task")
    delete("DELETE FROM plan_item")
    delete("DELETE FROM maintenance_plan")
    delete("DELETE FROM plant_transfer")
    delete("DELETE FROM settlement")
    delete("DELETE FROM plant")
    delete("DELETE FROM site")
    delete("DELETE FROM customer WHERE id IN :ids", customer_ids)
    delete("DELETE FROM sys_user WHERE id IN :ids", worker_ids)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    if not args.reset:
        raise SystemExit("This script rewrites demo data; rerun with --reset")

    env = load_env()
    cleanup(env)
    api = Api()
    admin = api.login("admin_demo", DEMO_PASSWORD)
    worker_demo = api.login("worker_demo", DEMO_PASSWORD)

    customer_ids: dict[str, int] = {}
    customer_ids["hey"] = 4
    api.call(
        "PUT",
        "/api/customers/4",
        admin,
        {"name": "宁波和义大道购物中心有限公司"},
    )
    for key, name in (
        ("yintai", "宁波东部新城银泰城"),
        ("wanda", "宁波鄞州万达广场"),
        ("hospital", "宁波市第一医院后勤保障部"),
    ):
        created = api.call("POST", "/api/customers", admin, {"name": name})
        customer_ids[key] = created["id"]

    workers: dict[str, int] = {"worker_demo": 7}
    worker_tokens: dict[int, dict[str, str]] = {7: worker_demo}
    for username in ("worker_zhang", "worker_li", "worker_wang"):
        user = api.call(
            "POST",
            "/api/users",
            admin,
            {"username": username, "password": WORKER_PASSWORD, "role": "worker"},
        )
        workers[username] = user["id"]
        worker_tokens[user["id"]] = api.login(username, WORKER_PASSWORD)

    site_specs = [
        ("hey", "1F 大堂"),
        ("hey", "3F 办公区"),
        ("hey", "B1 员工通道"),
        ("yintai", "东区中庭"),
        ("yintai", "5F 餐饮层"),
        ("wanda", "1F 主入口"),
        ("wanda", "2F 儿童区"),
        ("wanda", "屋顶花园"),
        ("hospital", "门诊大厅"),
        ("hospital", "住院部 8F 走廊"),
    ]
    assignee_cycle = [7, workers["worker_zhang"], workers["worker_li"], workers["worker_wang"]]
    sites: dict[str, int] = {}
    for index, (customer_key, name) in enumerate(site_specs):
        created = api.call(
            "POST",
            "/api/sites",
            admin,
            {
                "customer_id": customer_ids[customer_key],
                "name": name,
                "assignee_id": assignee_cycle[index % len(assignee_cycle)],
            },
        )
        sites[f"{customer_key}:{name}"] = created["id"]

    plant_specs = [
        ("hey", "1F 大堂", "绿萝", 20, "前台两侧花槽", "2026-06-15"),
        ("hey", "1F 大堂", "发财树", 4, "正门入口", "2026-06-15"),
        ("hey", "1F 大堂", "散尾葵", 6, "休息区", "2026-07-01"),
        ("hey", "3F 办公区", "龟背竹", 8, "电梯厅", "2026-08-20"),
        ("hey", "3F 办公区", "虎尾兰", 10, "工位隔断", "2026-08-20"),
        ("hey", "3F 办公区", "白掌", 12, "会议室门口", "2026-09-05"),
        ("hey", "B1 员工通道", "绿萝", 15, "员工通道墙面", "2026-06-15"),
        ("yintai", "东区中庭", "琴叶榕", 3, "中庭主景", "2026-05-10"),
        ("yintai", "东区中庭", "橡皮树", 5, "东侧连廊", "2026-05-10"),
        ("yintai", "5F 餐饮层", "绿萝", 18, "餐饮层公共区", "2026-07-12"),
        ("yintai", "5F 餐饮层", "红掌", 12, "扶梯口", "2026-07-12"),
        ("wanda", "1F 主入口", "散尾葵", 8, "主入口两侧", "2026-04-18"),
        ("wanda", "1F 主入口", "发财树", 6, "服务台", "2026-04-18"),
        ("wanda", "2F 儿童区", "白掌", 10, "儿童区围挡", "2026-06-01"),
        ("wanda", "屋顶花园", "杜鹃", 20, "屋顶花境", "2026-03-20"),
        ("wanda", "屋顶花园", "君子兰", 8, "屋顶休息区", "2026-03-20"),
        ("hospital", "门诊大厅", "虎尾兰", 12, "导诊台", "2026-02-10"),
        ("hospital", "门诊大厅", "绿萝", 25, "候诊区花槽", "2026-02-10"),
        ("hospital", "住院部 8F 走廊", "龟背竹", 6, "护士站", "2026-02-10"),
        ("hospital", "住院部 8F 走廊", "文竹", 10, "病房走廊", "2026-03-02"),
    ]
    plants: list[dict] = []
    for index, (customer_key, site_name, species, quantity, position, entry) in enumerate(plant_specs):
        created = api.call(
            "POST",
            "/api/plants",
            admin,
            {
                "site_id": sites[f"{customer_key}:{site_name}"],
                "species": species,
                "quantity": quantity,
                "status": "alive",
                "entry_date": entry,
                "position": position,
            },
        )
        plants.append(
            {
                "id": created["id"],
                "species": species,
                "site": f"{customer_key}:{site_name}",
                "assignee": assignee_cycle[index % len(assignee_cycle)],
            }
        )

    plan_specs = [
        ("绿萝", "浇水", 7, "土壤表层干燥后浇透，托盘不积水"),
        ("绿萝", "施肥", 30, "稀释复合肥 1:1000，每盆 200ml"),
        ("发财树", "浇水", 10, "见干见湿，避免盆土长期潮湿"),
        ("散尾葵", "修剪", 45, "剪除黄叶枯叶，保持株型"),
        ("龟背竹", "浇水", 7, "保持土壤微湿，叶面每周擦拭"),
        ("虎尾兰", "浇水", 14, "宁干勿湿，浇透后通风"),
        ("白掌", "施肥", 30, "花期前施磷钾肥，薄肥勤施"),
        ("琴叶榕", "浇水", 10, "表土 2cm 干后浇透"),
        ("橡皮树", "修剪", 60, "春季修剪徒长枝，剪口消毒"),
        ("红掌", "浇水", 7, "保持基质湿润，避免积水"),
        ("君子兰", "施肥", 30, "换盆后施缓释肥，避免浓肥"),
        ("杜鹃", "除虫", 30, "检查叶背虫卵，必要时喷施吡虫啉"),
        ("文竹", "浇水", 5, "保持湿润，避免强光直射"),
    ]
    plans: dict[tuple[str, str], int] = {}
    for species, operation, cycle, standard in plan_specs:
        created = api.call(
            "POST",
            "/api/plans",
            admin,
            {
                "species": species,
                "operation": operation,
                "cycle_days": cycle,
                "standard": standard,
                "effective_from": "2026-11-01",
                "active": True,
            },
        )
        plans[(species, operation)] = created["id"]

    primary_plan = {
        "绿萝": "浇水",
        "发财树": "浇水",
        "散尾葵": "修剪",
        "龟背竹": "浇水",
        "虎尾兰": "浇水",
        "白掌": "施肥",
        "琴叶榕": "浇水",
        "橡皮树": "修剪",
        "红掌": "浇水",
        "君子兰": "施肥",
        "杜鹃": "除虫",
        "文竹": "浇水",
    }
    for plant in plants:
        api.call(
            "POST",
            f"/api/plans/{plans[(plant['species'], primary_plan[plant['species']])]}/apply",
            admin,
            {
                "plant_id": plant["id"],
                "assignee_id": plant["assignee"],
                "start_date": "2026-12-10",
            },
            201,
        )
        if plant["species"] == "绿萝" and plant["site"].startswith("hey:"):
            api.call(
                "POST",
                f"/api/plans/{plans[('绿萝', '施肥')]}/apply",
                admin,
                {
                    "plant_id": plant["id"],
                    "assignee_id": plant["assignee"],
                    "start_date": "2026-12-10",
                },
                201,
            )

    for target in ("2026-12-10", "2026-12-17", "2026-12-24", "2026-12-31"):
        api.call("POST", "/api/tasks/generate", admin, {"target_date": target})
    api.call("POST", "/api/tasks/overdue", admin, {})

    tasks = api.call("GET", "/api/tasks", admin)
    completions = [
        task
        for task in tasks
        if task["plan_date"] <= "2026-12-17" and task["status"] in {"pending", "overdue"}
    ]
    completed = 0
    rejected = 0
    # Leave a few overdue tasks for the overdue-scan demo, finish the rest.
    backlog = completions[:-4] if len(completions) > 4 else completions
    for index, task in enumerate(backlog):
        token = worker_tokens.get(task["assignee_id"])
        if token is None:
            continue
        order = api.call(
            "POST",
            "/api/work-orders",
            token,
            {
                "task_id": task["id"],
                "work_time": f"{task['plan_date']}T10:30:00+08:00",
                "operation": task["operation"],
                "dosage": {
                    "浇水": "约 800ml/盆",
                    "施肥": "复合肥 1:1000，200ml/盆",
                    "修剪": "修剪枯枝约 15 分钟",
                    "除虫": "吡虫啉 1:1500 喷洒",
                }.get(task["operation"], "按标准作业"),
                "remark": "现场作业完成，植株状态照片已上传"
                if index % 5
                else "发现少量黄叶，已修剪并记录",
            },
            201,
        )
        result = "rejected" if index >= len(backlog) - 2 else "passed"
        api.call(
            "POST",
            f"/api/work-orders/{order['id']}/accept",
            admin,
            {"result": result, "comment": "验收通过" if result == "passed" else "角落清洁不到位，退回补做"},
        )
        if result == "passed":
            completed += 1
        else:
            rejected += 1

    hey_plants = [plant for plant in plants if plant["site"].startswith("hey:")]
    first_plant = hey_plants[0]
    api.call(
        "POST",
        "/api/transfers",
        admin,
        {
            "plant_id": first_plant["id"],
            "transfer_type": "enter",
            "to_site_id": sites["hey:1F 大堂"],
            "quantity": 20,
            "reason": "首批绿植进场",
            "occurred_at": "2026-06-15T09:00:00+08:00",
        },
    )
    api.call(
        "POST",
        "/api/transfers",
        admin,
        {
            "plant_id": first_plant["id"],
            "from_site_id": sites["hey:1F 大堂"],
            "to_site_id": sites["hey:B1 员工通道"],
            "transfer_type": "move",
            "quantity": 5,
            "reason": "前台改造，部分绿萝移至员工通道",
            "occurred_at": "2026-11-20T14:00:00+08:00",
        },
    )
    settlement = api.call(
        "POST",
        "/api/settlements",
        admin,
        {
            "customer_id": customer_ids["hey"],
            "period_start": "2026-12-01",
            "period_end": "2026-12-15",
            "amount": "4800.00",
        },
        201,
    )
    api.call("PUT", f"/api/settlements/{settlement['id']}/confirm", admin, None)
    api.call(
        "POST",
        "/api/settlements",
        admin,
        {
            "customer_id": customer_ids["wanda"],
            "period_start": "2026-12-01",
            "period_end": "2026-12-15",
            "amount": "6200.00",
        },
        201,
    )

    knowledge = [
        ("绿萝", "叶斑病", "叶片出现褐色斑点，边缘发黄，斑点逐渐扩大连成片。", "高温高湿、通风不良时真菌感染。", "剪除病叶，减少浇水，喷施多菌灵 800 倍液，每周一次连续三周。"),
        ("龟背竹", "叶缘焦枯", "叶尖和叶缘干枯发褐，新叶卷曲。", "空气湿度过低且浇水不规律。", "提高环境湿度，规律浇水，剪除焦枯部分。"),
        ("发财树", "烂根黄叶", "叶片发黄脱落，盆土长期潮湿，基部有异味。", "浇水过多导致根部缺氧腐烂。", "停止浇水，脱盆修剪烂根，换疏松土壤，控制浇水频率。"),
        ("虎尾兰", "根腐病", "叶片基部发软倒伏，叶色变暗。", "盆土积水、低温潮湿。", "控水通风，切除腐烂部分，换沙质土，冬季保持干燥。"),
        ("散尾葵", "叶尖干枯", "叶尖发黄干枯，叶片失去光泽。", "空气干燥、盆土忽干忽湿。", "增加喷雾保湿，稳定浇水，剪除干枯叶尖。"),
        ("白掌", "叶黄不开花", "叶片发黄，长期不长新花。", "光照不足或氮肥过多。", "移到明亮散射光处，补充磷钾肥，控制氮肥。"),
        ("琴叶榕", "褐斑落叶", "叶片出现褐色斑块并掉落。", "环境突变、浇水过多或真菌感染。", "稳定环境，减少浇水，剪除病叶并喷施杀菌剂。"),
        ("橡皮树", "落叶", "叶片突然脱落，枝条光秃。", "低温、冷风直吹或浇水过多。", "移到温暖避风处，控水，保持散射光。"),
        ("红掌", "叶斑病", "叶片出现褐色水渍状斑点。", "高湿且通风差，叶面长期积水。", "加强通风，避免叶面积水，喷施多菌灵或代森锰锌。"),
        ("君子兰", "烂根", "叶片发黄萎蔫，基部腐烂。", "浇水过多或盆土排水不良。", "脱盆修根，消毒后换透气基质，控水养护。"),
        ("杜鹃", "叶斑病", "叶片出现褐色斑点，逐渐扩大。", "高温高湿、通风不良。", "剪除病叶，改善通风，喷施多菌灵 800 倍液。"),
        ("文竹", "黄叶", "叶片发黄干枯，枝条细弱。", "光照过强、空气干燥或浇水不当。", "移到半阴处，保持湿润，剪除黄叶。"),
    ]
    existing = {(row["species"], row["name"]) for row in api.call("GET", "/api/disease-kb", admin)}
    created_kb = 0
    for species, name, symptom, cause, treatment in knowledge:
        if (species, name) in existing:
            continue
        api.call(
            "POST",
            "/api/disease-kb",
            admin,
            {
                "species": species,
                "name": name,
                "symptom": symptom,
                "cause": cause,
                "treatment": treatment,
                "status": "enabled",
            },
            201,
        )
        created_kb += 1
    rebuild = api.call("POST", "/api/disease-kb/rebuild", admin)

    final_tasks = api.call("GET", "/api/tasks", admin)
    final_orders = api.call("GET", "/api/work-orders", admin)
    print(
        json.dumps(
            {
                "customers": len(customer_ids),
                "sites": len(sites),
                "plants": len(plants),
                "plans": len(plans),
                "tasks": len(final_tasks),
                "work_orders": len(final_orders),
                "completed": completed,
                "rejected": rejected,
                "kb_added": created_kb,
                "index": rebuild,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
