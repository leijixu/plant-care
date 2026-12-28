from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import evidence as evidence_module
from app.evidence import (
    FiscoCliBackend,
    LocalLedger,
    build_evidence_backend,
)


def make_backend() -> FiscoCliBackend:
    return FiscoCliBackend(
        python_exe="python",
        sdk_dir="sdk",
        bridge_path="bridge.py",
        rpc_url="http://127.0.0.1:8545",
        contract="0xabc",
        abi_path="abi.json",
    )


def test_fisco_write_success(monkeypatch) -> None:
    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout='{"exists": true, "tx_hash": "0xdead", "block_number": 7, "status": "0x0"}',
            stderr="",
        )

    monkeypatch.setattr(evidence_module.subprocess, "run", fake_run)
    receipt = make_backend().write("WORK_ORDER", 1, "a" * 64)
    assert receipt.tx_hash == "0xdead"
    assert receipt.block_number == 7
    assert receipt.simulated is False
    assert receipt.backend == "fisco"


def test_fisco_write_idempotent_and_conflict(monkeypatch) -> None:
    def existing_same(*args, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout='{"exists": true, "same": true, "data_hash": "a", "block_number": 3}',
            stderr="",
        )

    monkeypatch.setattr(evidence_module.subprocess, "run", existing_same)
    receipt = make_backend().write("WORK_ORDER", 1, "a")
    assert receipt.tx_hash == "already-on-chain"
    assert receipt.block_number == 3

    def existing_diff(*args, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout='{"exists": true, "same": false, "data_hash": "b"}',
            stderr="",
        )

    monkeypatch.setattr(evidence_module.subprocess, "run", existing_diff)
    with pytest.raises(RuntimeError):
        make_backend().write("WORK_ORDER", 1, "a")


def test_fisco_read_and_bridge_failure(monkeypatch) -> None:
    def found(*args, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout='{"exists": true, "data_hash": "cafe"}',
            stderr="",
        )

    monkeypatch.setattr(evidence_module.subprocess, "run", found)
    assert make_backend().read_hash("WORK_ORDER", 1) == "cafe"

    def missing(*args, **kwargs):
        return SimpleNamespace(
            returncode=0, stdout='{"exists": false}', stderr=""
        )

    monkeypatch.setattr(evidence_module.subprocess, "run", missing)
    assert make_backend().read_hash("WORK_ORDER", 1) is None

    def broken(*args, **kwargs):
        return SimpleNamespace(returncode=1, stdout="", stderr="rpc down")

    monkeypatch.setattr(evidence_module.subprocess, "run", broken)
    with pytest.raises(RuntimeError):
        make_backend().write("WORK_ORDER", 1, "a")


def test_build_backend_switch(monkeypatch) -> None:
    monkeypatch.delenv("PLANT_CARE_EVIDENCE_BACKEND", raising=False)
    assert isinstance(build_evidence_backend(), LocalLedger)

    monkeypatch.setenv("PLANT_CARE_EVIDENCE_BACKEND", "fisco")
    for key in (
        "PLANT_CARE_FISCO_PYTHON",
        "PLANT_CARE_FISCO_SDK_DIR",
        "PLANT_CARE_FISCO_BRIDGE",
        "PLANT_CARE_FISCO_CONTRACT",
        "PLANT_CARE_FISCO_ABI",
    ):
        monkeypatch.delenv(key, raising=False)
    assert isinstance(build_evidence_backend(), LocalLedger)

    monkeypatch.setenv("PLANT_CARE_FISCO_PYTHON", "python")
    monkeypatch.setenv("PLANT_CARE_FISCO_SDK_DIR", "sdk")
    monkeypatch.setenv("PLANT_CARE_FISCO_BRIDGE", "bridge.py")
    monkeypatch.setenv("PLANT_CARE_FISCO_CONTRACT", "0xabc")
    monkeypatch.setenv("PLANT_CARE_FISCO_ABI", "abi.json")
    backend = build_evidence_backend()
    assert isinstance(backend, FiscoCliBackend)
    assert backend.simulated is False
