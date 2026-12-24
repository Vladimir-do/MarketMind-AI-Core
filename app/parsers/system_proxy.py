"""Explicit opt-in GNOME proxy bypass with a per-user recovery marker.

A desktop proxy change affects other applications. Never change it by default;
a previously interrupted opt-in operation is recoverable on another opt-in.
"""

import os
import shutil
import subprocess
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from app.config import logger

_PROXY_SCHEMA = "org.gnome.system.proxy"
_VALID_MODES = {"none", "manual", "auto"}


def _gsettings_available() -> bool:
    return os.name == "posix" and shutil.which("gsettings") is not None


def _get_mode() -> str | None:
    try:
        result = subprocess.run(
            ["gsettings", "get", _PROXY_SCHEMA, "mode"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    mode = result.stdout.strip().strip("'")
    return mode if mode in _VALID_MODES else None


def _set_mode(mode: str) -> bool:
    if mode not in _VALID_MODES:
        return False
    try:
        result = subprocess.run(
            ["gsettings", "set", _PROXY_SCHEMA, "mode", mode],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _state_directory() -> Path:
    return Path.home() / ".marketmind-system-proxy"


@contextmanager
def _locked_state():
    # GNOME only. Nonblocking OS lock: never queue or block the event loop
    # waiting on another browser/process, including another asyncio loop.
    import fcntl

    directory = _state_directory()
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077:
        raise RuntimeError("System proxy state directory is not private")
    with (directory / "lock").open("a+b") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another MarketMind system proxy operation is active") from None
        try:
            yield directory / "original-mode"
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _recover(marker: Path) -> None:
    if not marker.exists():
        return
    original = marker.read_text(encoding="utf-8").strip()
    if original not in {"manual", "auto"}:
        raise RuntimeError("Invalid system proxy recovery marker")
    current = _get_mode()
    if current is None:
        raise RuntimeError("Cannot determine current system proxy mode")
    # Do not undo a desktop proxy change independently made by the operator.
    if current == "none" and not _set_mode(original):
        raise RuntimeError("Cannot restore system proxy; recovery marker retained")
    marker.unlink()


@asynccontextmanager
async def bypass_system_proxy():
    """Only explicit opt-in permits host settings mutations."""
    if os.getenv("MARKETMIND_BYPASS_SYSTEM_PROXY", "").strip() != "1" or not _gsettings_available():
        yield
        return

    with _locked_state() as marker:
        _recover(marker)
        original = _get_mode()
        if original is None:
            raise RuntimeError("Cannot determine current system proxy mode")
        if original == "none":
            yield
            return
        # Persist original state before mutation; a failure to write is safe.
        with marker.open("x", encoding="utf-8") as stream:
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            if not _set_mode("none"):
                raise RuntimeError("Cannot disable system proxy")
            yield
        finally:
            try:
                _recover(marker)
            except RuntimeError:
                logger.error("System proxy recovery failed; recovery marker retained")
                raise
