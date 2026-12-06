import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any


DEFAULT_LATITUDE = 30.488936
DEFAULT_LONGITUDE = 114.455634


async def run_bridge(config: dict[str, Any]) -> None:
    from gps_faker.location_bridge import main as bridge_main

    await bridge_main(config)


def configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def bundled_gps_file() -> Path | None:
    """Path to the gps.json bundled into the PyInstaller onefile archive."""
    bundle = getattr(sys, "_MEIPASS", None)
    return Path(bundle) / "gps.json" if bundle else None


def default_gps_file() -> str:
    base = Path(sys.executable if getattr(sys, "frozen", False) else __file__)
    external = base.resolve().with_name("gps.json")
    if external.exists():
        return str(external)
    bundled = bundled_gps_file()
    if bundled is not None and bundled.exists():
        return str(bundled)
    return str(external)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="武创院 GPS 循环模拟",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument("command", nargs="?", choices=["info", "loop", "clear"], default="loop")
    parser.add_argument("--lat", type=float, default=None, help=f"纬度，默认 {DEFAULT_LATITUDE}（武创院，WGS-84）")
    parser.add_argument("--lng", type=float, default=None, help=f"经度，默认 {DEFAULT_LONGITUDE}（武创院，WGS-84）")
    parser.add_argument("--interval", type=int, default=1000, help="循环/轮询间隔毫秒，默认 1000")
    parser.add_argument("--count", type=int, default=0, help="设置次数，0 表示无限循环")
    parser.add_argument("--udid", help="指定设备，默认第一台 USB iPhone")
    parser.add_argument(
        "--gps-file",
        help='动态坐标 JSON 文件，默认读取 EXE 同目录 gps.json；格式: {"lat":30.4,"lng":114.4}',
    )
    args = parser.parse_args(argv)

    if args.gps_file is None and args.lat is None and args.lng is None:
        args.gps_file = default_gps_file()
    if args.lat is None:
        args.lat = DEFAULT_LATITUDE
    if args.lng is None:
        args.lng = DEFAULT_LONGITUDE

    if not -90 <= args.lat <= 90:
        parser.error("--lat 必须在 -90 到 90 之间")
    if not -180 <= args.lng <= 180:
        parser.error("--lng 必须在 -180 到 180 之间")
    if args.interval < 20:
        parser.error("--interval 必须是至少 20 的整数")
    if args.count < 0:
        parser.error("--count 必须是非负整数")
    return args


def build_config(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "command": args.command,
        "latitude": args.lat,
        "longitude": args.lng,
        "interval_ms": args.interval,
        "count": args.count,
        "udid": args.udid,
        "gps_file": args.gps_file,
    }


def main() -> None:
    configure_console()
    args = parse_args(sys.argv[1:])
    try:
        asyncio.run(run_bridge(build_config(args)))
    except KeyboardInterrupt:
        from gps_faker.location_bridge import emit

        emit("interrupted")
    except Exception as error:
        from gps_faker.location_bridge import emit

        emit("error", error=str(error))
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
