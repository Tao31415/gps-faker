import asyncio
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


pymobiledevice3 = types.ModuleType("pymobiledevice3")
pymobiledevice3.usbmux = types.SimpleNamespace()
exceptions = types.ModuleType("pymobiledevice3.exceptions")
exceptions.InvalidServiceError = type("InvalidServiceError", (Exception,), {})
exceptions.MissingValueError = type("MissingValueError", (Exception,), {})
lockdown = types.ModuleType("pymobiledevice3.lockdown")
lockdown.create_using_usbmux = lambda *args, **kwargs: None
packaging = types.ModuleType("packaging")
version = types.ModuleType("packaging.version")
version.Version = lambda value: types.SimpleNamespace(major=int(value.split(".")[0]))
sys.modules.update(
    {
        "pymobiledevice3": pymobiledevice3,
        "pymobiledevice3.exceptions": exceptions,
        "pymobiledevice3.lockdown": lockdown,
        "packaging": packaging,
        "packaging.version": version,
    }
)

spec = importlib.util.spec_from_file_location(
    "location_bridge", Path(__file__).with_name("location_bridge.py")
)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class FakeSimulator:
    def __init__(self):
        self.locations = []
        self.cleared = False

    async def set(self, latitude, longitude):
        self.locations.append((latitude, longitude))

    async def clear(self):
        self.cleared = True


class DynamicGpsTests(unittest.TestCase):
    def test_session_reads_coordinates_from_gps_file(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                gps_file = Path(directory) / "gps.txt"
                gps_file.write_text(
                    json.dumps({"lat": 30.123456, "lng": 114.654321}),
                    encoding="utf-8",
                )
                simulator = FakeSimulator()
                config = {
                    "command": "loop",
                    "latitude": 1,
                    "longitude": 2,
                    "interval_ms": 1,
                    "count": 1,
                    "gps_file": str(gps_file),
                }

                with patch("random.randint", side_effect=[0, 0, 0, 0, 0, 0, 0, 0]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        await bridge.run_session(simulator, config, {}, "test")

                self.assertEqual(
                    simulator.locations, [(30.1234560000, 114.6543210000)]
                )
                self.assertTrue(simulator.cleared)

        asyncio.run(run())

    def test_session_keeps_static_coordinates_without_gps_file(self):
        async def run():
            simulator = FakeSimulator()
            config = {
                "command": "loop",
                "latitude": 1,
                "longitude": 2,
                "interval_ms": 1,
                "count": 1,
            }

            with contextlib.redirect_stdout(io.StringIO()):
                await bridge.run_session(simulator, config, {}, "test")

            self.assertEqual(simulator.locations, [(1.0, 2.0)])

        asyncio.run(run())

    def test_session_retries_invalid_file_until_valid(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                gps_file = Path(directory) / "gps.txt"
                gps_file.write_text("{", encoding="utf-8")
                simulator = FakeSimulator()
                config = {
                    "command": "loop",
                    "latitude": 1,
                    "longitude": 2,
                    "interval_ms": 10,
                    "count": 1,
                    "gps_file": str(gps_file),
                }

                with patch("random.randint", side_effect=[0] * 18):
                    with contextlib.redirect_stdout(io.StringIO()):
                        task = asyncio.create_task(bridge.run_session(simulator, config, {}, "test"))
                        await asyncio.sleep(0.035)
                        gps_file.write_text(
                            json.dumps({"lat": 31.5, "lng": 113.5}), encoding="utf-8"
                        )
                        await task

                self.assertEqual(
                    simulator.locations, [(31.5000000000, 113.5000000000)]
                )

        asyncio.run(run())

    def test_read_gps_file_randomizes_to_ten_decimal_places(self):
        with tempfile.TemporaryDirectory() as directory:
            gps_file = Path(directory) / "gps.json"
            gps_file.write_text(
                json.dumps({"lat": 30.605968, "lng": 114.26574}), encoding="utf-8"
            )

            with patch(
                "random.randint", side_effect=[0, 0, 0, 1, 0, 0, 0, 0, 2]
            ):
                coordinates = bridge.read_gps_file(str(gps_file))

            self.assertEqual(coordinates, (30.6059680001, 114.2657400002))

    def test_read_gps_file_randomizes_on_every_read(self):
        with tempfile.TemporaryDirectory() as directory:
            gps_file = Path(directory) / "gps.json"
            gps_file.write_text(
                json.dumps({"lat": 30.605968, "lng": 114.26574}), encoding="utf-8"
            )

            with patch("random.randint", side_effect=[1, 1, 1, 1, 1, 1, 1, 1, 1]):
                first = bridge.read_gps_file(str(gps_file))
            with patch("random.randint", side_effect=[2, 2, 2, 2, 2, 2, 2, 2, 2]):
                second = bridge.read_gps_file(str(gps_file))

            self.assertNotEqual(first, second)

    def test_read_gps_file_keeps_more_than_ten_decimal_places(self):
        with tempfile.TemporaryDirectory() as directory:
            gps_file = Path(directory) / "gps.json"
            gps_file.write_text(
                '{"lat": 30.605968123456, "lng": 114.265740123456}',
                encoding="utf-8",
            )

            self.assertEqual(
                bridge.read_gps_file(str(gps_file)),
                (30.605968123456, 114.265740123456),
            )

    def test_read_gps_file_rejects_missing_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            gps_file = Path(directory) / "gps.txt"
            gps_file.write_text(json.dumps({"lat": 30}), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "lng"):
                bridge.read_gps_file(str(gps_file))

    def test_read_gps_file_rejects_out_of_range_coordinates(self):
        with tempfile.TemporaryDirectory() as directory:
            gps_file = Path(directory) / "gps.txt"
            gps_file.write_text(json.dumps({"lat": 91, "lng": 114}), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "lat"):
                bridge.read_gps_file(str(gps_file))


if __name__ == "__main__":
    unittest.main()
