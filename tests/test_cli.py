import contextlib
import io
import sys
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import AsyncMock, patch

from gps_faker import cli


class CliTests(unittest.TestCase):
    def test_defaults_to_loop_with_dynamic_gps_json(self):
        args = cli.parse_args([])

        self.assertEqual(args.command, "loop")
        self.assertEqual(args.lat, 30.489749)
        self.assertEqual(args.lng, 114.464684)
        self.assertEqual(args.interval, 1000)
        self.assertEqual(args.count, 0)
        self.assertIsNone(args.udid)
        self.assertIsNotNone(args.gps_file)
        self.assertTrue(args.gps_file.endswith("gps.json"))

    def test_explicit_gps_file_overrides_default(self):
        default = str(Path("app") / "gps.json")
        with patch.object(cli, "default_gps_file", return_value=default):
            args = cli.parse_args(["--gps-file", "custom.json"])

        self.assertEqual(args.gps_file, "custom.json")

    def test_explicit_coordinates_disable_default_file(self):
        default = str(Path("app") / "gps.json")
        with patch.object(cli, "default_gps_file", return_value=default):
            args = cli.parse_args(["--lat", "31.1", "--lng", "121.2"])

        self.assertIsNone(args.gps_file)
        self.assertEqual(args.lat, 31.1)
        self.assertEqual(args.lng, 121.2)

    def test_default_gps_file_uses_executable_when_frozen(self):
        exe = str(Path.cwd() / "gps.exe")
        with patch.object(cli.sys, "frozen", True, create=True):
            with patch.object(cli.sys, "executable", exe):
                self.assertEqual(cli.default_gps_file(), str(Path.cwd() / "gps.json"))

    def test_accepts_dynamic_gps_file_and_count(self):
        args = cli.parse_args(["--gps-file", "gps.txt", "--count", "2"])

        self.assertEqual(args.command, "loop")
        self.assertEqual(args.gps_file, "gps.txt")
        self.assertEqual(args.count, 2)

    def test_rejects_out_of_range_latitude(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                cli.parse_args(["--lat", "91"])

        self.assertEqual(raised.exception.code, 2)

    def test_rejects_out_of_range_longitude(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                cli.parse_args(["--lng", "-181"])

        self.assertEqual(raised.exception.code, 2)

    def test_rejects_invalid_interval_and_count(self):
        for argv in (["--interval", "0"], ["--count", "-1"]):
            with self.subTest(argv=argv):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as raised:
                        cli.parse_args(argv)
                self.assertEqual(raised.exception.code, 2)

    def test_build_config_uses_bridge_schema(self):
        args = Namespace(
            command="loop",
            lat=30.1,
            lng=114.2,
            interval=250,
            count=3,
            udid="device-1",
            gps_file="gps.txt",
        )

        self.assertEqual(
            cli.build_config(args),
            {
                "command": "loop",
                "latitude": 30.1,
                "longitude": 114.2,
                "interval_ms": 250,
                "count": 3,
                "udid": "device-1",
                "gps_file": "gps.txt",
            },
        )

    def test_configure_console_sets_utf8(self):
        stream = io.TextIOWrapper(io.BytesIO(), encoding="latin-1")
        with patch.object(cli.sys, "stdout", stream):
            cli.configure_console()

        self.assertEqual(stream.encoding.lower(), "utf-8")

    def test_main_passes_parsed_config_to_bridge(self):
        bridge = AsyncMock()
        with patch.object(cli, "run_bridge", bridge):
            with patch.object(sys, "argv", ["gps", "info"]):
                cli.main()

        bridge.assert_awaited_once()
        config = bridge.await_args.args[0]
        self.assertEqual(config["command"], "info")
        self.assertEqual(config["latitude"], 30.489749)
        self.assertEqual(config["longitude"], 114.464684)


if __name__ == "__main__":
    unittest.main()
