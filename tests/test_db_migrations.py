import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from tests.helpers import reload_app_modules


class DatabaseMigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "migrations.db"
        self.database_url = f"sqlite+aiosqlite:///{self.db_path.as_posix()}"
        reload_app_modules(self.database_url)

    def tearDown(self):
        os.environ.pop("DATABASE_URL", None)
        self.tmp.cleanup()

    def test_migration_status_reports_uninitialized_sqlite_database(self):
        from app.db_migrations import migration_status

        status = migration_status(self.database_url)

        self.assertEqual(status.current_revision, "not initialized")
        self.assertNotEqual(status.head_revision, "none")
        self.assertFalse(status.is_current)

    def test_upgrade_database_applies_head_revision(self):
        from app.db_migrations import migration_head, migration_status, upgrade_database

        upgraded = upgrade_database(self.database_url)
        status = migration_status(self.database_url)

        self.assertEqual(upgraded.current_revision, migration_head(self.database_url))
        self.assertTrue(upgraded.is_current)
        self.assertEqual(status.current_revision, upgraded.head_revision)
        self.assertTrue(status.is_current)

    def test_upgrade_bootstraps_existing_unversioned_sqlite_database_and_uses_explicit_url(self):
        from app.db_migrations import upgrade_database

        other_path = Path(self.tmp.name) / "legacy-existing.db"
        other_url = f"sqlite+aiosqlite:///{other_path.as_posix()}"
        with closing(sqlite3.connect(other_path)) as connection, connection:
            connection.executescript(
                """
                CREATE TABLE product_card_drafts (
                    draft_id TEXT PRIMARY KEY,
                    product_id INTEGER NOT NULL,
                    base_version_id TEXT,
                    status VARCHAR(32) NOT NULL,
                    payload_json TEXT NOT NULL,
                    validation_json TEXT,
                    created_by VARCHAR(128),
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    revision INTEGER NOT NULL,
                    comment TEXT
                );
                INSERT INTO product_card_drafts
                    (draft_id, product_id, status, payload_json, created_at, updated_at, revision)
                    VALUES ('legacy-draft', 1, 'draft', '{}', '2026-01-01', '2026-01-01', 1);
                """
            )

        upgraded = upgrade_database(other_url)

        self.assertTrue(upgraded.is_current)
        self.assertTrue(other_path.exists())
        self.assertFalse(self.db_path.exists())
        with closing(sqlite3.connect(other_path)) as connection, connection:
            revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            columns = {row[1] for row in connection.execute("PRAGMA table_info(product_card_drafts)")}
            row = connection.execute(
                "SELECT draft_id, payload_json FROM product_card_drafts WHERE draft_id = 'legacy-draft'"
            ).fetchone()

        self.assertEqual(revision, upgraded.head_revision)
        self.assertTrue({"project_id", "project_product_id"}.issubset(columns))
        self.assertEqual(row, ("legacy-draft", "{}"))

    def test_unversioned_incomplete_schema_is_not_stamped(self):
        from app.db_migrations import current_revision, upgrade_database

        with closing(sqlite3.connect(self.db_path)) as connection, connection:
            connection.executescript(
                """
                CREATE TABLE products (
                    id INTEGER PRIMARY KEY,
                    url_hash VARCHAR(64) NOT NULL,
                    url TEXT NOT NULL,
                    name TEXT
                );
                INSERT INTO products VALUES (1, 'sample', 'https://example.test/1', 'legacy');
                """
            )
        with self.assertRaises((ValueError,)):
            upgrade_database(self.database_url)
        self.assertEqual(current_revision(self.database_url), "not initialized")
        with closing(sqlite3.connect(self.db_path)) as connection:
            self.assertEqual(connection.execute("SELECT name FROM products").fetchone()[0], "legacy")

    def test_direct_alembic_ini_uses_configured_runtime(self):
        from alembic.config import Config

        from alembic import command
        from app.config import PROJECT_ROOT
        from app.db_migrations import current_revision, migration_head

        # Direct Alembic CLI has an ini placeholder, not a path override.
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        command.stamp(config, "head")
        self.assertEqual(current_revision(self.database_url), migration_head(self.database_url))

    def test_non_sqlite_current_revision_is_unknown_without_connection(self):
        from app.db_migrations import current_revision

        revision = current_revision("postgresql+asyncpg://user:pass@localhost/marketmind")

        self.assertEqual(revision, "unknown")
