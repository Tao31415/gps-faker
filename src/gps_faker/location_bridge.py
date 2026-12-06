from __future__ import annotations

import asyncio
import json
import logging
import math
import random
import re
import sys
from pathlib import Path
from typing import Any

from gps_faker.runtime import log, wait_or_shutdown
from packaging.version import Version

from pymobiledevice3 import usbmux
from pymobiledevice3.exceptions import InvalidServiceError, MissingValueError
from pymobiledevice3.lockdown import create_using_usbmux


def emit(event: str, **fields: Any) -> None:
    print(json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)


def randomize_coordinate(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, str):
        raise ValueError(f"GPS 文件缺少有效数字 {name}")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        raise ValueError(f"GPS 文件 {name} 必须是十进制数字")
    integer, separator, fraction = value.partition(".")
    if len(fraction) < 10:
        fraction += "".join(str(random.randint(0, 9)) for _ in range(10 - len(fraction)))
    return float(f"{integer}{separator}{fraction}")


def read_gps_file(path: str) -> tuple[float, float]:
    data = json.loads(
        Path(path).read_text(encoding="utf-8"), parse_float=str, parse_int=str
    )
    if not isinstance(data, dict):
        raise ValueError("GPS 文件必须是 JSON 对象")
    latitude = randomize_coordinate(data.get("lat"), "lat")
    longitude = randomize_coordinate(data.get("lng"), "lng")
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("lat 必须在 -90 到 90 之间")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("lng 必须在 -180 到 180 之间")
    return latitude, longitude


async def select_device(udid: str | None):
    devices = await usbmux.list_devices()
    if udid:
        for device in devices:
            if device.serial == udid:
                return device
        raise RuntimeError(f"未找到设备: {udid}")
    usb_devices = [device for device in devices if device.connection_type == "USB"]
    if not usb_devices:
        raise RuntimeError("未找到通过 USB 连接的 iPhone")
    return usb_devices[0]


def device_info(lockdown) -> dict[str, Any]:
    return {
        "udid": lockdown.udid,
        "name": lockdown.all_values.get("DeviceName"),
        "product_type": lockdown.product_type,
        "ios": lockdown.product_version,
        "build": lockdown.product_build_version,
    }


async def developer_mode_status(lockdown) -> bool | None:
    if Version(lockdown.product_version).major < 16:
        return None
    try:
        return bool(await lockdown.get_developer_mode_status())
    except MissingValueError:
        return None


async def run_session(simulator, config: dict[str, Any], info: dict[str, Any], method: str) -> None:
    command = config["command"]
    shutdown = config.get("_shutdown_event")
    if command == "clear":
        await simulator.clear()
        emit("cleared", **info, method=method)
        log("位置模拟已清除")
        return

    latitude = float(config["latitude"])
    longitude = float(config["longitude"])
    interval = int(config["interval_ms"]) / 1000
    count = int(config["count"])
    gps_file = config.get("gps_file")
    if gps_file:
        emit("ready", **info, method=method, gps_file=gps_file, interval_ms=int(config["interval_ms"]))
        log(f"开始循环：{method} | 坐标文件 {gps_file} | 间隔 {int(config['interval_ms'])} ms | 次数 {count or '无限'}")
    else:
        emit("ready", **info, method=method, latitude=latitude, longitude=longitude, interval_ms=int(config["interval_ms"]))
        log(f"开始循环：{method} | 坐标 ({latitude}, {longitude}) | 间隔 {int(config['interval_ms'])} ms | 次数 {count or '无限'}")

    failure: BaseException | None = None
    try:
        iteration = 0
        while count == 0 or iteration < count:
            if shutdown is not None and shutdown.is_set():
                emit("interrupted", **info, method=method)
                log("收到退出信号，正在清理…", logging.WARNING)
                break
            if gps_file:
                try:
                    latitude, longitude = read_gps_file(gps_file)
                except (OSError, ValueError) as error:
                    emit("gps_error", **info, error=str(error))
                    log(f"坐标文件读取失败: {error}", logging.ERROR)
                    if await wait_or_shutdown(interval, shutdown):
                        emit("interrupted", **info, method=method)
                        break
                    continue
            await simulator.set(latitude, longitude)
            iteration += 1
            emit("set", **info, iteration=iteration, latitude=latitude, longitude=longitude)
            log(f"[{iteration}] lat={latitude:.10f} lng={longitude:.10f}", logging.DEBUG)
            if count != 0 and iteration >= count:
                break
            if await wait_or_shutdown(interval, shutdown):
                emit("interrupted", **info, method=method)
                log("收到退出信号，正在清理…", logging.WARNING)
                break
    except BaseException as error:
        failure = error
        raise
    finally:
        try:
            await simulator.clear()
            emit("cleared", **info, method=method)
            log("位置模拟已清除")
        except Exception as clear_error:
            emit("clear_error", **info, method=method, error=str(clear_error))
            log(f"清除失败: {clear_error}", logging.ERROR)
            if failure is None:
                raise


async def run_legacy(lockdown, config: dict[str, Any], info: dict[str, Any]) -> None:
    from pymobiledevice3.services.simulate_location import DtSimulateLocation

    simulator = DtSimulateLocation(lockdown)
    try:
        await run_session(simulator, config, info, "com.apple.dt.simulatelocation")
    except InvalidServiceError as error:
        raise RuntimeError(
            "设备未开放定位模拟服务。iOS 16 及更早系统通常需要先挂载匹配版本的 DeveloperDiskImage。"
        ) from error


async def run_modern(lockdown, config: dict[str, Any], info: dict[str, Any]) -> None:
    from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
    from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
    from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation

    async with UserspaceRsdTunnel(serial=lockdown.udid) as rsd:
        async with DvtProvider(rsd) as dvt:
            async with LocationSimulation(dvt) as simulator:
                await run_session(simulator, config, info, "DVT LocationSimulation / userspace RSD")


async def main(config: dict[str, Any] | None = None) -> None:
    if config is None:
        config = json.loads(sys.argv[1])
    device = await select_device(config.get("udid"))
    async with await create_using_usbmux(serial=device.serial) as lockdown:
        info = device_info(lockdown)
        info["developer_mode"] = await developer_mode_status(lockdown)
        if config["command"] == "info":
            modern = Version(lockdown.product_version).major >= 17
            location_method = (
                "DVT LocationSimulation / userspace RSD" if modern else "com.apple.dt.simulatelocation"
            )
            log(f"设备 {info['name']} | iOS {info['ios']} | 定位方式 {location_method}")
            emit("info", **info, location_method=location_method)
            return

        if info["developer_mode"] is False:
            raise RuntimeError("开发者模式未开启。请在 iPhone 设置 > 隐私与安全性 > 开发者模式中开启并重启设备。")

        if Version(lockdown.product_version).major >= 17:
            await run_modern(lockdown, config, info)
        else:
            await run_legacy(lockdown, config, info)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        emit("interrupted")
    except Exception as error:
        emit("error", error=str(error))
        raise SystemExit(1) from error
