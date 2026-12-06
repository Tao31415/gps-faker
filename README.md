# gps-faker

> A cross-platform CLI that simulates an iPhone's GPS location over USB. 中文说明见下方。

通过 USB 连接 iPhone，循环写入动态 GPS 坐标并输出 newline-delimited JSON 事件。基于
[`pymobiledevice3`](https://github.com/doronz88/pymobiledevice3) 的私有 DVT 接口，支持 iOS 17+
（userspace RSD + `LocationSimulation`）与 iOS 16 及更早版本（`com.apple.dt.simulatelocation`）。

## 平台支持

| 平台 | 架构 | 产物 | USB 前置条件 |
| --- | --- | --- | --- |
| macOS | arm64 | `gps-macos-arm64` | 系统自带 `usbmuxd` |
| Windows | x86_64 | `gps-windows-x86_64.exe` | 安装 iTunes / Apple Mobile Device Support |
| Linux | x86_64 | `gps-linux-x86_64` | 安装 `usbmuxd`，通常需要 root 权限 |

macOS 二进制未签名、未公证。若被 Gatekeeper 拦截，执行：

```bash
xattr -cr ./gps-macos-arm64
chmod +x ./gps-macos-arm64
```

## 快速开始

1. 用 USB 连接 iPhone，并在设备上点「信任此电脑」。
2. 在可执行文件同目录放一个 `gps.json`（仓库内的 `config/gps.json` 是示例；未放置时使用内置示例坐标）：

   ```json
   {"lat": 30.605968, "lng": 114.253801}
   ```

3. 查看设备信息、开始循环、清除模拟：

   ```bash
   ./gps-macos-arm64 info
   ./gps-macos-arm64 loop --gps-file gps.json --interval 1000
   ./gps-macos-arm64 clear
   ```

坐标按 WGS-84 提供；每次读取会补随机小数位到至少 10 位，以避免被识别为固定点。

## CLI 参数

| 参数 | 说明 |
| --- | --- |
| `info` / `loop` / `clear` | 子命令，默认 `loop` |
| `--gps-file PATH` | 动态坐标 JSON 文件；不指定时按「可执行文件同目录 → 内置示例」的顺序回退 |
| `--lat` / `--lng` | 静态坐标（显式指定后不再读取 `gps.json`） |
| `--interval MS` | 循环间隔，默认 1000，最小 20 |
| `--count N` | 设置次数，0 表示无限循环 |
| `--udid UDID` | 指定设备，默认第一台 USB iPhone |

## 输出事件

所有事件以 JSON 行输出到 stdout：

```json
{"event": "info", "udid": "...", "name": "...", "ios": "...", "location_method": "..."}
{"event": "ready", "gps_file": "gps.json", "interval_ms": 1000}
{"event": "set", "iteration": 1, "latitude": 30.6059680001, "longitude": 114.2538010004}
{"event": "cleared"}
{"event": "gps_error", "error": "..."} / {"event": "error", "error": "..."}
```

iOS 16 及更早系统需要先挂载匹配版本的 DeveloperDiskImage；iOS 17+ 需在设备设置中开启开发者模式。

## 从源码构建

本项目**要求使用 [uv](https://docs.astral.sh/uv/)** 作为本地 Python 工具，Python 版本由 `.python-version`
固定为 3.12。依赖真相源是 `pyproject.toml`，完整解析结果锁定在 `uv.lock`。

```bash
git clone https://github.com/Tao31415/gps-faker.git
cd gps-faker

uv sync --frozen --extra dev       # 创建 .venv 并安装锁定依赖
uv run pytest                      # 从仓库根目录运行测试
uv run gps --help                  # 控制台入口
uv run pyinstaller --noconfirm --clean gps-faker.spec
./dist/gps info                    # 冒烟测试：预期提示未找到 USB iPhone
```

GitHub Actions 在三平台原生 runner 上执行同样的步骤，产物上传为 Actions artifacts；推送 `v*` tag
后会生成包含三个二进制与 `SHA256SUMS` 的草稿 Release。

## 项目结构

```
src/gps_faker/    # 应用源码（cli、location_bridge）
tests/            # unittest 测试，fake 设备依赖集中在 conftest.py
config/gps.json   # 随二进制打包的默认坐标
gps-faker.spec    # PyInstaller onefile 配置
.github/workflows # 三平台构建与发布 workflow
```

## 许可证

本项目采用 **GPL-3.0-or-later**。分发的一文件二进制内打包了同为 GPL-3.0-or-later 的
`pymobiledevice3` 及其依赖；源码获取方式见 `LICENSE`，相关依赖的上游源码可通过其 PyPI 项目页获取。

## 免责声明

本工具仅用于个人设备的应用开发与测试。使用位置模拟可能违反部分应用的服务条款，请自行评估并承担相应责任。
