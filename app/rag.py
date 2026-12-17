from __future__ import annotations

import hashlib
import json
import math
import os
import time
from pathlib import Path
from typing import Any

import jieba
import httpx
import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import DiseaseKb, KbChunk, KbVector, RagIndexState, RagQueryLog


PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("HF_HOME", str(PROJECT_ROOT / ".hf-cache"))
os.environ.setdefault("HF_HUB_CACHE", str(PROJECT_ROOT / ".hf-cache" / "hub"))
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

COLLECTION_NAME = "disease_kb_bge_small_zh_v1"
EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
RRF_K = 60


def tokenize(text: str) -> list[str]:
    return [
        token.strip().lower()
        for token in jieba.lcut_for_search(text)
        if token.strip()
    ]


class HashEmbedder:
    """Deterministic lightweight embedding for tests and offline fallbacks."""

    model_name = "hash-embedding-test"
    collection_name = "disease_kb_hash_v1"
    dimension = 128
    vector_threshold = 0.2

    def encode(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vector = np.zeros(self.dimension, dtype=float)
            tokens = tokenize(text)
            for token in tokens:
                digest = hashlib.md5(token.encode("utf-8")).digest()
                bucket = int.from_bytes(digest[:4], "big") % self.dimension
                vector[bucket] += 1.0
            norm = np.linalg.norm(vector)
            if norm:
                vector /= norm
            vectors.append(vector.tolist())
        return vectors


class BgeEmbedder:
    model_name = EMBEDDING_MODEL
    collection_name = COLLECTION_NAME
    vector_threshold = 0.5

    def __init__(self) -> None:
        self._model = None

    def encode(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        vectors = self._model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vectors.tolist()


class InMemoryVectorStore:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, Any]] = {}

    def reset(self, db: Session | None = None) -> None:
        self.records = {}

    def upsert(
        self,
        db: Session | None,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        for item_id, embedding, document, metadata in zip(
            ids, embeddings, documents, metadatas
        ):
            vector = np.asarray(embedding, dtype=float)
            norm = np.linalg.norm(vector)
            if norm:
                vector /= norm
            self.records[item_id] = {
                "vector": vector,
                "document": document,
                "metadata": metadata,
            }

    def query(
        self,
        db: Session | None,
        embedding: list[float],
        top_k: int,
        species: str | None = None,
    ) -> list[dict[str, Any]]:
        query = np.asarray(embedding, dtype=float)
        norm = np.linalg.norm(query)
        if norm:
            query /= norm
        scored = []
        for item_id, record in self.records.items():
            if species and record["metadata"].get("species") != species:
                continue
            score = float(query @ record["vector"])
            scored.append(
                {
                    "chunk_id": int(record["metadata"]["chunk_id"]),
                    "score": score,
                }
            )
        scored.sort(key=lambda item: item["score"], reverse=True)
        return scored[:top_k]


class ChromaVectorStore:
    def __init__(self, path: str | Path | None = None) -> None:
        import chromadb

        self._client = chromadb.PersistentClient(
            path=str(path or PROJECT_ROOT / "chroma_data")
        )
        self._collection = None

    def reset(self, db: Session | None = None) -> None:
        try:
            self._client.delete_collection(COLLECTION_NAME)
        except Exception:
            pass
        self._collection = self._client.get_or_create_collection(
            COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(
        self,
        db: Session | None,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if self._collection is None:
            self._collection = self._client.get_or_create_collection(
                COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def query(
        self,
        db: Session | None,
        embedding: list[float],
        top_k: int,
        species: str | None = None,
    ) -> list[dict[str, Any]]:
        if self._collection is None:
            self._collection = self._client.get_or_create_collection(
                COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        where = {"species": species} if species else None
        result = self._collection.query(
            query_embeddings=[embedding],
            n_results=top_k,
            where=where,
        )
        ids = result.get("ids", [[]])[0]
        distances = result.get("distances", [[]])[0]
        return [
            {
                "chunk_id": int(item_id),
                "score": float(1 - distance)
                if distance is not None
                else 0.0,
            }
            for item_id, distance in zip(ids, distances)
        ]


class DbVectorStore:
    """Persist embeddings in MySQL and score them in process."""

    def __init__(self) -> None:
        self._cache: tuple[int, np.ndarray, list[int], list[str]] | None = None

    def reset(self, db: Session | None = None) -> None:
        if db is None:
            raise ValueError("DbVectorStore requires a database session")
        db.execute(delete(KbVector))
        self._cache = None

    def upsert(
        self,
        db: Session | None,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if db is None:
            raise ValueError("DbVectorStore requires a database session")
        for item_id, embedding, metadata in zip(ids, embeddings, metadatas):
            vector = np.asarray(embedding, dtype=np.float32)
            db.add(
                KbVector(
                    chunk_id=int(item_id),
                    dim=int(vector.shape[0]),
                    vector=vector.tobytes(),
                    index_version=int(metadata["index_version"]),
                )
            )
        db.flush()
        self._cache = None

    def _load(
        self, db: Session, index_version: int
    ) -> tuple[np.ndarray, list[int], list[str]]:
        rows = db.execute(
            select(KbVector.chunk_id, KbVector.vector, DiseaseKb.species)
            .join(KbChunk, KbChunk.id == KbVector.chunk_id)
            .join(DiseaseKb, DiseaseKb.id == KbChunk.disease_id)
            .where(KbVector.index_version == index_version)
            .order_by(KbVector.chunk_id)
        ).all()
        if not rows:
            return np.zeros((0, 0), dtype=np.float32), [], []
        matrix = np.vstack(
            [np.frombuffer(row[1], dtype=np.float32) for row in rows]
        )
        matrix /= np.maximum(
            np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12
        )
        return (
            matrix,
            [int(row[0]) for row in rows],
            [str(row[2]) for row in rows],
        )

    def query(
        self,
        db: Session | None,
        embedding: list[float],
        top_k: int,
        species: str | None = None,
        index_version: int | None = None,
    ) -> list[dict[str, Any]]:
        if db is None:
            raise ValueError("DbVectorStore requires a database session")
        version = int(index_version or 0)
        if self._cache is None or self._cache[0] != version:
            matrix, chunk_ids, species_list = self._load(db, version)
            self._cache = (version, matrix, chunk_ids, species_list)
        _, matrix, chunk_ids, species_list = self._cache
        if matrix.size == 0:
            return []
        query_vector = np.asarray(embedding, dtype=np.float32)
        query_vector /= max(float(np.linalg.norm(query_vector)), 1e-12)
        scores = matrix @ query_vector
        scored = []
        for position, score in enumerate(scores):
            if species and species_list[position] != species:
                continue
            scored.append(
                {"chunk_id": chunk_ids[position], "score": float(score)}
            )
        scored.sort(key=lambda item: item["score"], reverse=True)
        return scored[:top_k]


def default_vector_store() -> DbVectorStore | ChromaVectorStore:
    kind = os.environ.get("PLANT_CARE_VECTOR_STORE", "mysql").lower()
    if kind == "chroma":
        return ChromaVectorStore()
    return DbVectorStore()


class RagEngine:
    def __init__(
        self,
        embedder: HashEmbedder | BgeEmbedder | None = None,
        vector_store: (
            InMemoryVectorStore | ChromaVectorStore | DbVectorStore | None
        ) = None,
    ) -> None:
        self.embedder = embedder or BgeEmbedder()
        self.vector_store = vector_store or default_vector_store()
        self.bm25: BM25Okapi | None = None
        self.bm25_chunks: list[dict[str, Any]] = []
        self.index_version = 0

    def _state(self, db: Session) -> RagIndexState:
        state = db.get(RagIndexState, 1)
        if state is None:
            state = RagIndexState(id=1, version=0)
            db.add(state)
            db.flush()
        return state

    def rebuild(self, db: Session) -> dict[str, Any]:
        state = self._state(db)
        next_version = int(state.version) + 1
        entries = db.scalars(
            select(DiseaseKb)
            .where(DiseaseKb.status == "enabled")
            .order_by(DiseaseKb.id)
        ).all()

        self.vector_store.reset(db)
        db.execute(delete(KbChunk))
        chunks: list[KbChunk] = []
        for entry in entries:
            sections = [
                ("symptom", f"{entry.name}｜症状：{entry.symptom}"),
                ("cause", f"{entry.name}｜病因：{entry.cause}"),
                ("treatment", f"{entry.name}｜防治：{entry.treatment}"),
            ]
            for section, text in sections:
                if not text.strip():
                    continue
                chunk = KbChunk(
                    disease_id=entry.id,
                    section=section,
                    chunk_text=text,
                    embedding_id=f"d{entry.id}:{section}",
                    embedding_model=self.embedder.model_name,
                    collection_name=self.embedder.collection_name,
                    content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    index_version=next_version,
                )
                db.add(chunk)
                chunks.append(chunk)
        db.flush()

        embeddings = self.embedder.encode([chunk.chunk_text for chunk in chunks])
        self.vector_store.reset(db)
        if chunks:
            self.vector_store.upsert(
                db,
                ids=[str(chunk.id) for chunk in chunks],
                embeddings=embeddings,
                documents=[chunk.chunk_text for chunk in chunks],
                metadatas=[
                    {
                        "chunk_id": chunk.id,
                        "disease_id": chunk.disease_id,
                        "section": chunk.section,
                        "species": db.get(DiseaseKb, chunk.disease_id).species,
                        "index_version": next_version,
                    }
                    for chunk in chunks
                ],
            )
        state.version = next_version
        db.commit()
        self.index_version = next_version
        self._build_bm25(chunks, db)
        return {
            "index_version": next_version,
            "chunks": len(chunks),
            "collection": self.embedder.collection_name,
            "embedding_model": self.embedder.model_name,
        }

    def _build_bm25(self, chunks: list[KbChunk], db: Session) -> None:
        self.bm25_chunks = []
        corpus = []
        for chunk in chunks:
            species = db.get(DiseaseKb, chunk.disease_id).species
            self.bm25_chunks.append(
                {
                    "chunk_id": chunk.id,
                    "disease_id": chunk.disease_id,
                    "section": chunk.section,
                    "text": chunk.chunk_text,
                    "species": species,
                }
            )
            corpus.append(tokenize(chunk.chunk_text))
        self.bm25 = BM25Okapi(corpus) if corpus else None

    def ensure_bm25(self, db: Session) -> None:
        if self.bm25 is not None:
            return
        state = self._state(db)
        self.index_version = int(state.version)
        chunks = db.scalars(
            select(KbChunk)
            .where(KbChunk.index_version == state.version)
            .order_by(KbChunk.id)
        ).all()
        self._build_bm25(chunks, db)

    def query(
        self,
        db: Session,
        user_id: int,
        query: str,
        species: str | None,
        top_k: int = 5,
        candidate_k: int = 20,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        self.ensure_bm25(db)
        top_k = max(1, min(top_k, 20))
        candidate_k = max(top_k, min(candidate_k, 50))
        state = self._state(db)

        vector_hits: list[dict[str, Any]] = []
        bm25_hits: list[dict[str, Any]] = []
        vector_error = None
        bm25_error = None

        try:
            query_vector = self.embedder.encode([query])[0]
            query_kwargs: dict[str, Any] = {}
            if isinstance(self.vector_store, DbVectorStore):
                query_kwargs["index_version"] = int(state.version)
            vector_hits = self.vector_store.query(
                db, query_vector, candidate_k, species, **query_kwargs
            )
            vector_hits = [
                hit
                for hit in vector_hits
                if hit["score"] >= getattr(self.embedder, "vector_threshold", 0.45)
            ]
        except Exception as exc:
            vector_error = str(exc)

        try:
            if self.bm25 is None:
                bm25_hits = []
            else:
                scores = self.bm25.get_scores(tokenize(query))
                ranked = []
                for index, score in enumerate(scores):
                    item = self.bm25_chunks[index]
                    if species and item["species"] != species:
                        continue
                    if score <= 0:
                        continue
                    ranked.append((score, item))
                ranked.sort(key=lambda pair: pair[0], reverse=True)
                bm25_hits = [
                    {"chunk_id": item["chunk_id"], "score": float(score)}
                    for score, item in ranked[:candidate_k]
                ]
        except Exception as exc:
            bm25_error = str(exc)

        fusion: dict[int, float] = {}
        vector_rank: dict[int, int] = {}
        bm25_rank: dict[int, int] = {}
        for rank, hit in enumerate(vector_hits, start=1):
            chunk_id = hit["chunk_id"]
            vector_rank[chunk_id] = rank
            fusion[chunk_id] = fusion.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
        for rank, hit in enumerate(bm25_hits, start=1):
            chunk_id = hit["chunk_id"]
            bm25_rank[chunk_id] = rank
            fusion[chunk_id] = fusion.get(chunk_id, 0.0) + 1 / (RRF_K + rank)

        fused = sorted(fusion.items(), key=lambda pair: pair[1], reverse=True)
        fused_ids = [chunk_id for chunk_id, _ in fused[:top_k]]
        if vector_hits and bm25_hits:
            retrieval_mode = "hybrid"
        elif vector_hits:
            retrieval_mode = "vector_only"
        elif bm25_hits:
            retrieval_mode = "bm25_only"
        else:
            retrieval_mode = "none"
        degraded = bool(vector_error or bm25_error)

        chunks = {
            chunk.id: chunk
            for chunk in db.scalars(
                select(KbChunk).where(KbChunk.id.in_(fused_ids))
            ).all()
        }
        citations = []
        for chunk_id in fused_ids:
            chunk = chunks.get(chunk_id)
            if chunk is None:
                continue
            disease = db.get(DiseaseKb, chunk.disease_id)
            if disease is None:
                continue
            citations.append(
                {
                    "disease_id": disease.id,
                    "name": disease.name,
                    "species": disease.species,
                    "section": chunk.section,
                    "chunk_id": chunk.id,
                    "text": chunk.chunk_text,
                    "vector_rank": vector_rank.get(chunk_id),
                    "bm25_rank": bm25_rank.get(chunk_id),
                    "rrf_score": round(fusion[chunk_id], 6),
                }
            )

        fallback = False
        llm_error: str | None = None
        if not citations:
            answer = "知识库中没有检索到相关内容，请补充知识条目后再试。"
        else:
            generated, llm_error = self._generate_answer(query, citations)
            fallback = generated is None
            answer = generated
            if fallback:
                answer = "根据知识库检索到的内容：\n\n" + "\n\n".join(
                    f"[{item['disease_id']}] {item['name']} · {item['section']}\n{item['text']}"
                    for item in citations
                )

        latency_ms = int((time.perf_counter() - started) * 1000)
        log = RagQueryLog(
            user_id=user_id,
            query_text=query,
            species=species,
            top_k=top_k,
            candidate_k=candidate_k,
            vector_ids=json.dumps(vector_hits, ensure_ascii=False),
            bm25_ids=json.dumps(bm25_hits, ensure_ascii=False),
            fused_ids=json.dumps(fused_ids, ensure_ascii=False),
            retrieval_mode=retrieval_mode,
            fallback=fallback,
            degraded=degraded,
            latency_ms=latency_ms,
            model_name=self.embedder.model_name,
            index_version=int(state.version),
        )
        db.add(log)
        db.commit()
        return {
            "answer": answer,
            "citations": citations,
            "fallback": fallback,
            "degraded": degraded,
            "retrieval_mode": retrieval_mode,
            "fusion": "rrf",
            "embedding_model": self.embedder.model_name,
            "collection": self.embedder.collection_name,
            "index_version": int(state.version),
            "latency_ms": latency_ms,
            "vector_error": vector_error,
            "bm25_error": bm25_error,
            "llm_error": llm_error,
        }

    def _generate_answer(
        self, query: str, citations: list[dict[str, Any]]
    ) -> tuple[str | None, str | None]:
        api_key = os.environ.get("PLANT_CARE_LLM_API_KEY")
        base_url = os.environ.get("PLANT_CARE_LLM_BASE_URL")
        model = os.environ.get("PLANT_CARE_LLM_MODEL", "deepseek-chat")
        if not api_key or not base_url:
            return None, "llm not configured"

        context = "\n\n".join(
            f"[{item['disease_id']}] {item['name']} · {item['section']}\n{item['text']}"
            for item in citations
        )
        try:
            response = httpx.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "temperature": 0.2,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "你是植物养护助手。只能依据给定知识条目回答，"
                                "回答中用 [疾病ID] 标注引用；知识不足时明确说明。"
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"问题：{query}\n\n知识条目：\n{context}",
                        },
                    ],
                },
                timeout=25,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            if not content or not str(content).strip():
                return None, "empty completion"
            return content, None
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:200]
            return None, f"http {exc.response.status_code}: {detail}"
        except Exception as exc:  # noqa: BLE001 - surface reason to caller
            return None, f"{type(exc).__name__}: {str(exc)[:200]}"
