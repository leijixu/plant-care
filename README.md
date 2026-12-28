# 植物养护管理系统最小后端

当前版本实现普通二本单人毕设最核心的一条闭环：

```text
登录 -> 客户 -> 点位 -> 植株 -> 养护方案 -> 周期任务 -> 作业工单 -> 验收 -> 摘要存证 -> 校验
```

存证后端通过 `EvidenceBackend` 协议抽象。默认使用本地账本，测试中可稳定演示
“修改业务记录后，哈希校验返回不一致”。FISCO BCOS 适配器尚未接入，因此本项目
不声称已经完成链上部署。

## 运行

```powershell
cd G:\plant-care
$env:PLANT_CARE_JWT_SECRET = "请替换为至少32字符的随机密钥"
python -m uvicorn "app.main:create_app" --factory --reload
```

打开 <http://127.0.0.1:8000/docs> 查看接口。

首次启动只有数据库结构，没有管理员账号。请使用初始化脚本创建管理员，避免把
演示密码硬编码进源码：

```powershell
$env:PLANT_CARE_ADMIN_PASSWORD = "请替换为至少8字符的密码"
python -m app.init_admin
```

本机开发库 `plant_care.db` 已经初始化了 `admin`。登录密码在 `.env` 的
`PLANT_CARE_ADMIN_PASSWORD` 里；改密码后需要重新初始化开发库或另写改密脚本。

每日任务由应用生命周期中的异步循环调用同一生成服务。首次启动后立即执行一次，
之后每 24 小时扫描一次。接口 `/api/tasks/generate` 供测试和演示手动触发。

## 照片

- `POST /api/work-orders/{order_id}/photos`：养护人员给已提交工单上传 1 至 5 张
  JPG/PNG，单张不超过 5MB。
- `GET /api/work-orders/{order_id}/photos`：按权限返回照片元数据。
- `GET /api/work-orders/{order_id}/photos/{photo_id}`：鉴权下载，不暴露静态目录。
- `GET /api/work-orders/{order_id}/photos/verify`：重新计算文件 SHA-256，检查照片是否被改动。

照片默认存到 `uploads/`，可用 `PLANT_CARE_UPLOAD_DIR` 覆盖；`work_photo` 保存路径、
大小、MIME 和 SHA-256，`evidence.photo_hash` 保存按哈希排序后的组合摘要。

## 补做与逾期

- 验收退回时自动生成补做任务，`rework_of_task_id` 指向原任务，新任务状态为 `pending`。
- `POST /api/tasks/overdue` 把计划日期早于今天且仍为 `pending` 的任务标记为 `overdue`。
- 逾期任务仍可由养护人员提交工单；提交后状态变为 `submitted`。
- `GET /api/work-orders` 按角色返回工单：管理员/调度员看全部，养护人员看本人，
  客户只看本客户点位。

## 统计与植物状态

- `GET /api/statistics/summary`：返回客户数、点位数、任务完成率、植物存活率。
  管理员/调度员看全局，客户只看本客户数据。
- `PUT /api/plants/{plant_id}/status`：管理员/调度员把植物标记为
  `alive`、`dead` 或 `removed`；存活率按数量汇总。

## 流转与结算

- `POST /api/transfers`：登记进场、移场、更换、退场；移场/更换会更新植株点位，
  退场会把植株状态改为 `removed`，并生成 `TRANSFER` 存证。
- `GET /api/transfers`：管理员/调度员看全部，客户只看本客户植株的流转。
- `POST /api/settlements`：按客户和周期生成结算单，自动统计期间任务数，
  生成 `SETTLEMENT` 存证。
- `GET /api/settlements`：管理员/调度员看全部，客户只看本客户结算单。
- `PUT /api/settlements/{id}/confirm`：把草稿结算单确认；确认后不可重复确认。

## 病害知识库与问答

- `POST /api/disease-kb`、`PUT /api/disease-kb/{id}`：管理员/调度员维护品种、
  病害名、症状、病因、防治方法；每次修改 `version` 加一并提示需要重建索引。
- `GET /api/disease-kb?species=&status_value=`：四类角色可读；注意状态参数名是
  `status_value`。
- `POST /api/disease-kb/rebuild`：按症状/病因/防治切成 3 段，写 `kb_chunk` 和
  向量，索引版本写 `rag_index_state`。
- `POST /api/disease/answer`：输入症状和可选品种，返回 `answer`、`citations`、
  `retrieval_mode`、`fallback`、`degraded`、`index_version` 和耗时。

检索链路：BGE（`BAAI/bge-small-zh-v1.5`）向量召回 + Jieba/BM25 关键词召回，
RRF（`k=60`）融合，两路各取 20 条候选、最终 5 条；阈值 0.5。向量或 BM25
任一路异常时降级为单路，两路都没有合格结果时直接返回“没有检索到”，不调用大模型。
大模型可选：配置 `PLANT_CARE_LLM_API_KEY`、`PLANT_CARE_LLM_BASE_URL`、
`PLANT_CARE_LLM_MODEL` 后生成答案；未配置时 `fallback=true`，直接返回检索原文。
没有真实 key 时可用 `tools/mock_llm.py` 起一个 OpenAI 兼容的本地假服务（8010 端口）
验证生成链路；停掉假服务再问一次，应自动降级为原文并标记 `fallback=true`。
模型调用失败时接口会返回 `llm_error`（如 `http 402: insufficient_funds`），前端显示
“模型调用失败”标签，避免静默降级。

向量默认写入 MySQL 的 `kb_vector` 表，查询时在进程内做余弦计算（千级片段足够）；
`PLANT_CARE_VECTOR_STORE=chroma` 可切到 Chroma，但本机 Windows 账号下 Chroma
1.5.9 打开本地库报 `code 14`，因此不作为默认。

BGE 模型缓存在项目 `.hf-cache/`，默认走 `https://hf-mirror.com`。首次加载约 30 至
60 秒，之后单次问答在 10 至 30 毫秒级（不含大模型生成）。

安装 RAG 依赖（CPU 版 torch）：

```powershell
.\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -e ".[rag]"
```

## 增删改与演示脚本

- 客户、点位、植株、方案支持 `PUT` 编辑与 `DELETE` 删除；删除按引用关系拦截并返回 409：
  客户有点位或账号、点位有植株、植株有方案项/任务/流转、方案已生成任务（提示改为停用）。
- 植株新增 `entry_date`（进场时间）与 `position`（摆放位置）字段，管理端表单和列表已接入。
- 作业填报可可选关联知识库病害条目 `disease_id`，按植株品种校验；有关联时一并进入工单存证摘要。
- 管理端客户、点位、植株、方案列表支持前端分页（每页 10 条）、编辑和删除。
- 一键主流程演示（需后端已启动）：

```powershell
powershell -ExecutionPolicy Bypass -File tools\demo_flow.ps1
```

脚本依次输出十步：健康检查、管理员登录、创建演示养护人员、客户/点位/植株、
方案套用、生成任务、作业填报、验收、存证校验、病害问答。页面演示顺序和边界说明见
`docs/答辩演示脚本.md`。

重置成一套宁波本地的真实演示数据（4 客户、10 点位、20 条植株台账、13 个方案、
约 56 条任务和 12 条知识库，保留四个演示账号）：

```powershell
.\.venv\Scripts\python.exe tools\seed_realistic_demo.py --reset
```

## 存证状态机与重试

- `evidence` 新增 `status`（pending/confirmed/failed/manual）、`simulated`、
  `retry_count`、`next_retry_at`、`receipt_json`、`last_error`；`tx_hash`/`block_number`
  允许为空（待写入前没有回执）。
- 业务和存证在同一事务提交，但存证后端失败不会丢业务数据：记录标 `failed` 并返回，
  按 1/5/30 分钟退避重试（应用内 60 秒扫描）；3 次重试仍失败转 `manual` 等人工处理。
- `POST /api/evidence/retry?force=true`：管理员/调度员手动立即重试（含 `manual`）。
- `POST /api/evidence/reconcile`：对账，返回 `checked`、`mismatched_count`、
  `remote_missing`、`volatile_missing`；只读不改数据。
- `GET /api/evidence/{biz_type}/{biz_id}` 返回状态、重试次数、下次重试时间、错误和回执。
- `LocalLedger` 的回执固定 `simulated=true`（本地账本，非链上）；只有真实链接入
  成功才可置 `simulated=false`。

### FISCO 真实链接入（可选）

- `PLANT_CARE_EVIDENCE_BACKEND=fisco` 时，存证通过 Python 3.10 SDK 桥写入
  `EvidenceStore` 合约，回执带真实 `tx_hash`/`block_number`（`simulated=false`）。
- 桥接脚本 `tools/fisco/bridge.py`，合约 ABI `tools/fisco/evidence.abi`；
  配置项和 WSL 链的启动/限制见 `docs/FISCO接入说明.md`。
- 链不可用时业务提交不受影响：存证进入 `failed` 并按 1/5/30 分钟重试。

## 规模与并发测试

```powershell
.\.venv\Scripts\python.exe tools\scale_test.py
```

按开题设定灌入 50 点位、200 植株、每周 1 次 × 4 周约 800 条任务，并发提交 40 单并做
重复提交竞态；结束后默认清理测试数据，报告写到 `.work\scale-report-*.json`。
2026-12-18 实测结果见 `docs\规模与并发测试记录-2026-12-18.md`。

## VS Code

1. 用 VS Code 打开文件夹 `G:\plant-care`。
2. 按 `Ctrl+Shift+P`，执行 `Python: Select Interpreter`，选择
   `.venv\Scripts\python.exe`。`.vscode/settings.json` 已默认指向它。
3. 按 `F5`，选择 `FastAPI: create_app`，打开 <http://127.0.0.1:8000/docs>。
4. 左侧 Testing 面板可以直接运行 pytest；也可以在终端执行
   `.\.venv\Scripts\python.exe -m pytest -q`。
5. `.vscode/tasks.json` 提供 `pytest` 和 `uvicorn --reload` 两个任务。

`.env` 已被 `.gitignore` 排除，里面放本机 SQLite 地址、随机 JWT 密钥和初始管理员
密码。`launch.json` 会通过 `envFile` 读取它。新机器从 `.env.example` 复制一份再改。

## 后端结构

```text
app/main.py              create_app() 工厂：建库、挂 app.state、注册路由、启动定时循环
app/api/deps.py          依赖注入（数据库会话、存证后端、上传目录、RAG 引擎）
app/api/routers/*.py     按业务拆分的接口：auth、users、customers、sites、plants、plans、
                         tasks、work_orders、photos、evidence、statistics、transfers、
                         settlements、disease；testing.py 仅在测试时挂载
app/services/            序列化、数据权限、存证/照片完整性校验、统计等业务逻辑
app/models.py / schemas.py / auth.py / evidence.py / rag.py / scheduling.py
```

## 前端（Vue 3 单工程三端）

`frontend/` 是 Vue 3 + Vite + Vue Router + Pinia 的单工程，包含三组路由
（hash 模式，地址形如 `/#/admin/dashboard`）：

- `#/admin`：运营/调度端，Element Plus；概览、客户、点位、植株、方案、任务、
  工单验收（含照片抽屉）、病害知识库。
- `#/worker`：养护作业端，Vant 手机布局；任务分组列表、作业填报、照片上传、病害问答。
- `#/portal`：客户查询端；概览、点位/植株、工单、照片、存证校验、结算单、病害问答。

目录约定：`src/api/index.js` 按业务封装全部接口；`src/composables/` 是列表与表单弹窗的
通用逻辑；`src/components/` 是页头、状态标签、统计卡、工单照片等公共组件；
`src/constants/status.js` 统一维护状态码的中文文案与颜色；设计变量在 `src/styles/index.css`。

构建使用相对路径（`base: './'`）且路由为 hash 模式，因此 `dist/` 可以放在任意子路径
或代理前缀下直接访问，无需配置服务器路由回退。Element Plus / Vant 组件按需引入。

启动：

```powershell
# 终端 1：后端
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000

# 终端 2：前端
cd frontend
npm install
npm run dev
```

打开 <http://127.0.0.1:5173>。演示账号密码均为 `demo-pass-123`：

```text
admin_demo / dispatcher_demo / worker_demo / customer_demo
```

`/preview.html?as=admin|worker|customer`（可加 `&path=/admin/tasks`）是仅本地开发用的自动登录预览页，
不会进入正式菜单；`npm run build` 输出到 `frontend/dist/`。

## 环境

- 项目 `.venv` 使用 Python 3.12.14；全局 Python 3.14 不再是项目默认解释器。
- 已安装 FastAPI、SQLAlchemy、Pydantic、Uvicorn、pytest、PyMySQL、cryptography
  Pillow、python-multipart 和 Alembic。
  APScheduler、Chroma、BGE、Jieba、rank_bm25 和 FISCO SDK 尚未安装。
- 依赖锁定在 `requirements-lock.txt`；`pyproject.toml` 保留版本范围。
- MySQL 8 主流程、照片、补做、统计、流转和结算 smoke 已通过（14 张表）；
  21 项自动化测试仍默认使用 SQLite，MySQL 边界测试待补。
- 前端使用 Node 24 / npm 11；`npm run dev` 与 `npm run build` 均已验证。
- 生产环境必须设置 `PLANT_CARE_JWT_SECRET`。设置 `PLANT_CARE_ENV=production`
  且缺少密钥时，应用会拒绝启动。
- `/api/_test` 下的篡改演示路由默认关闭；只有测试显式传入
  `enable_test_routes=True` 时才注册。公开 OpenAPI 路径为 25 条。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

当前 21 个测试全部通过，覆盖：

- 登录、JWT 篡改与过期、加盐密码哈希和四类角色。
- 客户、点位、植株、养护方案、任务生成、工单、验收和存证校验。
- 同一方案项和计划日期重复生成时只产生一条任务。
- 调度员改派后，原养护人员看不到任务，新养护人员可以看到。
- 缺失父对象、重复提交和未知存证类型。
- 退回验收后写入验收存证。
- 修改工单备注后，哈希校验返回不一致。
- 客户 A 不能读取客户 B 的存证。
- 养护人员不能提交指派给其他养护人员的任务。
- 照片上传、列表、鉴权下载、越权拦截、照片篡改校验和存证照片摘要。
- 验收退回生成补做任务、逾期标记、逾期任务提交和客户工单范围。
- 四项统计、客户统计范围、植物状态更新和存活率变化。
- 植物流转、跨客户拦截、退场状态、结算生成/确认和两类存证篡改检测。

## 当前边界

- 当前只有后端 API，尚未实现 Vue 三端页面。
- 当前只有本地账本，尚未部署 FISCO BCOS。
- 当前已实现 JWT 登录、四类角色和客户数据隔离。
- 当前没有登录失败锁定、登出令牌失效、RAG；Vue 三端已有基础表单，复杂编辑/
  删除/分页仍需补齐。
- 当前用应用内异步循环完成每日生成，尚未接 APScheduler 或分布式调度。
- 本地账本只能证明快照生成后是否被改动，不能证明照片、定位和现场事实本身真实。
- 上述未完成功能按需求和执行规划继续实现，不能写成已经交付。

## 下一步

补齐 Vue 三端复杂编辑/删除/分页，再进入 RAG 双路召回。FISCO 已按时间盒封存，详见
`docs/下一步执行清单.md`。

