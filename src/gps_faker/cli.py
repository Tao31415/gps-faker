import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

from gps_faker.runtime import (
    check_for_update,
    configure_logging,
    environment_checks,
    format_checks,
    install_signal_handlers,
    log,
    startup_banner,
    version_text,
)


DEFAULT_LATITUDE = 30.489749
DEFAULT_LONGITUDE = 114.464684

COMMANDS = ["info", "loop", "clear", "doctor", "version", "update"]


async def run_bridge(config: dict[str, Any]) -> None:
    from gps_faker.location_bridge import main as bridge_main

    shutdown = asyncio.Event()
    restore = install_signal_handlers(shutdown.set)
    config["_shutdown_event"] = shutdown
    try:
        await bridge_main(config)
    finally:
        restore()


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
    parser.add_argument("command", nargs="?", choices=COMMANDS, default="loop")
    parser.add_argument("--lat", type=float, default=None, help=f"纬度，默认 {DEFAULT_LATITUDE}（武创院，WGS-84）")
    parser.add_argument("--lng", type=float, default=None, help=f"经度，默认 {DEFAULT_LONGITUDE}（武创院，WGS-84）")
    parser.add_argument("--interval", type=int, default=1000, help="循环/轮询间隔毫秒，默认 1000")
    parser.add_argument("--count", type=int, default=0, help="设置次数，0 表示无限循环")
    parser.add_argument("--udid", help="指定设备，默认第一台 USB iPhone")
    parser.add_argument(
        "--gps-file",
        help='动态坐标 JSON 文件，默认读取 EXE 同目录 gps.json；格式: {"lat":30.4,"lng":114.4}',
    )
    parser.add_argument("--version", action="store_true", help="显示版本信息并退出")
    parser.add_argument("--quiet", action="store_true", help="仅输出 JSON 事件，不输出可读日志")
    parser.add_argument("--verbose", action="store_true", help="输出调试级日志")
    parser.add_argument("--check", action="store_true", help="update: 只检查是否有新版本")
    parser.add_argument("--yes", action="store_true", help="update: 不询问直接更新")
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
    configure_logging(quiet=args.quiet, verbose=args.verbose)

    if args.version or args.command == "version":
        print(version_text())
        return
    if args.command == "doctor":
        print(format_checks(environment_checks()))
        return
    if args.command == "update":
        try:
            check_for_update(check_only=args.check, assume_yes=args.yes)
        except Exception as error:
            log(f"更新失败: {error}", logging.ERROR)
            raise SystemExit(1) from error
        return

    config = build_config(args)
    startup_banner(config)
    try:
        asyncio.run(run_bridge(config))
    except KeyboardInterrupt:
        from gps_faker.location_bridge import emit

        emit("interrupted")
        log("已退出", logging.WARNING)
    except Exception as error:
        from gps_faker.location_bridge import emit

        emit("error", error=str(error))
        log(str(error), logging.ERROR)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
