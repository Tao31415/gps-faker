# gps-faker

> A cross-platform CLI that simulates an iPhone's GPS location over USB, with graceful
> shutdown, readable logs, a `doctor` environment check and self-update. 中文说明见下方。

通过 USB 连接 iPhone，循环写入动态 GPS 坐标。基于
[`pymobiledevice3`](https://github.com/doronz88/pymobiledevice3) 的 DVT 接口：

- **iOS 17+**：userspace RSD + `LocationSimulation`
- **iOS 16 及更早**：`com.apple.dt.simulatelocation`，通常需要先挂载匹配版本的 DeveloperDiskImage

程序输出的 **JSON 事件在 stdout**（供其他程序读取），**可读日志在 stderr**，两者互不干扰。

## 前置条件（重要）

### iPhone

| 条件 | 说明 |
| --- | --- |
| iOS 版本 | 支持 iOS 16 及以上。iOS 17+ 推荐；iOS 16 及以下需先挂载对应 iOS 版本的 DeveloperDiskImage |
| 开发者模式 | iOS 16 起必须开启：「设置 → 隐私与安全性 → 开发者模式」，开启后需重启设备 |
| USB 连接 | 使用数据线（非纯充电线），首次连接时点「信任此电脑」并输入锁屏密码 |
| 设备状态 | 使用时保持解锁；不要断开 USB；每次运行结束会自动清除模拟位置 |

### macOS

- 仅提供 **Apple Silicon（arm64）** 二进制，需要 macOS 12 及以上。
- 系统自带 `usbmuxd`，通常无需额外安装。
- 首次运行若被 Gatekeeper 拦截：

  ```bash
  xattr -cr ./gps-macos-arm64
  chmod +x ./gps-macos-arm64
  ```

### Windows

- Windows 10/11 x86_64。
- **必须安装 iTunes**（或单独安装 Apple Mobile Device Support），否则缺少 `usbmuxd` / Apple Mobile Device Service，无法识别 iPhone。
- iOS 17+ 的 userspace tunnel 需要 **WinTun 驱动**；部分环境需要以管理员身份运行。
- 若防火墙提示，请允许程序访问网络与 USB 设备。

### Linux

- x86_64 发行版。
- **必须先安装并启动 `usbmuxd`**，例如 Debian/Ubuntu：

  ```bash
  sudo apt install usbmuxd
  sudo systemctl enable --now usbmuxd
  ```

- 当前用户需在 `plugdev`（或 `dialout`）组；部分系统需要 udev 规则才能非 root 访问 iPhone。
- 运行 `gps doctor` 可逐项确认上述条件是否满足。

## 安装与卸载

仓库是公开的，可以直接用 curl 拉取脚本并执行，从最新 GitHub Release 下载二进制并安装到
`~/.local/bin`（可用 `GPS_INSTALL_DIR` 覆盖）：

```bash
curl -fsSL https://raw.githubusercontent.com/Tao31415/gps-faker/main/install.sh | bash
```

也可以先下载再执行（便于检查脚本内容）：

```bash
curl -fsSL -O https://raw.githubusercontent.com/Tao31415/gps-faker/main/install.sh
chmod +x install.sh
./install.sh
```

卸载（只删除二进制，不删除你自己的 `gps.json`）：

```bash
curl -fsSL https://raw.githubusercontent.com/Tao31415/gps-faker/main/install.sh | bash -s -- uninstall
```

如需提高 GitHub API 速率限制，可选设置 `GITHUB_TOKEN`，公开仓库下不是必需的。

## 版本 / 环境检查 / 更新

这三个命令由二进制自身提供，无需联网安装额外工具：

```bash
gps version              # 版本、平台、Python 运行时、可执行文件位置
gps doctor               # 逐项检查 OS / Python / usbmuxd / USB 设备 / 配置目录
gps update --check       # 只检查是否有新版本
gps update --yes         # 下载并更新到最新版本（校验 SHA256）
```

`update` 会校验 `SHA256SUMS`；在 Windows 上因无法覆盖正在运行的 exe，会下载为 `gps.exe.new` 并提示手动替换。
公开仓库无需 token；可选设置 `GITHUB_TOKEN` 以提高 API 速率限制。

## 快速开始

1. 用 USB 连接 iPhone，点「信任此电脑」，并开启开发者模式。
2. 在可执行文件同目录放 `gps.json`（仓库 `config/gps.json` 是示例；未放置时二进制内置同样的示例坐标）：

   ```json
   {"lat": 30.489749, "lng": 114.464684}
   ```

3. 运行：

   ```bash
   gps doctor
   gps info
   gps loop --gps-file gps.json --interval 1000
   gps clear
   ```

坐标按 WGS-84 提供；每次读取会补随机小数位到至少 10 位，避免被识别为固定点。

### 优雅退出与日志

- 按 **Ctrl+C** 或发送 **SIGTERM** 会停止循环、清除模拟位置、输出 `interrupted` 与 `cleared` 事件后退出。
- 启动时会在 stderr 打印 ASCII banner 以及版本、平台、命令、间隔、坐标来源与退出提示。
- `--quiet` 只保留 stdout 的 JSON 事件；`--verbose` 输出每次设置坐标的调试日志。
- 设置 `NO_COLOR=1` 可关闭彩色日志。

## 下载现有二进制

| 平台 | 架构 | 资产 |
| --- | --- | --- |
| macOS | arm64 | `gps-macos-arm64` |
| Windows | x86_64 | `gps-windows-x86_64.exe` |
| Linux | x86_64 | `gps-linux-x86_64` |

## CLI 参数

| 参数 | 说明 |
| --- | --- |
| `info` / `loop` / `clear` | 设备信息 / 循环模拟 / 清除模拟（默认 `loop`） |
| `doctor` / `version` / `update` | 环境检查 / 版本信息 / 在线更新 |
| `--version` | 打印版本并退出 |
| `--gps-file PATH` | 动态坐标 JSON；不指定时按「可执行文件同目录 → 内置示例 → 静态坐标」回退 |
| `--lat` / `--lng` | 静态坐标（显式指定后不再读取 `gps.json`） |
| `--interval MS` | 循环间隔，默认 1000，最小 20 |
| `--count N` | 设置次数，0 表示无限循环 |
| `--udid UDID` | 指定设备，默认第一台 USB iPhone |
| `--quiet` / `--verbose` | 静默可读日志 / 输出调试日志 |
| `--check` / `--yes` | 配合 `update`：仅检查 / 不询问直接更新 |

## JSON 事件（stdout）

```json
{"event": "info", "udid": "...", "name": "...", "ios": "...", "location_method": "..."}
{"event": "ready", "gps_file": "gps.json", "interval_ms": 1000}
{"event": "set", "iteration": 1, "latitude": 30.4897490000, "longitude": 114.4646840000}
{"event": "interrupted"}
{"event": "cleared"}
{"event": "gps_error", "error": "..."} / {"event": "error", "error": "..."}
```

## 从源码构建

本项目**要求使用 [uv](https://docs.astral.sh/uv/)** 作为本地 Python 工具，版本由 `.python-version`
固定为 3.12。依赖真相源是 `pyproject.toml`，解析结果锁定在 `uv.lock`。

```bash
git clone https://github.com/Tao31415/gps-faker.git
cd gps-faker
uv sync --frozen --extra dev
uv run pytest
uv run gps --help
uv run pyinstaller --noconfirm --clean gps-faker.spec
./dist/gps doctor
```

GitHub Actions 在 macos-14 / windows-latest / ubuntu-latest 上执行测试门禁与构建；推送 `v*` tag 后生成包含
三个二进制与 `SHA256SUMS` 的草稿 Release，`install.sh` 与 `gps update` 从该 Release 取件。

## Rust 最小实现

`rust/` 目录包含一个基于开源 [`idevice`](https://github.com/jkcoxson/idevice) crate 的
Rust 重写版本，仅支持 iOS 17+（不再支持 iOS 16 及以下）。macOS arm64 二进制约 **1.3 MB**，
远小于 Python 版的约 29.5 MB。详见 `rust/README.md`。

## 项目结构

```
src/gps_faker/    # 应用源码（cli、location_bridge、runtime）
tests/            # unittest 测试，设备依赖 fake 集中在 conftest.py
config/gps.json   # 随二进制打包的默认坐标
gps-faker.spec    # PyInstaller onefile 配置
install.sh        # Release 二进制安装/卸载脚本
.github/workflows # 三平台构建与发布 workflow
```

## 许可证

本项目采用 **GPL-3.0-or-later**。分发的一文件二进制内打包了同为 GPL-3.0-or-later 的
`pymobiledevice3` 及其依赖；源码获取方式见 `LICENSE`。

## 免责声明

本工具仅用于个人设备的应用开发与测试。使用位置模拟可能违反部分应用的服务条款，请自行评估并承担相应责任。
