"""Runtime helpers: readable logs, graceful shutdown, doctor, version and update."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from gps_faker import __version__


REPO = "Tao31415/gps-faker"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases/latest"

OK = "OK"
WARN = "WARN"
FAIL = "FAIL"

LOG = logging.getLogger("gps-faker")

_COLORS = {
    logging.DEBUG: "\033[90m",
    logging.INFO: "\033[36m",
    logging.WARNING: "\033[33m",
    logging.ERROR: "\033[31m",
}
_RESET = "\033[0m"

BANNER = r""" ██████╗ ██████╗ ███████╗    ███████╗ █████╗ ██╗  ██╗███████╗██████╗ 
██╔════╝ ██╔══██╗██╔════╝    ██╔════╝██╔══██╗██║ ██╔╝██╔════╝██╔══██╗
██║  ███╗██████╔╝███████╗    █████╗  ███████║█████╔╝ █████╗  ██████╔╝
██║   ██║██╔═══╝ ╚════██║    ██╔══╝  ██╔══██║██╔═██╗ ██╔══╝  ██╔══██╗
╚██████╔╝██║     ███████║    ██║     ██║  ██║██║  ██╗███████╗██║  ██║
 ╚═════╝ ╚═╝     ╚══════╝    ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝"""


class ReadableFormatter(logging.Formatter):
    """Short timestamp + level + message; colors only on a real TTY."""

    def __init__(self, color: bool):
        super().__init__(datefmt="%H:%M:%S")
        self.color = color

    def format(self, record: logging.LogRecord) -> str:
        stamp = self.formatTime(record)
        level = record.levelname
        message = record.getMessage()
        if self.color:
            tint = _COLORS.get(record.levelno, "")
            return f"{tint}{stamp} [{level}]{_RESET} {message}"
        return f"{stamp} [{level}] {message}"


def use_color() -> bool:
    return bool(getattr(sys.stderr, "isatty", lambda: False)()) and not os.environ.get("NO_COLOR")


def configure_logging(quiet: bool = False, verbose: bool = False) -> None:
    LOG.handlers.clear()
    LOG.setLevel(logging.DEBUG if verbose else logging.INFO)
    LOG.disabled = quiet
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(ReadableFormatter(color=use_color()))
    LOG.addHandler(handler)


def log(message: str, level: int = logging.INFO) -> None:
    LOG.log(level, message)


def startup_banner(config: dict[str, Any]) -> None:
    if not LOG.disabled:
        art = f"\033[36m{BANNER}\033[0m" if use_color() else BANNER
        print(f"\n{art}\n", file=sys.stderr, flush=True)

    source = config.get("gps_file")
    if not source:
        source = f"静态坐标 ({config['latitude']}, {config['longitude']})"
    lines = [
        f"gps-faker {__version__} | {platform.system()} {platform.machine()}",
        f"命令 {config['command']} | 间隔 {config['interval_ms']} ms | 次数 {config['count'] or '无限'}",
        f"坐标来源: {source}",
        "按 Ctrl+C 或发送 SIGTERM 可安全退出，退出时会自动清除位置模拟",
    ]
    for line in lines:
        log(line)


def install_signal_handlers(callback: Callable[[], None]) -> Callable[[], None]:
    """Route SIGINT/SIGTERM to callback; return a restore callable."""
    if os.name == "nt":
        previous = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, lambda *_: callback())
        return lambda: signal.signal(signal.SIGINT, previous)

    loop = asyncio.get_running_loop()
    signals = (signal.SIGINT, signal.SIGTERM)
    for sig in signals:
        loop.add_signal_handler(sig, callback)

    def restore() -> None:
        for sig in signals:
            loop.remove_signal_handler(sig)

    return restore


async def wait_or_shutdown(seconds: float, shutdown: asyncio.Event | None) -> bool:
    """Sleep, but wake early on a shutdown signal. Returns True if interrupted."""
    if shutdown is None:
        await asyncio.sleep(seconds)
        return False
    try:
        await asyncio.wait_for(shutdown.wait(), timeout=seconds)
        return True
    except TimeoutError:
        return False


def version_text() -> str:
    mode = "frozen binary" if getattr(sys, "frozen", False) else "source"
    return (
        f"gps-faker {__version__}\n"
        f"平台: {platform.system()} {platform.release()} ({platform.machine()})\n"
        f"Python: {platform.python_version()} ({mode})\n"
        f"可执行文件: {sys.executable}"
    )


def _parse_version(value: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", value.lstrip("v"))
    return tuple(int(part) for part in numbers[:3])


def _request_json(url: str, token: str | None = None) -> dict[str, Any]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "gps-faker"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def latest_release() -> dict[str, Any]:
    """Fetch the newest release from GitHub (GITHUB_TOKEN is used when set)."""
    try:
        return _request_json(RELEASES_API, token=os.environ.get("GITHUB_TOKEN"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise RuntimeError("暂无 Release，或私有仓库需要 GITHUB_TOKEN") from error
        raise


def asset_name() -> str:
    system = platform.system()
    if system == "Darwin":
        return "gps-macos-arm64"
    if system == "Linux":
        return "gps-linux-x86_64"
    if system == "Windows":
        return "gps-windows-x86_64.exe"
    raise RuntimeError(f"不支持的平台: {system}")


def _select_asset(assets: list[dict[str, Any]], name: str) -> str:
    for asset in assets:
        if asset.get("name") == name:
            return str(asset["browser_download_url"])
    raise RuntimeError(f"Release 中找不到资产: {name}")


def _download(url: str, destination: Path, token: str | None = None) -> None:
    headers = {"User-Agent": "gps-faker"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response, destination.open("wb") as target:
        shutil.copyfileobj(response, target)


def _verify_checksum(path: Path, sums: str, name: str) -> None:
    expected = None
    for line in sums.splitlines():
        digest, _, file_name = line.strip().partition("  ")
        if file_name.lstrip("*") == name:
            expected = digest
            break
    if expected is None:
        raise RuntimeError(f"SHA256SUMS 中缺少 {name}")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise RuntimeError(f"校验失败：期望 {expected}，实际 {actual}")


def check_for_update(check_only: bool = False, assume_yes: bool = False) -> None:
    """Report or apply the newest release binary."""
    release = latest_release()
    tag = str(release.get("tag_name", ""))
    if not tag:
        raise RuntimeError("Release 没有 tag_name")

    current = _parse_version(__version__)
    newest = _parse_version(tag)
    log(f"当前版本 {__version__}，最新版本 {tag}")
    if newest <= current:
        log("已是最新版本")
        return
    if check_only:
        log(f"有新版本 {tag}，可运行 `gps update` 更新")
        return
    if not assume_yes:
        answer = input(f"更新到 {tag}？[y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            log("已取消更新")
            return

    assets = release.get("assets", [])
    name = asset_name()
    checksum_url = _select_asset(assets, "SHA256SUMS")
    binary_url = _select_asset(assets, name)

    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory)
        binary = temp / name
        sums_file = temp / "SHA256SUMS"
        log("正在下载新版本…")
        token = os.environ.get("GITHUB_TOKEN")
        _download(binary_url, binary, token)
        _download(checksum_url, sums_file, token)
        _verify_checksum(binary, sums_file.read_text(encoding="utf-8"), name)

        target = Path(sys.executable)
        if os.name == "nt":
            staged = target.with_suffix(target.suffix + ".new")
            shutil.move(str(binary), str(staged))
            log(f"已下载到 {staged}；退出程序后用它替换 {target}")
            return
        staged = target.with_name(target.name + ".new")
        shutil.move(str(binary), str(staged))
        os.chmod(staged, target.stat().st_mode)
        os.replace(staged, target)
        log(f"已更新到 {tag}，请重新运行 gps version 确认")


def _check_python() -> tuple[str, str, str]:
    if getattr(sys, "frozen", False):
        return "Python 运行时", OK, platform.python_version()
    current = sys.version_info[:2]
    status = OK if current >= (3, 12) else FAIL
    return "Python 版本", status, ".".join(str(part) for part in current)


def _check_os() -> tuple[str, str, str]:
    system = platform.system()
    status = OK if system in {"Darwin", "Linux", "Windows"} else FAIL
    return "操作系统", status, f"{system} {platform.machine()}"


def _check_usbmux() -> tuple[str, str, str]:
    system = platform.system()
    if system == "Windows":
        try:
            result = subprocess.run(
                ["sc", "query", "Apple Mobile Device Service"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            running = "RUNNING" in result.stdout.upper()
        except (OSError, subprocess.SubprocessError):
            running = False
        detail = "Apple Mobile Device Service 正在运行" if running else "未检测到 Apple Mobile Device Service，请安装 iTunes"
        return "USB 服务", OK if running else WARN, detail

    socket_path = Path("/var/run/usbmuxd")
    present = socket_path.exists()
    if system == "Linux" and shutil.which("usbmuxd") is None:
        return "USB 服务", WARN, "未找到 usbmuxd，请安装并启动该服务"
    return "USB 服务", OK if present else WARN, (
        "usbmuxd 正在运行" if present else f"未检测到 {socket_path}，连接设备后应会自动启动"
    )


def _check_devices() -> tuple[str, str, str]:
    try:
        from pymobiledevice3 import usbmux

        devices = asyncio.run(usbmux.list_devices())
    except Exception as error:  # noqa: BLE001 - doctor must report, never crash
        return "USB 设备", WARN, f"检测失败: {error}"
    count = len(devices)
    return "USB 设备", OK if count else WARN, f"检测到 {count} 台设备"


def _check_home_writable() -> tuple[str, str, str]:
    home = Path.home()
    writable = os.access(home, os.W_OK)
    return "配置目录", OK if writable else FAIL, str(home)


def environment_checks() -> list[tuple[str, str, str]]:
    return [
        _check_os(),
        _check_python(),
        _check_usbmux(),
        _check_devices(),
        _check_home_writable(),
    ]


def format_checks(checks: list[tuple[str, str, str]]) -> str:
    labels = {OK: "[ OK ]", WARN: "[WARN]", FAIL: "[FAIL]"}
    lines = [f"{labels[status]} {name}: {detail}" for name, status, detail in checks]
    failures = sum(status == FAIL for _, status, _ in checks)
    warnings = sum(status == WARN for _, status, _ in checks)
    lines.append(f"汇总: {failures} 项失败，{warnings} 项警告")
    return "\n".join(lines)
