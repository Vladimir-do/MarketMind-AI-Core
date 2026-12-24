import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.parsers.system_proxy import bypass_system_proxy


@unittest.skipUnless(os.name == "posix", "GNOME proxy settings are POSIX-only")
class BypassSystemProxyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app.parsers import system_proxy

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.mode = "manual"
        self.calls = []
        self.fail_restore = False

        def get_mode():
            return self.mode

        def set_mode(mode):
            self.calls.append(mode)
            if self.fail_restore and mode == "manual":
                return False
            self.mode = mode
            return True

        for patcher in (
            patch.dict(os.environ, {"MARKETMIND_BYPASS_SYSTEM_PROXY": "1"}),
            patch.object(system_proxy, "_state_directory", return_value=self.directory),
            patch.object(system_proxy, "_gsettings_available", return_value=True),
            patch.object(system_proxy, "_get_mode", side_effect=get_mode),
            patch.object(system_proxy, "_set_mode", side_effect=set_mode),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    async def test_default_does_not_change_desktop_settings(self):
        with patch.dict(os.environ, {"MARKETMIND_BYPASS_SYSTEM_PROXY": "0"}):
            async with bypass_system_proxy():
                self.assertEqual(self.mode, "manual")
        self.assertEqual(self.calls, [])
        self.assertFalse((self.directory / "lock").exists())

    async def test_disables_and_restores_manual_proxy(self):
        async with bypass_system_proxy():
            self.assertEqual(self.mode, "none")
            self.assertEqual((self.directory / "original-mode").read_text(), "manual")
        self.assertEqual(self.calls, ["none", "manual"])
        self.assertFalse((self.directory / "original-mode").exists())

    async def test_noop_when_proxy_already_none(self):
        self.mode = "none"
        async with bypass_system_proxy():
            pass
        self.assertEqual(self.calls, [])

    async def test_noop_when_gsettings_unavailable(self):
        with patch("app.parsers.system_proxy._gsettings_available", return_value=False):
            async with bypass_system_proxy():
                pass
        self.assertEqual(self.calls, [])

    async def test_restores_proxy_even_on_exception(self):
        with self.assertRaises(ValueError):
            async with bypass_system_proxy():
                raise ValueError("boom")
        self.assertEqual(self.calls, ["none", "manual"])

    async def test_recovery_after_failed_restore(self):
        self.fail_restore = True
        with self.assertRaises(RuntimeError):
            async with bypass_system_proxy():
                pass
        self.assertTrue((self.directory / "original-mode").exists())
        self.fail_restore = False
        async with bypass_system_proxy():
            self.assertEqual(self.mode, "none")
        self.assertEqual(self.mode, "manual")
        self.assertFalse((self.directory / "original-mode").exists())

    async def test_does_not_overwrite_operator_change(self):
        async with bypass_system_proxy():
            self.mode = "auto"
        self.assertEqual(self.mode, "auto")
        self.assertEqual(self.calls, ["none"])

    async def test_concurrent_operation_is_rejected(self):
        async with bypass_system_proxy():
            with self.assertRaises(RuntimeError):
                async with bypass_system_proxy():
                    self.fail("overlapping operation accepted")
        self.assertEqual(self.mode, "manual")
