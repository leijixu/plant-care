"""Bridge for FISCO BCOS 2.x EvidenceStore calls.

Run with the isolated Python 3.10 SDK environment:
  python bridge.py write <biz_type> <biz_id> <data_hash>
  python bridge.py read <biz_type> <biz_id>

Environment:
  FISCO_RPC       JSON-RPC URL, e.g. http://127.0.0.1:8545
  FISCO_CONTRACT  EvidenceStore address
  FISCO_ABI       Path to evidence.abi
"""

from __future__ import annotations

import json
import os
import sys
import time

sys.path.append("./")
import client_config as config_module  # noqa: E402
from client.bcosclient import BcosClient  # noqa: E402


def build_client() -> BcosClient:
    rpc = os.environ.get("FISCO_RPC", "http://127.0.0.1:8545")
    config_module.client_config.remote_rpcurl = rpc
    config_module.client_config.client_protocol = "rpc"
    return BcosClient()


def load_abi() -> list:
    path = os.environ.get("FISCO_ABI", "evidence.abi")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def to_int(value) -> int:
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    text = str(value)
    return int(text, 16) if text.startswith("0x") else int(text)


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("usage: bridge.py write|read <biz_type> <biz_id> [data_hash]")
    operation = sys.argv[1]
    biz_type, biz_id = sys.argv[2], sys.argv[3]
    contract = os.environ["FISCO_CONTRACT"]
    abi = load_abi()
    client = build_client()
    try:
        if operation == "read":
            try:
                result = client.call(contract, abi, "getEvidence", [biz_type, biz_id])
                payload = {
                    "exists": True,
                    "data_hash": result[1],
                    "photo_hash": result[2],
                    "timestamp": str(result[3]),
                    "operator": result[4],
                }
            except Exception as exc:  # evidence not found
                payload = {"exists": False, "error": str(exc)[:200]}
            print(json.dumps(payload, ensure_ascii=False, default=str))
            return

        data_hash = sys.argv[4]
        try:
            current = client.call(contract, abi, "getEvidence", [biz_type, biz_id])
            print(
                json.dumps(
                    {
                        "exists": True,
                        "same": current[1] == data_hash,
                        "data_hash": current[1],
                        "block_number": to_int(client.getBlockNumber()),
                    },
                    ensure_ascii=False,
                    default=str,
                )
            )
            return
        except Exception:
            pass

        response = client.sendRawTransaction(
            contract, abi, "addEvidence", [biz_type, biz_id, data_hash, ""]
        )
        result = response.get("result") if isinstance(response, dict) else response
        tx_hash = None
        if isinstance(result, dict):
            tx_hash = result.get("transactionHash") or result.get("txHash")
        elif isinstance(result, str):
            tx_hash = result
        if not tx_hash:
            print(json.dumps({"exists": False, "error": "no tx hash", "response": response}, default=str))
            raise SystemExit(1)
        receipt = None
        for _ in range(20):
            receipt = client.getTransactionReceipt(tx_hash)
            if isinstance(receipt, dict) and receipt.get("blockNumber"):
                break
            time.sleep(1)
        if not isinstance(receipt, dict) or not receipt.get("blockNumber"):
            print(json.dumps({"exists": False, "error": "receipt timeout", "tx_hash": tx_hash}, default=str))
            raise SystemExit(1)
        print(
            json.dumps(
                {
                    "exists": True,
                    "tx_hash": tx_hash,
                    "block_number": to_int(receipt.get("blockNumber")),
                    "status": receipt.get("status"),
                    "data_hash": data_hash,
                },
                ensure_ascii=False,
                default=str,
            )
        )
    finally:
        client.finish()


if __name__ == "__main__":
    main()
