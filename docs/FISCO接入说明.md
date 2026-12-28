# FISCO 存证接入说明（2026-12-28）

## 架构

```text
FastAPI 后端 (Python 3.12)
  -> FiscoCliBackend (app/evidence.py)
  -> 子进程: tools/fisco/bridge.py
       Python 3.10 + .work/fisco/sdkrun (FISCO python-sdk 2.x)
  -> JSON-RPC http://127.0.0.1:8545
  -> WSL2 Ubuntu 里 4 节点 FISCO BCOS 2.9.1
  -> EvidenceStore 合约 0xdd14238434dc066e8ca48c2411b007176cbc514e
```

后端不直接依赖 2.x SDK（它只适配 Python 3.10），而是每次存证调用一次桥子进程；
这样 FastAPI 继续用 3.12，SDK 隔离在 `.work/fisco/sdk310`，不改业务依赖。

## 为什么部署在 WSL2

- FISCO BCOS 官方预编译的 `fisco-bcos` 是 **Linux ELF 二进制**，没有 Windows 原生版本；
  WSL2 提供真实 Linux 内核、网络栈和文件语义，可以直接运行官方 4 节点脚本。
- 之前用 Windows Docker Desktop 时，P2P 端口映射/会话握手反复失败；WSL2 原生进程 +
  `127.0.0.1` 连接更接近真实 Linux 部署。
- WSL2 会把监听端口转发到 Windows 的 `localhost`，所以 Windows 下的 FastAPI 和
  Python SDK 可以直接连 `127.0.0.1:8545/20200`，不需要额外网络配置。
- 代价：WSL 的 `/tmp` 不持久，重启后链会丢；这只是本机实验环境，生产应部署到
  Linux 服务器或容器并做持久化、鉴权和监控。

## 配置（.env）

```text
PLANT_CARE_EVIDENCE_BACKEND=fisco
PLANT_CARE_FISCO_PYTHON=G:\plant-care\.work\fisco\sdk310\Scripts\python.exe
PLANT_CARE_FISCO_SDK_DIR=G:\plant-care\.work\fisco\sdkrun
PLANT_CARE_FISCO_BRIDGE=G:\plant-care\tools\fisco\bridge.py
PLANT_CARE_FISCO_CONTRACT=0xdd14238434dc066e8ca48c2411b007176cbc514e
PLANT_CARE_FISCO_ABI=G:\plant-care\tools\fisco\evidence.abi
PLANT_CARE_FISCO_RPC=http://127.0.0.1:8545
PLANT_CARE_FISCO_BIZ_PREFIX=pc20261228
```

- 不配置或设为 `local` 时仍用 `LocalLedger`（单元测试默认走本地）。
- `BIZ_PREFIX` 会拼在业务类型前（`pc20261228:WORK_ORDER`），避免重置演示库后
  新旧 bizId 撞链上已有记录；重置库后换一个前缀。

## 行为

- 新存证：`simulated=false`，`tx_hash`/`block_number` 来自真实回执，`receipt.backend=fisco`。
- 链不可用/交易失败：业务事务照常提交，存证标 `failed`，按 1/5/30 分钟重试，3 次后 `manual`。
- 旧 `LocalLedger` 记录（`simulated=true`）：校验时跳过链上比对，仍可正常校验。
- 照片 SHA-256 仍存 MySQL（合约 `photoHash` 传空串）；链上只存业务摘要 `dataHash`。

## 实测结果

- 链：4 节点 2.9.1，`getBlockNumber=5`，`txSum=5`，`failedTxSum=0`。
- 业务 8000 实测：`worker_demo` 提交工单（order 91），存证
  `status=confirmed, simulated=false, block_number=5`，
  `tx_hash=0xadd982cd7ab3ed28f0fa9080a9021886a9c999c3e1446d3dcb0de05b8f2ada23`，
  `verify.consistent=true`。
- 隔离环境 8001 冒烟：order 1 写链 block 4，同样 `simulated=false` 且校验一致。

## 运维与限制

- 启动链：WSL2 Ubuntu 里 `/tmp/fisco291fresh` 当前运行 4 节点；停止：
  `wsl -d Ubuntu -- pkill -9 fisco-bcos`。重启 WSL 后 /tmp 数据与进程会丢，需要重建
  （构建/证书修复步骤见 `docs/FISCO实链验证-2026-12-28.md`）。
- 链在本机 WSL 的 `/tmp`，是实验环境，不是生产部署；生产应放 Linux 服务器/容器并做持久化、
  鉴权、备份和监控。
- 每次存证要起一个 Python 3.10 桥进程并等共识，约 2–5 秒；高频写入需要改成常驻适配服务。
- RPC 无鉴权、单机 4 节点，不具备生产安全性与高可用。
