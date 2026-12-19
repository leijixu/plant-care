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
    _add_missing_column(
        engine,
        "plant",
        "entry_date",
        "ALTER TABLE plant ADD COLUMN entry_date DATE NULL",
    )
    _add_missing_column(
        engine,
        "plant",
        "position",
        "ALTER TABLE plant ADD COLUMN position VARCHAR(100) NOT NULL DEFAULT ''",
    )
    _add_missing_column(
        engine,
        "work_order",
        "disease_id",
        "ALTER TABLE work_order ADD COLUMN disease_id INT NULL",
    )
    for column, ddl in (
        ("status", "ALTER TABLE evidence ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'confirmed'"),
        ("simulated", "ALTER TABLE evidence ADD COLUMN simulated BOOLEAN NOT NULL DEFAULT 1"),
        ("retry_count", "ALTER TABLE evidence ADD COLUMN retry_count INT NOT NULL DEFAULT 0"),
        ("next_retry_at", "ALTER TABLE evidence ADD COLUMN next_retry_at DATETIME NULL"),
        ("receipt_json", "ALTER TABLE evidence ADD COLUMN receipt_json TEXT NULL"),
        ("last_error", "ALTER TABLE evidence ADD COLUMN last_error VARCHAR(255) NULL"),
    ):
        _add_missing_column(engine, "evidence", column, ddl)
    if engine.dialect.name == "mysql" and "evidence" in inspect(engine).get_table_names():
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE evidence MODIFY COLUMN tx_hash VARCHAR(66) NULL")
            )
            connection.execute(
                text("ALTER TABLE evidence MODIFY COLUMN block_number INT NULL")
            )


def session_dependency(factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with factory() as session:
        yield session

