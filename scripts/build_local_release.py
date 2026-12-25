"""Build a versioned source ZIP from a committed Git tree, never the worktree."""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Include runtime, examples, developer tests and documentation; exclude agent
# session configuration, archival tree listings, and all untracked files.
RELEASE_PATHS = (
    ".env.example",
    ".gitignore",
    ".dockerignore",
    "AGENTS.md",
    "LICENSE",
    "README.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "SPECIFICATION.md",
    "SKILLS.md",
    "SKILL_TRIGGERS.md",
    "ARCHITECTURE_NEXT.md",
    "CONTROL_BUILD_REPORT.md",
    "alembic",
    "alembic.ini",
    "app",
    "docs",
    "examples",
    "frontend",
    "profiles",
    "project_skills",
    "prompts",
    "samples",
    "scripts",
    "templates",
    "tests",
    "tools",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "Dockerfile",
    "docker-compose.yml",
    "mcp_server.py",
    "cloud_wb_function.py",
    "deploy_cloud.py",
    "run.sh",
    "start_marketmind.sh",
    "start_marketmind.bat",
    "start_agent.sh",
    "START_AGENT.bat",
    "START_L1_DEMO.py",
    "start_l1_demo.sh",
    "start_l1_demo.bat",
    "MarketMind Planned Launcher.desktop",
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sha = git("rev-parse", "--verify", f"{args.ref}^{{commit}}").decode().strip()
    version = tomllib.loads(git("show", f"{sha}:pyproject.toml").decode())["project"]["version"]
    args.output.mkdir(parents=True, exist_ok=True)
    archive = args.output.resolve() / f"MarketMind-AI-Core-{version}-local-{sha[:12]}.zip"
    subprocess.run(
        [
            "git",
            "-C",
            str(ROOT),
            "archive",
            "--format=zip",
            "--prefix=MarketMind-AI-Core/",
            f"--output={archive}",
            sha,
            "--",
            *RELEASE_PATHS,
        ],
        check=True,
    )
    with zipfile.ZipFile(archive) as package:
        if package.testzip() is not None:
            raise RuntimeError("Archive CRC validation failed")
        if package.comment.decode() != sha:
            raise RuntimeError("Archive Git commit identifier does not match")
        for path in package.namelist():
            parts = Path(path).parts
            if any(part in {".env", ".venv", "runtime", "__pycache__", "node_modules"} for part in parts):
                raise RuntimeError(f"Unexpected runtime or secret path: {path}")
            if Path(path).suffix.lower() in {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".pfx", ".p12"}:
                raise RuntimeError(f"Unexpected sensitive file type: {path}")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{checksum}  {archive.name}\n", encoding="ascii")
    print(f"Source commit: {sha}\n{archive}\nSHA-256: {checksum}")


if __name__ == "__main__":
    main()
