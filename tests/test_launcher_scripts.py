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

    def test_schedule_failed_stage_propagates_exit_status(self):
        result, calls, log = self._run_schedule("--update")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--report", calls)
        self.assertIn("Failed stage: Update products:9", log)
        self.assertNotIn("Run completed successfully", result.stdout)
