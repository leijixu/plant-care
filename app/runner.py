from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import asyncio
import logging

from fastapi import FastAPI

from .scheduling import generate_due_tasks, mark_overdue_tasks


logger = logging.getLogger(__name__)
GENERATION_INTERVAL_SECONDS = 24 * 60 * 60


async def generation_loop(app: FastAPI) -> None:
    while True:
        try:
            with app.state.session_factory() as db:
                today = datetime.now(timezone.utc).date()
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


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(generation_loop(app))
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


def install_scheduler(app: FastAPI) -> None:
    app.router.lifespan_context = lifespan
