from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi import Request
from sqlalchemy.orm import Session

from ..database import session_dependency
from ..evidence import EvidenceBackend
from ..rag import RagEngine


def get_session(request: Request) -> Generator[Session, None, None]:
    yield from session_dependency(request.app.state.session_factory)


def get_ledger(request: Request) -> EvidenceBackend:
    return request.app.state.ledger


def get_upload_dir(request: Request) -> Path:
    return request.app.state.upload_dir


def get_rag_engine(request: Request) -> RagEngine:
    state = request.app.state
    if state.rag_engine is None:
        state.rag_engine = RagEngine()
    return state.rag_engine
