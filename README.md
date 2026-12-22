# gps-faker

> Minimal Rust CLI that simulates an iPhone's GPS location over USB on **iOS 17+**.
> 中文说明见下方。

通过 USB 连接 iPhone，循环写入动态 GPS 坐标。本分支是**纯 Rust 实现**，基于开源
[`idevice`](https://github.com/jkcoxson/idevice) crate（MIT），只支持 iOS 17+：
`CoreDeviceProxy` → 软件隧道 → RSD → DVT `LocationSimulation`。

macOS arm64 二进制约 **1.3 MB**（旧 Python/PyInstaller 版本约 29.5 MB）。
需要 iOS 16 及以下支持时，请使用 [`python-branch`](https://github.com/Tao31415/gps-faker/tree/python-branch)。

JSON 事件输出到 stdout，可读日志输出到 stderr，互不干扰。

## 前置条件（重要）

### iPhone

| 条件 | 说明 |
| --- | --- |
| iOS 版本 | **仅 iOS 17+**；iOS 16 及以下不支持（请用 python-branch） |
| 开发者模式 | 必须开启：「设置 → 隐私与安全性 → 开发者模式」，开启后需重启设备 |
| USB 连接 | 使用数据线（非纯充电线），首次连接点「信任此电脑」并输入锁屏密码 |
| 设备状态 | 使用时保持解锁；不要断开 USB；退出时会自动清除模拟位置 |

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
- 发布版默认启用 `embedded-usbmux`：二进制内置 netmuxd（Apple 驱动后端），在私有回环端口提供 usbmux 服务，**无需另外安装 usbmuxd，也不依赖 Apple Mobile Device Service 运行**。
- 仍需安装 **Apple Mobile Device Support**（iTunes / Apple Devices 附带的设备驱动），但不要求 iTunes 应用或 AMDS 服务。
- 设置 `USBMUXD_SOCKET_ADDRESS` 可覆盖内置端点，改用外部 usbmuxd / AMDS。
- iOS 17+ 隧道在部分环境需要 **WinTun 驱动**以及管理员权限。
- 若防火墙提示，请允许程序访问网络与 USB 设备。

#### Windows 纯净环境准备

运行发行版 `gps-windows-x86_64.exe` 只需要 Apple 的 iPhone USB 驱动；**不需要 iTunes 应用、不需要单独装 usbmuxd、运行时也不需要管理员权限**（安装驱动时会有一次 UAC 提权）。任选其一：

```powershell
# 方案 A：只装驱动（最小依赖）
winget install --id Apple.AppleMobileDeviceSupport -e --accept-source-agreements --accept-package-agreements

# 方案 B：Microsoft Store 的「Apple Devices」App（首次连接手机时自动装驱动）
winget install --id 9NP83LWLPZ9K --source msstore --accept-source-agreements --accept-package-agreements
# 或直接打开商店页面：start ms-windows-store://pdp/?productid=9NP83LWLPZ9K
```

安装后插上 iPhone、解锁并点「信任此电脑」，开启开发者模式，然后运行 `gps info` 验证。

若要从源码构建，额外安装 Rust 与 Git：

```powershell
winget install --id Rustlang.Rustup -e --accept-source-agreements --accept-package-agreements
winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
```

#### Windows 排障：提示「未找到通过 USB 连接的 iPhone」

发布版默认使用内置 usbmux，通常不需要管 AMDS；但在 USB 设备重新枚举后（例如用 `usbipd` 把手机从 WSL 还给 Windows），AMDS 可能仍处于占用 usbmux 接口的异常状态，导致内置 usbmux 在验证配对会话时卡住。按以下顺序处理：

1. 确认 iPhone 已解锁、已点过「信任此电脑」、开发者模式已开启。
2. 在**管理员 PowerShell** 重启一次 AMDS，然后重跑 `gps info`：

   ```powershell
   Stop-Service "Apple Mobile Device Service"
   Start-Service "Apple Mobile Device Service"
   ```

3. 若仍不行，重新插拔 USB 数据线（必要时换一个 USB 口）。
4. 可用 `RUST_LOG=info gps info` 观察内置 usbmux 日志；若看到 `Registered USB device` 但仍失败，再检查手机端的信任弹窗。
5. 若要临时改用 AMDS 验证，设置 `USBMUXD_SOCKET_ADDRESS=127.0.0.1:27015`；若该路径也报设备不存在，说明 AMDS 自身状态异常，按第 2、3 步恢复即可。

### Linux

- x86_64 发行版。
- 发布版默认启用 `embedded-usbmux`：二进制内置 netmuxd（nusb 后端），在私有 Unix socket 提供 usbmux 服务，**无需系统 `usbmuxd`**。
- 当前用户需有 USB 设备访问权限（`plugdev` 组或相应 udev 规则）；首次连接仍要在 iPhone 上点「信任此电脑」并输入锁屏密码。
- 设置 `USBMUXD_SOCKET_ADDRESS` 可覆盖内置端点，改用系统 usbmuxd。
- `GPS_USB_WAIT_MS` 可调整等待设备授权的时间（默认 10000）；`RUST_LOG=info|debug` 可打开内置 usbmux 的日志。
- 运行 `gps doctor` 可确认系统、usbmux 后端与配置目录。

#### WSL2

WSL2 默认看不到 USB 设备，需要 Windows 侧安装 `usbipd-win` 并把 iPhone 附加到 WSL：

```powershell
winget install --id dorssel.usbipd-win -e --accept-source-agreements --accept-package-agreements
# 管理员 PowerShell：
& 'C:\Program Files\usbipd-win\usbipd.exe' list
& 'C:\Program Files\usbipd-win\usbipd.exe' bind --busid <BUSID>
& 'C:\Program Files\usbipd-win\usbipd.exe' attach --wsl --busid <BUSID>
```

测试完可用 `usbipd detach --busid <BUSID>` 把设备还给 Windows。若 WSL 用户无 USB 权限，可先用 `wsl -u root` 运行 `gps`。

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

安装脚本与 `gps update` 都走 GitHub 公开的 `releases/latest/download` 重定向地址，
不调用 GitHub API，因此不受未认证请求的 60 次/小时速率限制，也不需要 token。

## 版本 / 环境检查 / 更新

这三个命令由二进制自身提供：

```bash
gps version              # 版本、平台、实现说明
gps doctor               # 检查 OS / usbmuxd 地址 / 配置目录
gps update --check       # 只检查是否有新版本
gps update --yes         # 下载新版本到临时目录（校验 SHA256）并提示替换
```

## 快速开始

1. 用 USB 连接 iPhone，点「信任此电脑」，并开启开发者模式。
2. 在可执行文件同目录放 `gps.json`（仓库 `config/gps.json` 是示例）：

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

坐标按 WGS-84 提供；每次读取会以该坐标为中心，在边长 10m 的正方形内均匀取一个随机点（米/度换算按中心纬度用 WGS84 椭球计算），避免被识别为固定点。输出保留与输入相同的小数位数。无参数时默认读取当前目录 `gps.json` 并开启随机化；显式 `--lat`/`--lng` 也作为随机中心。

### 优雅退出与日志

- 按 **Ctrl+C** 会停止循环、清除模拟位置、输出 `interrupted` 与 `cleared` 事件后退出。
- 启动时会在 stderr 打印 ASCII banner 与启动提示。
- `--quiet` 只保留 stdout 的 JSON 事件；`--verbose` 输出每次设置坐标的调试日志。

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
| `--gps-file PATH` | 动态坐标 JSON；不指定时读取当前目录 `gps.json` 作为随机中心 |
| `--lat` / `--lng` | 随机中心坐标（默认 `30.489749, 114.464684`），每次在其 ±5m 内取点 |
| `--interval MS` | 循环间隔，默认 1000，最小 20 |
| `--count N` | 设置次数，0 表示无限循环 |
| `--udid UDID` | 指定设备，默认第一台 USB iPhone |
| `--quiet` / `--verbose` | 静默可读日志 / 输出调试日志 |
| `--check` / `--yes` | 配合 `update`：仅检查 / 不询问直接下载 |

## JSON 事件（stdout）

```json
{"event": "info", "udid": "...", "name": "...", "ios": "...", "location_method": "..."}
{"event": "ready", "interval_ms": 1000, "count": 0}
{"event": "set", "iteration": 1, "latitude": 30.4897490000, "longitude": 114.4646840000}
{"event": "interrupted"}
{"event": "cleared"}
{"event": "gps_error", "error": "..."} / {"event": "error", "error": "..."}
```

## 从源码构建

本项目使用 Rust / Cargo，`Cargo.lock` 锁定全部依赖。

```bash
git clone https://github.com/Tao31415/gps-faker.git
cd gps-faker
cargo build --release
./target/release/gps doctor
```

也可使用 `make release`：自动识别当前操作系统与架构（Windows / macOS / Linux），
按平台启用 `embedded-usbmux`（Windows / Linux），输出 `dist/gps-<os>-<arch>[.exe]`；
`make test` 运行测试，`make clean` 清理 `dist/`。

`embedded-usbmux` feature 内置 usbmux 服务（Windows 为 netmuxd Apple 驱动后端 + 私有 TCP 端口，
Linux 为 nusb 后端 + 私有 Unix socket），源码构建默认关闭，CI 与 Release 二进制在 Windows/Linux 上启用：

```bash
cargo build --release --features embedded-usbmux   # Windows / Linux
```

原生交叉目标（在对应 runner 上直接构建）：

```bash
cargo build --release --target aarch64-apple-darwin
cargo build --release --target x86_64-pc-windows-msvc --features embedded-usbmux
cargo build --release --target x86_64-unknown-linux-gnu --features embedded-usbmux
```

GitHub Actions 先在 macos-15 / windows-latest / ubuntu-latest 三平台运行 `cargo test`，
全部通过后才构建三个二进制并上传；推送 `v*` tag 后生成包含三个二进制与 `SHA256SUMS` 的草稿 Release。

## 项目结构

```
src/main.rs              # CLI、设备连接与定位会话
src/embedded_usbmux.rs   # 内置 usbmux（Windows/Linux，feature 开关）
vendor/netmuxd/          # 内置 usbmux 依赖（LGPL-2.1-only，仅 Windows/Linux 编译）
Cargo.toml / Cargo.lock
config/gps.json          # 默认坐标示例
install.sh               # Release 二进制安装/卸载脚本
.github/workflows        # 三平台测试、构建、发布
CHANGELOG.md             # 各版本变更记录
```

## 许可证

本项目采用 **GPL-3.0-or-later**，详见 `LICENSE`。运行时依赖 `idevice`（MIT）等开源库；
内置 usbmux 功能的 `vendor/netmuxd` 为 **LGPL-2.1-only**，其许可证全文随源码附在 `vendor/netmuxd/LICENSE`。
该项目只在 Windows/Linux 构建且仅静态链接进本二进制，macOS 构建不包含它。

## 免责声明

本工具仅用于个人设备的应用开发与测试。使用位置模拟可能违反部分应用的服务条款，请自行评估并承担相应责任。
