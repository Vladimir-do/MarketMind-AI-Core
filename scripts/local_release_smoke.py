"""Exercise the native local launcher twice using only disposable fake data."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import socket
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def request(base: str, path: str, payload: dict | None = None) -> tuple[int, bytes]:
    headers = {"Origin": base}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    with HTTP.open(urllib.request.Request(base + path, data=data, headers=headers), timeout=5) as response:
        return response.status, response.read()


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if WINDOWS:
        # Windows CI may have no interactive console. Stop only our child
        # process tree and exercise restart/crash recovery, not Ctrl+C.
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True, timeout=30)
        process.wait(timeout=30)
    else:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            code = process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
            raise
        # Uvicorn may re-raise SIGTERM after completing graceful lifespan shutdown.
        require(code in (0, -signal.SIGTERM), f"Unexpected shutdown exit code {code}")


@contextmanager
def launcher(env: dict[str, str], base: str, log: Path):
    command = ["cmd.exe", "/d", "/c", "start_marketmind.bat"] if WINDOWS else ["bash", "start_marketmind.sh", "--web"]
    with log.open("wb") as stream:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            start_new_session=not WINDOWS,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0,
        )
        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                require(process.poll() is None, f"Launcher died: {process.returncode}")
                try:
                    status, _ = request(base, "/projects")
                    if status == 200:
                        break
                except (OSError, urllib.error.URLError):
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("Web startup timed out")
            yield
        finally:
            stop(process)


def integrity(path: Path) -> None:
    require(path.is_file(), f"Missing database: {path}")
    with closing(sqlite3.connect(path)) as connection:
        require(connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Database integrity check failed")


def main() -> None:
    require(not (ROOT / ".env").exists(), "Run this smoke test only in a clean source release without .env.")
    python = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    require(python.is_file(), "Install into .venv first.")
    # Do not inherit application credentials, proxies or production DB paths.
    safe = {
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "PATHEXT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
        "PROGRAMDATA",
        "LANG",
        "LC_ALL",
    }
    env = {key: value for key, value in os.environ.items() if key.upper() in safe}
    with tempfile.TemporaryDirectory(prefix="marketmind smoke ") as tmp:
        root = Path(tmp)
        runtime = root / "data with spaces"
        wrong_home = root / "unused home"
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        env.update(
            {
                "MARKETMIND_DATA_DIR": str(runtime),
                "MARKETMIND_HOME": str(wrong_home),
                "MARKETMIND_WEB_PORT": str(port),
                "AI_ENABLED": "0",
                "MARKETMIND_MCP_ENABLED": "0",
                "PYTHONUTF8": "1",
                "PYTHONUNBUFFERED": "1",
            }
        )
        try:
            with launcher(env, base, root / "first.log"):
                status, data = request(base, "/api/projects", {"name": "Local release smoke", "marketplace": "ozon"})
                require(status == 201, "Project creation failed")
                project_id = json.loads(data)["project_id"]
                print("First startup, GET /projects and synthetic project creation: OK", flush=True)
            database = runtime / "database" / "marketmind.db"
            integrity(database)
            with launcher(env, base, root / "second.log"):
                status, data = request(base, f"/api/projects/{project_id}")
                require(
                    status == 200 and json.loads(data)["name"] == "Local release smoke", "Project lost after restart"
                )
                require(not wrong_home.exists(), "Legacy DATA_DIR did not take precedence")
                print("Second startup, project persistence and runtime path precedence: OK", flush=True)
            integrity(database)
            backups = list((runtime / "backups").glob("*.db"))
            require(bool(backups), "No startup backup created")
            for backup in backups:
                integrity(backup)
                metadata = json.loads(backup.with_suffix(".db.manifest.json").read_text(encoding="utf-8"))
                require(
                    metadata["sha256"] == hashlib.sha256(backup.read_bytes()).hexdigest(), "Backup checksum mismatch"
                )
                require(metadata["size_bytes"] == backup.stat().st_size, "Backup size mismatch")
            print("Startup backup, checksum and SQLite integrity: OK", flush=True)
            if not WINDOWS:
                for log in (root / "first.log", root / "second.log"):
                    require(
                        "Application shutdown complete" in log.read_text(encoding="utf-8", errors="replace"),
                        "Unverified graceful shutdown",
                    )
            print("Shutdown: Windows process-tree crash recovery" if WINDOWS else "Graceful Linux shutdown: OK")
        except Exception:
            for log in root.glob("*.log"):
                print(f"--- {log.name} ---\n{log.read_text(encoding='utf-8', errors='replace')}")
            raise


if __name__ == "__main__":
    main()
