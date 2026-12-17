from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.main import create_app
from app.models import User
from app.rag import HashEmbedder, InMemoryVectorStore, RagEngine


SECRET = "test-secret-that-is-longer-than-thirty-two-characters"


def make_client(tmp_path: Path) -> TestClient:
    app = create_app(
        f"sqlite:///{tmp_path / 'rag.db'}",
        jwt_secret=SECRET,
        upload_dir=tmp_path / "uploads",
        rag_engine=RagEngine(HashEmbedder(), InMemoryVectorStore()),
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


def seed_knowledge(client: TestClient, admin: dict[str, str]) -> None:
    entries = [
        {
            "species": "绿萝",
            "name": "绿萝叶尖焦枯",
            "symptom": "叶尖发黄、边缘干枯，老叶先出现。",
            "cause": "浇水过多、盆土积水或空气干燥。",
            "treatment": "控制浇水频率，检查排水，保持环境湿度。",
        },
        {
            "species": "发财树",
            "name": "发财树烂根",
            "symptom": "叶片发黄脱落，盆土长期潮湿。",
            "cause": "浇水过多导致根部缺氧腐烂。",
            "treatment": "停止浇水，修剪烂根，换疏松土壤。",
        },
    ]
    for entry in entries:
        response = client.post("/api/disease-kb", json=entry, headers=admin)
        assert response.status_code == 201, response.text


def test_rag_hybrid_query_citations_and_empty_result(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    worker = login(client, "worker", "worker-pass")
    seed_knowledge(client, admin)

    rebuild = client.post("/api/disease-kb/rebuild", headers=admin)
    assert rebuild.status_code == 200, rebuild.text
    assert rebuild.json()["chunks"] == 6
    assert rebuild.json()["index_version"] == 1

    answer = client.post(
        "/api/disease/answer",
        json={"query": "绿萝叶尖发黄怎么办", "species": "绿萝", "top_k": 3},
        headers=worker,
    )
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["retrieval_mode"] == "hybrid"
    assert body["fusion"] == "rrf"
    assert body["fallback"] is True
    assert body["citations"]
    assert body["citations"][0]["name"] == "绿萝叶尖焦枯"
    assert body["citations"][0]["disease_id"] == 1
    assert body["citations"][0]["vector_rank"] is not None
    assert body["citations"][0]["bm25_rank"] is not None

    filtered = client.post(
        "/api/disease/answer",
        json={"query": "叶子发黄烂根", "species": "发财树", "top_k": 3},
        headers=worker,
    )
    assert filtered.status_code == 200
    assert filtered.json()["citations"][0]["name"] == "发财树烂根"

    empty = client.post(
        "/api/disease/answer",
        json={"query": "火星植物光合作用异常", "species": "绿萝"},
        headers=worker,
    )
    assert empty.status_code == 200
    assert empty.json()["retrieval_mode"] == "none"
    assert empty.json()["citations"] == []
    assert "没有检索到" in empty.json()["answer"]


def test_rag_knowledge_crud_permissions_and_rebuild_version(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    worker = login(client, "worker", "worker-pass")

    forbidden = client.post(
        "/api/disease-kb",
        json={
            "species": "绿萝",
            "name": "测试",
            "symptom": "症状",
            "cause": "病因",
            "treatment": "防治",
        },
        headers=worker,
    )
    assert forbidden.status_code == 403

    created = client.post(
        "/api/disease-kb",
        json={
            "species": "绿萝",
            "name": "绿萝叶尖焦枯",
            "symptom": "叶尖发黄",
            "cause": "浇水过多",
            "treatment": "控制浇水",
        },
        headers=admin,
    )
    assert created.status_code == 201
    disease_id = created.json()["id"]

    updated = client.put(
        f"/api/disease-kb/{disease_id}",
        json={
            "species": "绿萝",
            "name": "绿萝叶尖焦枯",
            "symptom": "叶尖发黄、边缘干枯",
            "cause": "浇水过多或空气干燥",
            "treatment": "控制浇水，检查排水",
        },
        headers=admin,
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2
    assert updated.json()["needs_rebuild"] is True

    listed = client.get("/api/disease-kb?species=绿萝", headers=worker)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    assert client.post("/api/disease-kb/rebuild", headers=worker).status_code == 403
    first = client.post("/api/disease-kb/rebuild", headers=admin)
    second = client.post("/api/disease-kb/rebuild", headers=admin)
    assert first.json()["index_version"] == 1
    assert second.json()["index_version"] == 2


def test_llm_generation_and_failure_fallback(
    tmp_path: Path, monkeypatch
) -> None:
    client = make_client(tmp_path)
    admin = login(client, "admin", "admin-pass")
    worker = login(client, "worker", "worker-pass")
    seed_knowledge(client, admin)
    assert client.post("/api/disease-kb/rebuild", headers=admin).status_code == 200

    monkeypatch.setenv("PLANT_CARE_LLM_API_KEY", "test-key")
    monkeypatch.setenv("PLANT_CARE_LLM_BASE_URL", "http://mock.local/v1")
    monkeypatch.setenv("PLANT_CARE_LLM_MODEL", "mock-model")
    captured: dict = {}

    class DummyResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "choices": [{"message": {"content": "建议剪除病叶 [1]"}}]
            }

    def fake_post(url: str, **kwargs) -> DummyResponse:
        captured["url"] = url
        captured["json"] = kwargs["json"]
        captured["headers"] = kwargs["headers"]
        return DummyResponse()

    monkeypatch.setattr("httpx.post", fake_post)
    body = client.post(
        "/api/disease/answer",
        json={"query": "绿萝叶尖发黄", "species": "绿萝"},
        headers=worker,
    ).json()
    assert body["fallback"] is False
    assert body["llm_error"] is None
    assert body["answer"] == "建议剪除病叶 [1]"
    assert captured["url"] == "http://mock.local/v1/chat/completions"
    assert captured["json"]["model"] == "mock-model"
    assert captured["headers"]["Authorization"] == "Bearer test-key"

    def failing_post(url: str, **kwargs) -> None:
        raise RuntimeError("llm down")

    monkeypatch.setattr("httpx.post", failing_post)
    body = client.post(
        "/api/disease/answer",
        json={"query": "绿萝叶尖发黄", "species": "绿萝"},
        headers=worker,
    ).json()
    assert body["fallback"] is True
    assert "RuntimeError" in body["llm_error"]
    assert "根据知识库检索到的内容" in body["answer"]
    assert body["citations"]
