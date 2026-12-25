"""Network-free regressions for scheduled Linux launcher behavior."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "planned_marketmind_run.sh"


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "requires Bash on POSIX")
class ScheduledLauncherTests(unittest.TestCase):
    def _run_schedule(self, failure: str = ""):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            runtime = root / "data with spaces"
            home = root / "incorrect home"
            calls = root / "calls.txt"
            fake = root / "fake-python"
            fake.write_text(
                """#!/usr/bin/env bash
if [[ "$1" == "-c" ]]; then
  printf '%s\\n' "$MARKETMIND_DATA_DIR"
  exit 0
fi
printf '%s\\n' "$*" >> "$TEST_CALLS"
if [[ -n "$TEST_FAILURE" && "$*" == *"$TEST_FAILURE"* ]]; then
  exit 9
fi
""",
                encoding="utf-8",
            )
            fake.chmod(0o700)
            env = {
                **os.environ,
                "MARKETMIND_PYTHON_BIN": str(fake),
                "MARKETMIND_HOME": str(home),
                "MARKETMIND_DATA_DIR": str(runtime),
                "MARKETMIND_SCHEDULE_LOG_DIR": "",
                "TEST_CALLS": str(calls),
                "TEST_FAILURE": failure,
            }
            result = subprocess.run(
                ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=15, check=False
            )
            log_dir = runtime / "logs" / "scheduled"
            logs = list(log_dir.glob("*.log"))
            self.assertEqual(len(logs), 1, result.stdout + result.stderr)
            self.assertFalse(home.exists())
            return result, calls.read_text(encoding="utf-8"), logs[0].read_text(encoding="utf-8")

    def test_schedule_exit_success(self):
        result, calls, log = self._run_schedule()
        self.assertEqual(result.returncode, 0)
        self.assertIn("--report", calls)
        self.assertIn("RESULT: OK", log)

    def test_schedule_backup_failure_prevents_mutation(self):
        result, calls, log = self._run_schedule("backup-if-needed")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("--update", calls)
        self.assertNotIn("--report", calls)
        self.assertIn("RESULT: FAILED", log)

    def test_schedule_migration_failure_prevents_updates_and_reports(self):
        result, calls, log = self._run_schedule("db-upgrade")
        self.assertNotEqual(result.returncode, 0)
        self.assertLess(calls.index("backup-if-needed"), calls.index("db-upgrade"))
        self.assertNotIn("--update", calls)
        self.assertNotIn("--report", calls)
        self.assertIn("Failed stage: Database migration:9", log)

    def test_schedule_failed_stage_propagates_exit_status(self):
        result, calls, log = self._run_schedule("--update")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--report", calls)
        self.assertIn("Failed stage: Update products:9", log)
        self.assertNotIn("Run completed successfully", result.stdout)


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "requires Bash on POSIX")
class NativeWebLauncherTests(unittest.TestCase):
    def test_extracted_launcher_runs_without_executable_bits_and_aborts_on_backup_failure(self):
        source = SCRIPT.parents[1]
        with tempfile.TemporaryDirectory(prefix="release test ") as temp_dir:
            root = Path(temp_dir)
            (root / "scripts").mkdir()
            # Typical ZIP extraction tools do not preserve executable modes.
            for relative in ("start_marketmind.sh", "scripts/marketmind_launcher.sh"):
                destination = root / relative
                destination.write_bytes((source / relative).read_bytes())
                destination.chmod(0o600)
            fake = root / "fake python"
            fake.write_text(
                """#!/usr/bin/env bash
if [[ "$1" == "-c" ]]; then
  printf '%s\\n' "$MARKETMIND_DATA_DIR"
  exit 0
fi
printf '%s\\n' "$*" >> "$TEST_CALLS"
if [[ "$TEST_FAILURE" == "1" && "$*" == *"backup-if-needed"* ]]; then
  exit 9
fi
""",
                encoding="utf-8",
            )
            fake.chmod(0o700)
            calls = root / "calls.txt"
            env = {
                **os.environ,
                "MARKETMIND_PYTHON_BIN": str(fake),
                "MARKETMIND_DATA_DIR": str(root / "test data"),
                "MARKETMIND_WEB_PORT": "12345",
                "TEST_CALLS": str(calls),
            }
            command = ["bash", str(root / "start_marketmind.sh"), "--web"]
            result = subprocess.run(command, env={**env, "TEST_FAILURE": "1"}, capture_output=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("app.main", calls.read_text())
            self.assertNotIn("db-upgrade", calls.read_text())
            calls.unlink()
            result = subprocess.run(command, env={**env, "TEST_FAILURE": "0"}, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0)
            self.assertIn(
                "-m app.runtime_cli init\n-m app.runtime_cli backup-if-needed\n-m app.runtime_cli db-upgrade\n",
                calls.read_text(),
            )
            self.assertIn("-m app.main --web --host 127.0.0.1 --port 12345", calls.read_text())


class WindowsLauncherOrderingTests(unittest.TestCase):
    def test_backup_before_migration_and_migration_before_web_start(self):
        launcher = (SCRIPT.parents[1] / "start_marketmind.bat").read_text(encoding="utf-8")
        backup = launcher.index("-m app.runtime_cli backup-if-needed")
        upgrade = launcher.index("-m app.runtime_cli db-upgrade")
        web = launcher.index("-m app.main --web")
        self.assertLess(backup, upgrade)
        self.assertLess(upgrade, web)
        self.assertIn("exit /b 1", launcher[backup:upgrade])
        self.assertIn("exit /b 1", launcher[upgrade:web])
