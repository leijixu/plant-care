from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def build_database(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_recycle=3600,
    )
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def _add_missing_column(engine, table: str, column: str, ddl: str) -> None:
    inspector = inspect(engine)
    if table not in inspector.get_table_names():
        return
    columns = {item["name"] for item in inspector.get_columns(table)}
    if column in columns:
        return
    with engine.begin() as connection:
        connection.execute(text(ddl))


def ensure_schema(engine) -> None:
    """Temporary compatibility shim until Alembic migrations are wired in."""

    _add_missing_column(
        engine,
        "evidence",
        "photo_hash",
        "ALTER TABLE evidence ADD COLUMN photo_hash VARCHAR(64) NULL",
    )
    _add_missing_column(
        engine,
        "maintenance_task",
        "rework_of_task_id",
        "ALTER TABLE maintenance_task ADD COLUMN rework_of_task_id INT NULL",
    )
    _add_missing_column(
        engine,
        "plant",
        "status",
        "ALTER TABLE plant ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'alive'",
    )


def session_dependency(factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with factory() as session:
        yield session

