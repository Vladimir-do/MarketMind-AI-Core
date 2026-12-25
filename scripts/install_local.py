"""Install the supported local runtime into the project's own virtual environment."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    if sys.version_info[:2] not in {(3, 11), (3, 12)}:
        raise SystemExit("Install Python 3.11 or 3.12 and run this script again.")
    venv = ROOT / ".venv"
    python = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if venv.exists():
        if not python.is_file():
            raise SystemExit("Existing .venv is incomplete. Move it aside and rerun the installer.")
        subprocess.run(
            [str(python), "-c", "import sys; sys.exit(0 if sys.version_info[:2] in ((3,11),(3,12)) else 1)"],
            check=True,
        )
    else:
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    subprocess.run([str(python), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")], check=True)
    subprocess.run([str(python), "-m", "pip", "check"], check=True)
    print("Local installation complete. Start start_marketmind.bat (Windows) or bash start_marketmind.sh (Linux).")


if __name__ == "__main__":
    main()
