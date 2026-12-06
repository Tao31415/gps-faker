import asyncio
import contextlib
import hashlib
import io
import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gps_faker import __version__
from gps_faker.runtime import (
    FAIL,
    OK,
    WARN,
    BANNER,
    LOG,
    ReadableFormatter,
    _parse_version,
    _verify_checksum,
    asset_name,
    check_for_update,
    environment_checks,
    format_checks,
    latest_release,
    startup_banner,
    version_text,
    wait_or_shutdown,
)


class RuntimeTests(unittest.TestCase):
    def test_parse_version_orders_releases(self):
        self.assertEqual(_parse_version("v0.1.0"), (0, 1, 0))
        self.assertGreater(_parse_version("0.2.0"), _parse_version("v0.1.0"))

    def test_version_text_contains_version_and_platform(self):
        text = version_text()
        self.assertIn(__version__, text)
        self.assertIn("Python:", text)

    def test_asset_name_per_platform(self):
        for system, expected in (
            ("Darwin", "gps-macos-arm64"),
            ("Linux", "gps-linux-x86_64"),
            ("Windows", "gps-windows-x86_64.exe"),
        ):
            with self.subTest(system=system):
                with patch("gps_faker.runtime.platform.system", return_value=system):
                    self.assertEqual(asset_name(), expected)

    def test_format_checks_summarizes_failures_and_warnings(self):
        checks = [("系统", OK, "macOS"), ("设备", WARN, "未连接"), ("Python", FAIL, "3.9")]
        text = format_checks(checks)
        self.assertIn("[ OK ] 系统: macOS", text)
        self.assertIn("1 项失败，1 项警告", text)

    def test_startup_banner_prints_art_unless_quiet(self):
        config = {
            "command": "loop",
            "latitude": 1,
            "longitude": 2,
            "interval_ms": 1000,
            "count": 0,
            "gps_file": "gps.json",
        }
        stderr = io.StringIO()
        with patch.object(LOG, "disabled", False), contextlib.redirect_stderr(stderr):
            startup_banner(config)
        self.assertIn(BANNER, stderr.getvalue())

        quiet = io.StringIO()
        with patch.object(LOG, "disabled", True), contextlib.redirect_stderr(quiet):
            startup_banner(config)
        self.assertNotIn("██", quiet.getvalue())

    def test_environment_checks_return_valid_shape(self):
        with patch("gps_faker.runtime._check_devices", return_value=("USB 设备", OK, "1 台设备")):
            checks = environment_checks()
        self.assertTrue(checks)
        for name, status, detail in checks:
            self.assertTrue(name)
            self.assertIn(status, {OK, WARN, FAIL})
            self.assertTrue(detail)

    def test_readable_formatter_is_plain_without_color(self):
        record = logging.LogRecord("gps-faker", logging.INFO, __file__, 1, "hello", (), None)
        text = ReadableFormatter(color=False).format(record)
        self.assertIn("[INFO] hello", text)
        self.assertNotIn("\033[", text)

    def test_wait_or_shutdown_wakes_on_signal(self):
        async def run():
            event = asyncio.Event()
            event.set()
            return await wait_or_shutdown(30, event)

        self.assertTrue(asyncio.run(run()))

    def test_wait_or_shutdown_times_out_without_signal(self):
        async def run():
            return await wait_or_shutdown(0, asyncio.Event())

        self.assertFalse(asyncio.run(run()))

    def test_verify_checksum_accepts_and_rejects(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "gps"
            target.write_bytes(b"binary")
            digest = hashlib.sha256(b"binary").hexdigest()
            _verify_checksum(target, f"{digest}  gps\n", "gps")
            with self.assertRaises(RuntimeError):
                _verify_checksum(target, f"{'0' * 64}  gps\n", "gps")

    def test_latest_release_uses_github_token_when_present(self):
        with patch.dict(os.environ, {"GITHUB_TOKEN": "secret"}), patch(
            "gps_faker.runtime._request_json", return_value={"tag_name": "v9.9.9"}
        ) as request:
            release = latest_release()
        self.assertEqual(release["tag_name"], "v9.9.9")
        request.assert_called_once()
        self.assertEqual(request.call_args.kwargs["token"], "secret")

    def test_latest_release_explains_missing_release(self):
        from urllib.error import HTTPError

        error = HTTPError("https://example.invalid", 404, "Not Found", {}, None)
        with patch("gps_faker.runtime._request_json", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "暂无 Release"):
                latest_release()

    def test_check_for_update_reports_current_version(self):
        release = {"tag_name": f"v{__version__}", "assets": []}
        with patch("gps_faker.runtime.latest_release", return_value=release):
            with contextlib.redirect_stderr(io.StringIO()):
                check_for_update(check_only=True, assume_yes=True)

    def test_run_session_stops_cleanly_on_shutdown(self):
        from gps_faker.location_bridge import run_session

        class Simulator:
            def __init__(self):
                self.locations = []
                self.cleared = False

            async def set(self, latitude, longitude):
                self.locations.append((latitude, longitude))

            async def clear(self):
                self.cleared = True

        simulator = Simulator()

        async def run():
            event = asyncio.Event()
            event.set()
            config = {
                "command": "loop",
                "latitude": 1,
                "longitude": 2,
                "interval_ms": 1,
                "count": 0,
                "_shutdown_event": event,
            }
            with contextlib.redirect_stdout(io.StringIO()):
                await run_session(simulator, config, {}, "test")

        asyncio.run(run())
        self.assertEqual(simulator.locations, [])
        self.assertTrue(simulator.cleared)


if __name__ == "__main__":
    unittest.main()
