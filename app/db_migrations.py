"""Alembic helpers for explicit database schema management."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

from alembic import command
from app.config import DATABASE_URL, PROJECT_ROOT


@dataclass(frozen=True)
class MigrationStatus:
    current_revision: str
    head_revision: str
    is_current: bool

    def to_dict(self) -> dict[str, str | bool]:
        return {
            "current_revision": self.current_revision,
            "head_revision": self.head_revision,
            "is_current": self.is_current,
        }


def alembic_config(database_url: str = DATABASE_URL) -> Config:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    config.attributes["marketmind_database_url"] = database_url
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def migration_head(database_url: str = DATABASE_URL) -> str:
    script = ScriptDirectory.from_config(alembic_config(database_url))
    head = script.get_current_head()
    return str(head or "none")


def _sync_inspection_url(database_url: str) -> str | None:
    if database_url.startswith("sqlite+aiosqlite:///"):
        return f"sqlite:///{database_url.removeprefix('sqlite+aiosqlite:///')}"
    if database_url == "sqlite+aiosqlite://":
        return "sqlite://"
    return None


def current_revision(database_url: str = DATABASE_URL) -> str:
    sync_url = _sync_inspection_url(database_url)
    if sync_url is None:
        return "unknown"
    engine = create_engine(sync_url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(connection)
            revision = context.get_current_revision()
            return str(revision or "not initialized")
    finally:
        engine.dispose()


def migration_status(database_url: str = DATABASE_URL) -> MigrationStatus:
    head = migration_head(database_url)
    current = current_revision(database_url)
    return MigrationStatus(
        current_revision=current,
        head_revision=head,
        is_current=current == head,
    )


def _bootstrap_unversioned_sqlite(url: str, revision: str) -> None:
    if revision != "head":
        raise ValueError("An unversioned local SQLite database can only be bootstrapped to Alembic head")

    from app.database import Base, Database

    def validate_columns(connection):
        inspector = inspect(connection)
        tables = set(inspector.get_table_names())
        missing = []
        for table in Base.metadata.sorted_tables:
            if table.name not in tables:
                missing.append(table.name)
                continue
            actual = {column["name"] for column in inspector.get_columns(table.name)}
            missing.extend(f"{table.name}.{column.name}" for column in table.columns if column.name not in actual)
        if missing:
            raise ValueError(
                "Legacy SQLite schema is incomplete; restore backup or migrate manually: " + ", ".join(missing)
            )

    async def initialize():
        database = Database(database_url=url)
        try:
            await database.init()
            async with database._engine.connect() as connection:
                await connection.run_sync(validate_columns)
        finally:
            await database._engine.dispose()

    asyncio.run(initialize())

    command.stamp(alembic_config(url), revision)


def upgrade_database(database_url: str = DATABASE_URL, revision: str = "head") -> MigrationStatus:
    url = database_url
    if url.startswith("sqlite+aiosqlite:///"):
        path = Path(url.removeprefix("sqlite+aiosqlite:///"))
        path.parent.mkdir(parents=True, exist_ok=True)
        if current_revision(url) == "not initialized":
            _bootstrap_unversioned_sqlite(url, revision)
        else:
            command.upgrade(alembic_config(url), revision)
    else:
        command.upgrade(alembic_config(url), revision)
    return migration_status(url)
