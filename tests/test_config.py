import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config import _database_url_from_env, _normalize_proxy


class ConfigTests(unittest.TestCase):
    def test_env_example_does_not_contain_telegram_bot_token(self):
        env_example = Path(__file__).resolve().parent.parent / ".env.example"
        text = env_example.read_text(encoding="utf-8")

        self.assertNotRegex(text, re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b"))

    def test_normalize_proxy_ignores_placeholder(self):
        self.assertEqual(_normalize_proxy("http://user:pass@ip:port"), "")

    def test_normalize_proxy_ignores_malformed_values(self):
        self.assertEqual(_normalize_proxy("not-a-url"), "")
        self.assertEqual(_normalize_proxy("http://127.0.0.1"), "")
        self.assertEqual(_normalize_proxy("http://user:pass@127.0.0.1:port"), "")

    def test_normalize_proxy_keeps_real_proxy(self):
        self.assertEqual(
            _normalize_proxy("http://user:pass@127.0.0.1:8080"),
            "http://user:pass@127.0.0.1:8080",
        )

    def test_empty_database_url_uses_sqlite_default(self):
        with patch.dict("os.environ", {"DATABASE_URL": ""}):
            self.assertTrue(_database_url_from_env().startswith("sqlite+aiosqlite:///"))

    def test_legacy_sqlite_url_is_upgraded_to_async_driver(self):
        with patch.dict("os.environ", {"DATABASE_URL": "sqlite:///local.db"}):
            self.assertEqual(_database_url_from_env(), "sqlite+aiosqlite:///local.db")

    def test_postgresql_database_url_is_preserved(self):
        url = "postgresql+asyncpg://user:pass@localhost/marketmind"
        with patch.dict("os.environ", {"DATABASE_URL": url}):
            self.assertEqual(_database_url_from_env(), url)

    def test_config_proxy_ignores_placeholder_env(self):
        with patch.dict(
            "os.environ",
            {
                "PROXY": "http://user:pass@ip:port",
                "PARSER_PROXY": "",
                "COMMON_PROXY": "",
                "TELEGRAM_API_PROXY": "",
                "TELEGRAM_PROXY": "",
            },
        ):
            import importlib

            import app.config

            config = importlib.reload(app.config)

        self.assertEqual(config.PROXY, "")
        self.assertEqual(config.PARSER_PROXY, "")
        self.assertEqual(config.COMMON_PROXY, "")

    def test_legacy_proxy_is_parser_only_not_telegram(self):
        with patch.dict(
            "os.environ",
            {
                "PROXY": "http://user:pass@127.0.0.1:8080",
                "COMMON_PROXY": "",
                "PARSER_PROXY": "",
                "TELEGRAM_API_PROXY": "",
                "TELEGRAM_PROXY": "",
            },
        ):
            import importlib

            import app.config

            config = importlib.reload(app.config)

        self.assertEqual(config.PARSER_PROXY, "http://user:pass@127.0.0.1:8080")
        self.assertEqual(config.PROXY, "http://user:pass@127.0.0.1:8080")
        self.assertEqual(config.TELEGRAM_PROXY, "")

    def test_telegram_proxy_prefers_specific_env(self):
        with patch.dict(
            "os.environ",
            {
                "PROXY": "http://user:pass@127.0.0.1:8080",
                "TELEGRAM_API_PROXY": "",
                "TELEGRAM_PROXY": "socks5://user:pass@127.0.0.1:1080",
            },
        ):
            import importlib

            import app.config

            config = importlib.reload(app.config)

        self.assertEqual(config.TELEGRAM_PROXY, "socks5://user:pass@127.0.0.1:1080")

    def test_telegram_proxy_prefers_api_proxy_alias(self):
        with patch.dict(
            "os.environ",
            {
                "PROXY": "http://user:pass@127.0.0.1:8080",
                "TELEGRAM_API_PROXY": "socks5://127.0.0.1:1080",
                "TELEGRAM_PROXY": "socks5://127.0.0.1:1081",
            },
        ):
            import importlib

            import app.config

            config = importlib.reload(app.config)

        self.assertEqual(config.TELEGRAM_PROXY, "socks5://127.0.0.1:1080")

    def test_parser_proxy_prefers_parser_proxy_over_common_proxy(self):
        with patch.dict(
            "os.environ",
            {
                "PARSER_PROXY": "http://user:pass@127.0.0.1:8082",
                "COMMON_PROXY": "http://user:pass@127.0.0.1:8080",
                "TELEGRAM_API_PROXY": "",
                "TELEGRAM_PROXY": "",
            },
        ):
            import importlib

            import app.config

            config = importlib.reload(app.config)

        self.assertEqual(config.PARSER_PROXY, "http://user:pass@127.0.0.1:8082")
        self.assertEqual(config.PROXY, "http://user:pass@127.0.0.1:8082")

    def test_telegram_proxy_falls_back_to_common_proxy(self):
        with patch.dict(
            "os.environ",
            {
                "COMMON_PROXY": "http://user:pass@127.0.0.1:8080",
                "PARSER_PROXY": "",
                "PROXY": "",
                "TELEGRAM_API_PROXY": "",
                "TELEGRAM_PROXY": "",
            },
        ):
            import importlib

            import app.config

            config = importlib.reload(app.config)

        self.assertEqual(config.TELEGRAM_PROXY, "http://user:pass@127.0.0.1:8080")

    def test_telegram_proxy_does_not_fall_back_to_standard_proxy_env(self):
        with patch.dict(
            "os.environ",
            {
                "PROXY": "",
                "COMMON_PROXY": "",
                "TELEGRAM_API_PROXY": "",
                "TELEGRAM_PROXY": "",
                "HTTPS_PROXY": "http://user:pass@127.0.0.1:8081",
                "HTTP_PROXY": "",
                "ALL_PROXY": "",
            },
        ):
            import importlib

            import app.config

            config = importlib.reload(app.config)

        self.assertEqual(config.COMMON_PROXY, "")
        self.assertEqual(config.TELEGRAM_PROXY, "")


class RuntimePathConfigTests(unittest.TestCase):
    def test_runtime_directory_failure_is_not_silently_redirected(self):
        import app.config as config

        with (
            patch.dict("os.environ", {"MARKETMIND_DATA_DIR": "", "MARKETMIND_HOME": ""}, clear=False),
            patch.object(config, "_is_writable_dir", return_value=False),
            self.assertRaisesRegex(RuntimeError, "неожиданном временном каталоге"),
        ):
            config._runtime_data_dir()

    def test_runtime_directory_uses_explicit_writable_override(self):
        import app.config as config

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                "os.environ",
                {"MARKETMIND_DATA_DIR": "", "MARKETMIND_HOME": tmp},
                clear=False,
            ),
        ):
            self.assertEqual(config._runtime_data_dir(), Path(tmp))

    def test_marketmind_home_is_preferred_runtime_root(self):
        import app.config as config

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                "os.environ",
                {"MARKETMIND_HOME": tmp, "MARKETMIND_DATA_DIR": ""},
                clear=False,
            ),
        ):
            self.assertEqual(config._runtime_data_dir(), Path(tmp))

    def test_blank_log_file_uses_runtime_logs(self):
        import importlib

        import app.config as config

        try:
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.dict("os.environ", {"MARKETMIND_HOME": tmp, "MARKETMIND_DATA_DIR": "", "LOG_FILE": ""}),
            ):
                reloaded = importlib.reload(config)
                self.assertEqual(Path(reloaded.LOG_FILE), Path(tmp) / "logs" / "parser.log")
        finally:
            importlib.reload(config)

    def test_legacy_data_dir_overrides_marketmind_home(self):
        import app.config as config

        with (
            tempfile.TemporaryDirectory() as tmp_home,
            tempfile.TemporaryDirectory() as tmp_data,
            patch.dict(
                "os.environ",
                {"MARKETMIND_HOME": tmp_home, "MARKETMIND_DATA_DIR": tmp_data},
                clear=False,
            ),
        ):
            self.assertEqual(config._runtime_data_dir(), Path(tmp_data))
