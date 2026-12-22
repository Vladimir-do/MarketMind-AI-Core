"""Local backups must not overwrite each other or install corrupt databases."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


def _database(path: Path):
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE original (value TEXT)")
        connection.commit()


def test_rapid_backups_have_distinct_paths(tmp_path):
    from app.backups.service import create_database_backup

    database = tmp_path / "work.db"
    _database(database)
    backups = tmp_path / "backups"
    first = create_database_backup(db_path=database, backups_dir=backups)
    second = create_database_backup(db_path=database, backups_dir=backups)
    assert first["path"] != second["path"]
    assert Path(first["path"]).is_file() and Path(second["path"]).is_file()


def test_corrupt_backup_does_not_replace_database(tmp_path):
    from app.backups.service import BackupError, restore_database_backup

    database = tmp_path / "work.db"
    _database(database)
    original = database.read_bytes()
    backups = tmp_path / "backups"
    backups.mkdir()
    for name, data in (("corrupt.db", b"not sqlite"), ("empty.db", b"")):
        (backups / name).write_bytes(data)
        with pytest.raises(BackupError):
            restore_database_backup(name, confirmation="ВОССТАНОВИТЬ", db_path=database, backups_dir=backups)
        assert database.read_bytes() == original
        assert not list(tmp_path.glob("*.restore_tmp"))


def test_missing_source_does_not_create_empty_backup(tmp_path):
    from app.backups.service import BackupError, create_database_backup

    with pytest.raises(BackupError):
        create_database_backup(db_path=tmp_path / "not-present.db", backups_dir=tmp_path / "backups")
    assert not list((tmp_path / "backups").glob("*.db"))


def _marketmind_database(path: Path):
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE products (id, url_hash, url, name, image_url, first_seen, last_check)")
        connection.execute("CREATE TABLE price_history (id, product_id, price, availability_status, recorded_at)")
        connection.commit()


def test_manifest_detects_modified_valid_sqlite(tmp_path):
    from app.backups.service import BackupError, backup_record, create_database_backup, restore_database_backup

    database = tmp_path / "work.db"
    _marketmind_database(database)
    backups = tmp_path / "backups"
    record = create_database_backup(db_path=database, backups_dir=backups)
    backup = Path(record["path"])
    assert record["manifest_status"] == "verified"
    assert backup_record(backup)["manifest_status"] == "verified"
    with closing(sqlite3.connect(backup)) as conn:
        conn.execute("CREATE TABLE changed (value)")
        conn.commit()
    assert backup_record(backup)["manifest_status"] == "invalid"
    original = database.read_bytes()
    with pytest.raises(BackupError, match="Контрольная сумма"):
        restore_database_backup(backup.name, confirmation="ВОССТАНОВИТЬ", db_path=database, backups_dir=backups)
    assert database.read_bytes() == original


def test_foreign_sqlite_is_refused(tmp_path):
    from app.backups.service import BackupError, restore_database_backup

    database = tmp_path / "work.db"
    _marketmind_database(database)
    backups = tmp_path / "backups"
    backups.mkdir()
    _database(backups / "foreign.db")
    original = database.read_bytes()
    with pytest.raises(BackupError, match="схему"):
        restore_database_backup("foreign.db", confirmation="ВОССТАНОВИТЬ", db_path=database, backups_dir=backups)
    assert database.read_bytes() == original


def test_restore_never_deletes_active_wal(tmp_path):
    from app.backups.service import BackupError, create_database_backup, restore_database_backup

    database = tmp_path / "work.db"
    _marketmind_database(database)
    backups = tmp_path / "backups"
    record = create_database_backup(db_path=database, backups_dir=backups)
    with closing(sqlite3.connect(database)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("INSERT INTO products(id) VALUES (7)")
        conn.commit()
        wal = Path(f"{database}-wal")
        assert wal.is_file()
        with pytest.raises(BackupError, match="журнал"):
            restore_database_backup(record["name"], confirmation="ВОССТАНОВИТЬ", db_path=database, backups_dir=backups)
        assert wal.is_file()
        assert conn.execute("SELECT id FROM products").fetchone() == (7,)


def test_oversized_manifest_is_rejected(tmp_path):
    from app.backups.service import BackupError, backup_record, create_database_backup, restore_database_backup

    database = tmp_path / "work.db"
    _marketmind_database(database)
    backups = tmp_path / "backups"
    record = create_database_backup(db_path=database, backups_dir=backups)
    backup = Path(record["path"])
    manifest = backup.with_suffix(".db.manifest.json")
    manifest.write_bytes(manifest.read_bytes().ljust(8193, b" "))
    assert backup_record(backup)["manifest_status"] == "invalid"
    original = database.read_bytes()
    with pytest.raises(BackupError, match="Контрольная сумма"):
        restore_database_backup(backup.name, confirmation="ВОССТАНОВИТЬ", db_path=database, backups_dir=backups)
    assert database.read_bytes() == original
