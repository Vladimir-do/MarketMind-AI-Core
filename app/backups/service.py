"""SQLite backup and restore service for local production mode."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.runtime_paths import ensure_runtime_layout, sqlite_database_path


class BackupError(ValueError):
    """Backup or restore failed."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + ".manifest.json")


def _manifest_status(path: Path, checksum: str, size: int) -> str:
    manifest_path = _manifest_path(path)
    if not manifest_path.exists():
        return "legacy"
    try:
        # Metadata is tiny; reject unexpectedly large or malformed manifests.
        with manifest_path.open("rb") as handle:
            raw = handle.read(8193)
        if len(raw) > 8192:
            return "invalid"
        metadata = json.loads(raw)
        if (
            metadata["version"] == 1
            and metadata["name"] == path.name
            and metadata["sha256"] == checksum
            and metadata["size_bytes"] == size
        ):
            return "verified"
    except (OSError, ValueError, UnicodeError, KeyError, TypeError):
        pass
    return "invalid"


def _write_manifest(path: Path, record: dict) -> None:
    temporary = path.with_name(path.name + ".manifest.tmp")
    try:
        temporary.write_text(
            json.dumps(
                {
                    "version": 1,
                    "name": path.name,
                    "sha256": record["checksum"],
                    "size_bytes": record["size_bytes"],
                    "created_at": record["created_at"],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.replace(temporary, _manifest_path(path))
    finally:
        temporary.unlink(missing_ok=True)


def _assert_quiescent(path: Path) -> None:
    # Never unlink journals belonging to another process. A remaining journal
    # requires operator recovery/checkpointing before an offline file swap.
    if any(Path(f"{path}{suffix}").exists() for suffix in ("-wal", "-shm", "-journal")):
        raise BackupError(
            "База данных используется или содержит журнал. Остановите другие процессы и повторите восстановление."
        )


def _validate_schema(connection: sqlite3.Connection) -> None:
    required = {
        "products": {"id", "url_hash", "url", "name", "image_url", "first_seen", "last_check"},
        "price_history": {"id", "product_id", "price", "availability_status", "recorded_at"},
    }
    for table, columns in required.items():
        kind = connection.execute("SELECT type FROM sqlite_master WHERE name = ?", (table,)).fetchone()
        actual = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
        if kind != ("table",) or not columns.issubset(actual):
            raise BackupError("Резервная копия не содержит ожидаемую схему MarketMind AI")


def create_database_backup(
    *, reason: str = "manual", db_path: Path | None = None, backups_dir: Path | None = None
) -> dict:
    source = db_path or sqlite_database_path()
    if source is None:
        raise BackupError("Поддерживается только SQLite backup")
    layout = ensure_runtime_layout()
    target_dir = backups_dir or layout.backups_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
    safe_reason = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in reason)[:40] or "backup"
    if not source.is_file():
        raise BackupError("Исходная база данных не найдена")
    target = target_dir / f"marketmind_{timestamp}_{safe_reason}_{uuid.uuid4().hex[:8]}.db"
    temporary = target.with_suffix(".db.tmp")
    try:
        with (
            closing(sqlite3.connect(source.resolve().as_uri() + "?mode=rw", uri=True)) as src,
            closing(sqlite3.connect(temporary)) as dst,
        ):
            src.backup(dst)
        os.replace(temporary, target)
        record = backup_record(target)
        _write_manifest(target, record)
        record["manifest_status"] = "verified"
        return record
    except BaseException:
        target.unlink(missing_ok=True)
        _manifest_path(target).unlink(missing_ok=True)
        raise
    finally:
        temporary.unlink(missing_ok=True)


def create_backup_if_database_exists(*, reason: str = "startup") -> dict | None:
    db_path = sqlite_database_path()
    if db_path is None or not db_path.exists():
        return None
    return create_database_backup(reason=reason, db_path=db_path)


def backup_record(path: Path) -> dict:
    stat = path.stat()
    checksum = sha256_file(path)
    return {
        "name": path.name,
        "path": str(path),
        "size_bytes": stat.st_size,
        "created_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
        "checksum": checksum,
        "manifest_status": _manifest_status(path, checksum, stat.st_size),
    }


def restore_database_backup(
    backup_name: str, *, confirmation: str, db_path: Path | None = None, backups_dir: Path | None = None
) -> dict:
    if confirmation != "ВОССТАНОВИТЬ":
        raise BackupError("Для восстановления введите ВОССТАНОВИТЬ")
    target_db = db_path or sqlite_database_path()
    if target_db is None:
        raise BackupError("Поддерживается только SQLite restore")
    layout = ensure_runtime_layout()
    source_dir = backups_dir or layout.backups_dir
    backup_path = source_dir / Path(backup_name).name
    if (
        Path(backup_name).name != backup_name
        or backup_path.suffix.lower() != ".db"
        or backup_path.resolve().parent != source_dir.resolve()
        or not backup_path.is_file()
    ):
        raise BackupError("Резервная копия не найдена")
    target_db.parent.mkdir(parents=True, exist_ok=True)
    _assert_quiescent(target_db)
    # Copy into a temp file first, then atomically swap it into place.
    # A concurrent connection that already has target_db open keeps seeing a
    # fully-consistent file (old or new) at every instant this way -- an
    # in-place shutil.copy2() straight onto the live path could expose a
    # partially-overwritten file to any reader active during the copy.
    tmp_path = target_db.with_name(f"{target_db.name}.{uuid.uuid4().hex}.restore_tmp")
    try:
        shutil.copy2(backup_path, tmp_path)
        if tmp_path.stat().st_size == 0:
            raise BackupError("Резервная копия пуста")
        checksum = sha256_file(tmp_path)
        if _manifest_status(backup_path, checksum, tmp_path.stat().st_size) == "invalid":
            raise BackupError("Контрольная сумма резервной копии не совпадает с манифестом")
        try:
            # Switch the validated *copy* to rollback-journal mode, so the
            # restored file does not depend on a separate WAL sidecar.
            with closing(sqlite3.connect(tmp_path)) as check:
                rows = check.execute("PRAGMA quick_check").fetchall()
                _validate_schema(check)
                mode = check.execute("PRAGMA journal_mode=DELETE").fetchone()
                if mode != ("delete",):
                    raise BackupError("Не удалось подготовить резервную копию к восстановлению")
        except sqlite3.DatabaseError as exc:
            raise BackupError("Резервная копия повреждена") from exc
        if rows != [("ok",)]:
            raise BackupError("Резервная копия не прошла проверку целостности")
        protective = (
            create_database_backup(reason="pre_restore", db_path=target_db, backups_dir=source_dir)
            if target_db.is_file()
            else None
        )
        _assert_quiescent(target_db)
        os.replace(tmp_path, target_db)
    finally:
        tmp_path.unlink(missing_ok=True)
        for suffix in ("-wal", "-shm", "-journal"):
            Path(f"{tmp_path}{suffix}").unlink(missing_ok=True)
    restored = backup_record(target_db)
    return {"restored": restored, "protective_backup": protective}
