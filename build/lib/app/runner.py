from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
import asyncio
import logging

from fastapi import FastAPI

from .evidence import retry_pending_evidence
from .scheduling import generate_due_tasks, mark_overdue_tasks


logger = logging.getLogger(__name__)
GENERATION_INTERVAL_SECONDS = 24 * 60 * 60
EVIDENCE_RETRY_INTERVAL_SECONDS = 60


async def generation_loop(app: FastAPI) -> None:
    while True:
        try:
            with app.state.session_factory() as db:
                today = datetime.now().date()
                created, advanced = generate_due_tasks(db, today)
                overdue = mark_overdue_tasks(db, today)
            logger.info(
                "daily task generation: created=%s advanced=%s overdue=%s",
                created,
                advanced,
                overdue,
            )
        except Exception:
            logger.exception("daily task generation failed")
        await asyncio.sleep(GENERATION_INTERVAL_SECONDS)


async def evidence_retry_loop(app: FastAPI) -> None:
    while True:
        try:
            with app.state.session_factory() as db:
                result = retry_pending_evidence(db, app.state.ledger)
                db.commit()
            if result["due"]:
                logger.info("evidence retry: %s", result)
        except Exception:
            logger.exception("evidence retry failed")
        await asyncio.sleep(EVIDENCE_RETRY_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    tasks = [
        asyncio.create_task(generation_loop(app)),
        asyncio.create_task(evidence_retry_loop(app)),
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass


def install_scheduler(app: FastAPI) -> None:
    app.router.lifespan_context = lifespan
