from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI

from .api.routers import api_routers, test_router
from .auth import TokenCodec
from .database import Base, build_database, ensure_schema
from .evidence import EvidenceBackend, build_evidence_backend
from .photos import default_upload_dir
from .rag import RagEngine
from .runner import install_scheduler


logger = logging.getLogger(__name__)


def create_app(
    database_url: str | None = None,
    backend: EvidenceBackend | None = None,
    jwt_secret: str | None = None,
    enable_test_routes: bool = False,
    upload_dir: str | Path | None = None,
    rag_engine: RagEngine | None = None,
) -> FastAPI:
    database_url = (
        database_url
        or os.environ.get("PLANT_CARE_DB_URL")
        or "sqlite:///./plant_care.db"
    )
    engine, factory = build_database(database_url)
    app = FastAPI(title="Plant Care Minimal Service", version="0.1.0")
    app.state.engine = engine
    app.state.session_factory = factory
    app.state.ledger = backend or build_evidence_backend()
    app.state.upload_dir = (
        Path(upload_dir).resolve() if upload_dir is not None else default_upload_dir()
    )
    app.state.rag_engine = rag_engine
    secret = jwt_secret or os.environ.get("PLANT_CARE_JWT_SECRET")
    if not secret:
        if os.environ.get("PLANT_CARE_ENV", "").lower() == "production":
            raise RuntimeError("PLANT_CARE_JWT_SECRET is required in production")
        secret = "dev-only-change-this-secret-before-deployment"
        logger.warning("using development JWT secret; set PLANT_CARE_JWT_SECRET")
    app.state.token_codec = TokenCodec(secret)
    install_scheduler(app)

    Base.metadata.create_all(engine)
    ensure_schema(engine)

    for router in api_routers:
        app.include_router(router)
    if enable_test_routes:
        app.include_router(test_router)

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:create_app", factory=True, reload=True)
