from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def build_database(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def ensure_evidence_photo_hash(engine) -> None:
    """Add the nullable photo_hash column to pre-existing evidence tables.

    This is a temporary compatibility shim until Alembic migrations are wired
    into the project. New databases get the column from create_all().
    """

    inspector = inspect(engine)
    if "evidence" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("evidence")}
    if "photo_hash" in columns:
        return
    with engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE evidence ADD COLUMN photo_hash VARCHAR(64) NULL")
        )


def session_dependency(factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with factory() as session:
        yield session

