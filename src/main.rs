//! Minimal iOS 17+ GPS location simulator.
//! This is a deliberate reimplementation of gps-faker using the open-source
//! `idevice` crate. It supports only iOS 17+ (CoreDeviceProxy + RSD + DVT).

use idevice::IdeviceService;
use idevice::RsdService;
use idevice::core_device_proxy::CoreDeviceProxy;
use idevice::dvt::location_simulation::LocationSimulationClient;
use idevice::dvt::remote_server::RemoteServerClient;
use idevice::provider::IdeviceProvider;
use idevice::rsd::RsdHandshake;
use idevice::services::amfi::AmfiClient;
use idevice::services::lockdown::LockdownClient;
use idevice::usbmuxd::{Connection, UsbmuxdAddr, UsbmuxdConnection};
use rand::Rng;
use serde_json::{Value, json};
use std::fs;
use std::path::Path;
use std::process::Command;
use std::time::Duration;

#[cfg(all(feature = "embedded-usbmux", any(windows, target_os = "linux")))]
mod embedded_usbmux;

const VERSION: &str = "0.3.3";
const REPO: &str = "Tao31415/gps-faker";
const BANNER: &str = r#" ██████╗ ██████╗ ███████╗    ███████╗ █████╗ ██╗  ██╗███████╗██████╗
██╔════╝ ██╔══██╗██╔════╝    ██╔════╝██╔══██╗██║ ██╔╝██╔════╝██╔══██╗
██║  ███╗██████╔╝███████╗    █████╗  ███████║█████╔╝ █████╗  ██████╔╝
██║   ██║██╔═══╝ ╚════██║    ██╔══╝  ██╔══██║██╔═██╗ ██╔══╝  ██╔══██╗
╚██████╔╝██║     ███████║    ██║     ██║  ██║██║  ██╗███████╗██║  ██║
 ╚═════╝ ╚═╝     ╚══════╝    ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝"#;

#[derive(Debug, Clone)]
struct Config {
    command: String,
    lat: f64,
    lng: f64,
    lat_decimals: usize,
    lng_decimals: usize,
    interval: u64,
    count: u64,
    udid: Option<String>,
    gps_file: Option<String>,
    quiet: bool,
    verbose: bool,
    check: bool,
    yes: bool,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            command: "loop".into(),
            lat: 30.489749,
            lng: 114.464684,
            lat_decimals: 6,
            lng_decimals: 6,
            interval: 1000,
            count: 0,
            udid: None,
            gps_file: None,
            quiet: false,
            verbose: false,
            check: false,
            yes: false,
        }
    }
}

fn emit(event: &str, fields: Value) {
    let mut obj = json!({"event": event});
    if let (Some(map), Some(extra)) = (obj.as_object_mut(), fields.as_object()) {
        for (key, value) in extra {
            map.insert(key.clone(), value.clone());
        }
    }
    println!("{}", obj);
}

fn log_info(message: &str, config: &Config) {
    if !config.quiet {
        eprintln!("[INFO] {}", message);
    }
}

fn log_error(message: &str) {
    eprintln!("[ERROR] {}", message);
}

fn parse_args() -> Result<Config, String> {
    let mut config = Config::default();
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut i = 0;
    while i < args.len() {
        let arg = &args[i];
        match arg.as_str() {
            "info" | "loop" | "clear" | "doctor" | "version" | "update" => {
                config.command = arg.clone();
            }
            "--version" => {
                config.command = "version".into();
            }
            "--lat" | "--lng" | "--interval" | "--count" | "--udid" | "--gps-file" => {
                i += 1;
                let value = args.get(i).ok_or_else(|| format!("{} 缺少参数", arg))?.clone();
                match arg.as_str() {
                    "--lat" => {
                        config.lat = value.parse().map_err(|_| "--lat 必须是数字")?;
                        config.lat_decimals = decimals_of(&value);
                    }
                    "--lng" => {
                        config.lng = value.parse().map_err(|_| "--lng 必须是数字")?;
                        config.lng_decimals = decimals_of(&value);
                    }
                    "--interval" => config.interval = value.parse().map_err(|_| "--interval 必须是整数")?,
                    "--count" => config.count = value.parse().map_err(|_| "--count 必须是整数")?,
                    "--udid" => config.udid = Some(value),
                    "--gps-file" => config.gps_file = Some(value),
                    _ => unreachable!(),
                }
            }
            "--quiet" => config.quiet = true,
            "--verbose" => config.verbose = true,
            "--check" => config.check = true,
            "--yes" => config.yes = true,
            "--help" | "-h" => {
                print_help();
                std::process::exit(0);
            }
            other => return Err(format!("未知参数: {}", other)),
        }
        i += 1;
    }

    if !(-90.0..=90.0).contains(&config.lat) {
        return Err("--lat 必须在 -90 到 90 之间".into());
    }
    if !(-180.0..=180.0).contains(&config.lng) {
        return Err("--lng 必须在 -180 到 180 之间".into());
    }
    if config.interval < 20 {
        return Err("--interval 必须至少为 20".into());
    }
    if config.gps_file.is_none() {
        let candidate = Path::new("gps.json");
        if candidate.exists() {
            config.gps_file = Some("gps.json".into());
        }
    }
    Ok(config)
}

fn print_help() {
    println!(
        "gps-faker {}\n\n用法: gps [info|loop|clear|doctor|version|update] [选项]\n\n\
         --lat N / --lng N      静态坐标\n\
         --gps-file PATH        动态坐标 JSON\n\
         --interval MS          间隔（默认 1000，最小 20）\n\
         --count N              次数，0 无限\n\
         --udid UDID            指定设备\n\
         --quiet / --verbose    日志级别\n\
         --check / --yes        update 选项",
        VERSION
    );
}

async fn get_provider(udid: Option<&str>) -> Result<Box<dyn IdeviceProvider>, String> {
    #[cfg(all(feature = "embedded-usbmux", any(windows, target_os = "linux")))]
    let addr = if std::env::var_os("USBMUXD_SOCKET_ADDRESS").is_some() {
        UsbmuxdAddr::from_env_var().map_err(|e| format!("usbmuxd 地址解析失败: {:?}", e))?
    } else {
        embedded_usbmux::start().await?
    };
    #[cfg(not(all(feature = "embedded-usbmux", any(windows, target_os = "linux"))))]
    let addr = UsbmuxdAddr::from_env_var().map_err(|e| format!("usbmuxd 地址解析失败: {:?}", e))?;
    let socket = addr.to_socket().await.map_err(|e| format!("无法连接 usbmuxd: {:?}", e))?;
    let mut mux = UsbmuxdConnection::new(socket, 1);
    let devices = mux.get_devices().await.map_err(|e| format!("获取设备失败: {:?}", e))?;
    let chosen = if let Some(udid) = udid {
        devices
            .iter()
            .find(|d| d.udid == udid)
            .ok_or_else(|| format!("未找到设备: {}", udid))?
    } else {
        devices
            .iter()
            .find(|d| d.connection_type == Connection::Usb)
            .ok_or_else(|| "未找到通过 USB 连接的 iPhone".to_string())?
    };
    Ok(Box::new(chosen.to_provider(addr, "gps-faker")))
}

async fn plist_string(lockdown: &mut LockdownClient, key: &str) -> Option<String> {
    lockdown
        .get_value(Some(key), None)
        .await
        .ok()
        .and_then(|v| v.as_string().map(|s| s.to_string()))
}

async fn device_info(provider: &dyn IdeviceProvider, config: &Config) -> Result<(), String> {
    let mut lockdown = LockdownClient::connect(provider)
        .await
        .map_err(|e| format!("lockdownd 连接失败: {:?}", e))?;
    let udid = plist_string(&mut lockdown, "UniqueDeviceID").await.unwrap_or_default();
    let name = plist_string(&mut lockdown, "DeviceName").await.unwrap_or_default();
    let product_type = plist_string(&mut lockdown, "ProductType").await.unwrap_or_default();
    let ios = plist_string(&mut lockdown, "ProductVersion").await.unwrap_or_default();
    let build = plist_string(&mut lockdown, "ProductBuildVersion").await.unwrap_or_default();
    let developer_mode = match AmfiClient::connect(provider).await {
        Ok(mut client) => client.get_developer_mode_status().await.ok(),
        Err(_) => None,
    };
    log_info(&format!("设备 {} | iOS {}", name, ios), config);
    emit(
        "info",
        json!({
            "udid": udid,
            "name": name,
            "product_type": product_type,
            "ios": ios,
            "build": build,
            "developer_mode": developer_mode,
            "location_method": "DVT LocationSimulation / userspace RSD",
        }),
    );
    Ok(())
}

/// 随机抖动的边长（米）：以中心点为原点，在该边长的正方形内均匀取点。
const JITTER_SIDE_METERS: f64 = 10.0;

const WGS84_A: f64 = 6_378_137.0;
const WGS84_F: f64 = 1.0 / 298.257_223_563;

/// 解析坐标字符串的小数位数（用于让抖动结果保持相同精度）。
fn decimals_of(raw: &str) -> usize {
    match raw.find('.') {
        Some(dot) => raw[dot + 1..].len(),
        None => 0,
    }
}

/// WGS84 椭球下，给定纬度处纬度方向每度对应的米数。
fn meters_per_degree_lat(lat: f64) -> f64 {
    let e2 = WGS84_F * (2.0 - WGS84_F);
    let phi = lat.to_radians();
    let m = WGS84_A * (1.0 - e2) / (1.0 - e2 * phi.sin().powi(2)).powf(1.5);
    std::f64::consts::PI * m / 180.0
}

/// WGS84 椭球下，给定纬度处经度方向每度对应的米数。
fn meters_per_degree_lng(lat: f64) -> f64 {
    let e2 = WGS84_F * (2.0 - WGS84_F);
    let phi = lat.to_radians();
    let n = WGS84_A / (1.0 - e2 * phi.sin().powi(2)).sqrt();
    std::f64::consts::PI * n * phi.cos() / 180.0
}

/// 以 (center_lat, center_lng) 为中心，在边长 `side_meters` 的正方形内均匀随机，
/// 结果四舍五入到 `decimals` 位小数（与输入精度保持一致）。
fn square_jitter(
    center_lat: f64,
    center_lng: f64,
    lat_decimals: usize,
    lng_decimals: usize,
    side_meters: f64,
) -> (f64, f64) {
    let mut rng = rand::rng();
    let lat_offset =
        (rng.random::<f64>() - 0.5) * side_meters / meters_per_degree_lat(center_lat);
    let lng_offset =
        (rng.random::<f64>() - 0.5) * side_meters / meters_per_degree_lng(center_lat);
    let lat = center_lat + lat_offset;
    let lng = center_lng + lng_offset;
    let lat = format!("{:.*}", lat_decimals, lat).parse::<f64>().unwrap_or(center_lat);
    let lng = format!("{:.*}", lng_decimals, lng).parse::<f64>().unwrap_or(center_lng);
    (lat, lng)
}

/// 从 GPS 文件读取中心坐标及其小数位数（不在此处随机化）。
fn read_gps_file(path: &str) -> Result<(f64, f64, usize, usize), String> {
    let text = fs::read_to_string(path).map_err(|e| format!("读取 {} 失败: {}", path, e))?;
    let data: Value = serde_json::from_str(&text).map_err(|e| format!("GPS 文件不是合法 JSON: {}", e))?;
    let raw = |key: &str| -> Result<String, String> {
        match data.get(key) {
            Some(Value::String(s)) => Ok(s.clone()),
            Some(Value::Number(n)) => Ok(n.to_string()),
            _ => Err(format!("GPS 文件缺少 {}", key)),
        }
    };
    let raw_lat = raw("lat")?;
    let raw_lng = raw("lng")?;
    let lat = raw_lat
        .parse::<f64>()
        .map_err(|_| format!("GPS 文件 lat 无效: {}", raw_lat))?;
    let lng = raw_lng
        .parse::<f64>()
        .map_err(|_| format!("GPS 文件 lng 无效: {}", raw_lng))?;
    if !(-90.0..=90.0).contains(&lat) || !(-180.0..=180.0).contains(&lng) {
        return Err("坐标超出范围".into());
    }
    let lat_decimals = decimals_of(&raw_lat);
    let lng_decimals = decimals_of(&raw_lng);
    Ok((lat, lng, lat_decimals, lng_decimals))
}

async fn location_session(provider: &dyn IdeviceProvider, config: &Config) -> Result<(), String> {
    let proxy = CoreDeviceProxy::connect(provider)
        .await
        .map_err(|e| format!("CoreDeviceProxy 连接失败: {:?}", e))?;
    let rsd_port = proxy.tunnel_info().server_rsd_port;
    let adapter = proxy
        .create_software_tunnel()
        .map_err(|e| format!("创建软件隧道失败: {:?}", e))?;
    let mut adapter = adapter.to_async_handle();
    let stream = adapter
        .connect(rsd_port)
        .await
        .map_err(|e| format!("RSD 连接失败: {:?}", e))?;
    let mut handshake = RsdHandshake::new(stream)
        .await
        .map_err(|e| format!("RSD 握手失败: {:?}", e))?;
    let mut remote = RemoteServerClient::connect_rsd(&mut adapter, &mut handshake)
        .await
        .map_err(|e| format!("DVT 连接失败: {:?}", e))?;
    remote.read_message(0).await.map_err(|e| format!("DVT 初始化失败: {:?}", e))?;
    let mut client = LocationSimulationClient::new(&mut remote)
        .await
        .map_err(|e| format!("DVT 定位服务失败: {:?}", e))?;

    log_info("已连接 iOS 17+ DVT 定位服务", config);

    if config.command == "clear" {
        client.clear().await.map_err(|e| format!("清除失败: {:?}", e))?;
        emit("cleared", json!({}));
        log_info("位置模拟已清除", config);
        return Ok(());
    }

    // 中心坐标：来自 gps.json（每轮重读）或显式 / 默认 --lat/--lng。
    // 每轮再在边长 10m 的正方形内随机，得到本轮实际下发的坐标。
    let mut center_lat = config.lat;
    let mut center_lng = config.lng;
    let mut lat_decimals = config.lat_decimals;
    let mut lng_decimals = config.lng_decimals;
    log_info(
        &format!(
            "开始循环 | 中心 {:.6},{:.6} | 随机范围 ±{:.1}m | 间隔 {} ms | 次数 {}",
            center_lat,
            center_lng,
            JITTER_SIDE_METERS / 2.0,
            config.interval,
            if config.count == 0 { "无限".to_string() } else { config.count.to_string() }
        ),
        config,
    );
    emit("ready", json!({"interval_ms": config.interval, "count": config.count}));

    let mut iteration = 0u64;
    loop {
        if let Some(path) = &config.gps_file {
            match read_gps_file(path) {
                Ok((lat, lng, ld, gd)) => {
                    center_lat = lat;
                    center_lng = lng;
                    lat_decimals = ld;
                    lng_decimals = gd;
                }
                Err(error) => {
                    emit("gps_error", json!({"error": error}));
                    log_error(&error);
                }
            }
        }
        let (latitude, longitude) = square_jitter(
            center_lat,
            center_lng,
            lat_decimals,
            lng_decimals,
            JITTER_SIDE_METERS,
        );
        client
            .set(latitude, longitude)
            .await
            .map_err(|e| format!("设置坐标失败: {:?}", e))?;
        iteration += 1;
        emit(
            "set",
            json!({"iteration": iteration, "latitude": latitude, "longitude": longitude}),
        );
        if config.verbose {
            log_info(
                &format!(
                    "[{}] lat={:.*} lng={:.*}",
                    iteration, lat_decimals, latitude, lng_decimals, longitude
                ),
                config,
            );
        }
        if config.count > 0 && iteration >= config.count {
            break;
        }
        tokio::select! {
            _ = tokio::time::sleep(Duration::from_millis(config.interval)) => {}
            _ = tokio::signal::ctrl_c() => {
                emit("interrupted", json!({}));
                log_info("收到退出信号，正在清理…", config);
                break;
            }
        }
    }

    client.clear().await.map_err(|e| format!("清除失败: {:?}", e))?;
    emit("cleared", json!({}));
    log_info("位置模拟已清除", config);
    Ok(())
}

fn asset_name() -> &'static str {
    match std::env::consts::OS {
        "macos" => "gps-macos-arm64",
        "linux" => "gps-linux-x86_64",
        "windows" => "gps-windows-x86_64.exe",
        other => panic!("不支持的平台: {}", other),
    }
}

fn release_base() -> String {
    format!("https://github.com/{}/releases/latest/download", REPO)
}

fn curl(url: &str, output: Option<&str>) -> Result<String, String> {
    let mut command = Command::new("curl");
    // Only retry transient failures (timeouts, connection refused, 5xx).
    // A 403/404 is permanent and must not be retried six times.
    command
        .arg("-fsSL")
        .arg("--connect-timeout")
        .arg("15")
        .arg("--max-time")
        .arg("300")
        .arg("--retry")
        .arg("3")
        .arg("--retry-connrefused")
        .arg("--retry-delay")
        .arg("2")
        .arg(url);
    if let Some(path) = output {
        // Remove any stale file so a failed curl cannot be mistaken for a
        // successful download when curl --retry exits 0 after TLS errors.
        let _ = fs::remove_file(path);
        command.arg("-o").arg(path);
    }
    let result = command.output().map_err(|e| format!("curl 启动失败: {}", e))?;
    let stderr = String::from_utf8_lossy(&result.stderr).trim().to_string();
    if !result.status.success() {
        return Err(format!("下载失败 ({}): {}", url, stderr));
    }
    // curl with --retry can exit 0 after exhausting retries on some TLS errors,
    // leaving the -o target missing; do not let that surface as a bare ENOENT.
    if let Some(path) = output {
        if !fs::metadata(path).is_ok_and(|m| m.len() > 0) {
            return Err(format!("下载失败 ({}): 未生成文件{}", url, if stderr.is_empty() { String::new() } else { format!(": {}", stderr) }));
        }
    }
    Ok(String::from_utf8_lossy(&result.stdout).to_string())
}

/// Read the tag of the newest release from the redirect chain of the
/// no-API download endpoint. Returns an empty string if it cannot be found.
fn latest_tag() -> String {
    let headers = Command::new("curl")
        .arg("-sSIL")
        .arg("--max-time")
        .arg("20")
        .arg(format!("{}/SHA256SUMS", release_base()))
        .output()
        .map(|out| String::from_utf8_lossy(&out.stdout).to_string())
        .unwrap_or_default();
    for line in headers.lines() {
        let line = line.trim_end_matches('\r');
        if line.to_ascii_lowercase().starts_with("location:") {
            if let Some(tag) = line.split("/releases/download/").nth(1) {
                if let Some(tag) = tag.split('/').next() {
                    return tag.to_string();
                }
            }
        }
    }
    String::new()
}

fn sha256(path: &str) -> Result<String, String> {
    let program = if cfg!(windows) { "sha256sum" } else { "shasum" };
    let mut command = Command::new(program);
    if !cfg!(windows) {
        command.arg("-a").arg("256");
    }
    let result = command.arg(path).output().map_err(|e| format!("校验工具启动失败: {}", e))?;
    let text = String::from_utf8_lossy(&result.stdout);
    text.split_whitespace()
        .next()
        .map(|s| s.to_string())
        .ok_or_else(|| "无法计算 SHA256".to_string())
}

fn doctor(config: &Config) {
    let os = std::env::consts::OS;
    println!("[ OK ] 操作系统: {} {}", os, std::env::consts::ARCH);
    #[cfg(all(feature = "embedded-usbmux", any(windows, target_os = "linux")))]
    println!("[ OK ] usbmux 后端: {}", embedded_usbmux::describe());
    println!("[ OK ] Rust 版本: {}", VERSION);
    match UsbmuxdAddr::from_env_var() {
        Ok(_) => println!("[ OK ] usbmuxd 地址配置正常"),
        Err(e) => println!("[WARN] usbmuxd 地址配置异常: {:?}", e),
    }
    if let Ok(home) = std::env::var("HOME").or_else(|_| std::env::var("USERPROFILE")) {
        println!("[ OK ] 配置目录: {}", home);
    }
    log_info("doctor 完成", config);
}

fn version() {
    println!("gps-faker {}", VERSION);
    println!("平台: {} ({})", std::env::consts::OS, std::env::consts::ARCH);
    println!("实现: Rust / idevice crate，仅支持 iOS 17+");
}

fn update(config: &Config) -> Result<(), String> {
    // No GitHub API: use the public "latest/download" redirect endpoint.
    // This avoids the 60 req/hour unauthenticated API rate limit entirely.
    let tag = latest_tag();
    if tag.is_empty() {
        println!("当前版本 {}，无法确定最新版本", VERSION);
        if config.check {
            return Ok(());
        }
    } else {
        println!("当前版本 {}，最新版本 {}", VERSION, tag);
        if config.check {
            if tag.trim_start_matches('v') == VERSION {
                println!("已是最新版本");
            } else {
                println!("有新版本 {}，可运行 `gps update` 下载", tag);
            }
            return Ok(());
        }
    }

    let name = asset_name();
    let base = release_base();
    let temp = std::env::temp_dir().join("gps-faker-update");
    fs::create_dir_all(&temp).map_err(|e| e.to_string())?;
    let binary_path = temp.join(name);
    let sums_path = temp.join("SHA256SUMS");
    println!("正在下载最新版本…");
    curl(&format!("{}/{}", base, name), Some(binary_path.to_str().unwrap()))?;
    curl(&format!("{}/SHA256SUMS", base), Some(sums_path.to_str().unwrap()))?;
    let sums = fs::read_to_string(&sums_path).map_err(|e| e.to_string())?;
    let expected = sums
        .lines()
        .find(|line| line.ends_with(name) || line.ends_with(&format!("*{}", name)))
        .and_then(|line| line.split_whitespace().next())
        .ok_or_else(|| "SHA256SUMS 缺少目标文件".to_string())?;
    let actual = sha256(binary_path.to_str().unwrap())?;
    if expected != actual {
        return Err(format!("SHA256 校验失败: 期望 {}, 实际 {}", expected, actual));
    }
    let current = std::env::current_exe().map_err(|e| e.to_string())?;
    let staged = current.with_extension("new");
    fs::copy(&binary_path, &staged).map_err(|e| e.to_string())?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&staged, fs::Permissions::from_mode(0o755))
            .map_err(|e| format!("设置可执行权限失败: {}", e))?;
    }
    replace_current_exe(&current, &staged)?;
    println!("已更新并替换当前可执行文件");
    Ok(())
}

/// Atomically replace the running executable with the staged binary.
/// On Unix, rename over a running binary is allowed. On Windows the running
/// exe is locked, so rotate it to `.old` (deleted on next update or best-effort).
fn replace_current_exe(current: &Path, staged: &Path) -> Result<(), String> {
    let backup = current.with_extension("old");
    let _ = fs::remove_file(&backup);

    #[cfg(unix)]
    fs::rename(staged, current).map_err(|e| format!("替换可执行文件失败: {}", e))?;

    #[cfg(windows)]
    {
        fs::rename(current, &backup).map_err(|e| format!("备份当前可执行文件失败: {}", e))?;
        if let Err(e) = fs::rename(staged, current) {
            let _ = fs::rename(&backup, current);
            return Err(format!("替换可执行文件失败: {}", e));
        }
        let _ = fs::remove_file(&backup);
    }

    Ok(())
}

#[tokio::main]
async fn main() {
    #[cfg(all(feature = "embedded-usbmux", any(windows, target_os = "linux")))]
    if std::env::var_os("RUST_LOG").is_some() {
        let _ = env_logger::try_init();
    }

    let config = match parse_args() {
        Ok(config) => config,
        Err(error) => {
            log_error(&error);
            std::process::exit(2);
        }
    };

    if !config.quiet && config.command != "version" && config.command != "doctor" {
        eprintln!("\n{}\n", BANNER);
        log_info(&format!("gps-faker {} | iOS 17+ only", VERSION), &config);
    }

    let result: Result<(), String> = match config.command.as_str() {
        "version" => {
            version();
            Ok(())
        }
        "doctor" => {
            doctor(&config);
            Ok(())
        }
        "update" => update(&config),
        "info" | "loop" | "clear" => {
            let provider = match get_provider(config.udid.as_deref()).await {
                Ok(provider) => provider,
                Err(error) => {
                    emit("error", json!({"error": error}));
                    log_error(&error);
                    std::process::exit(1);
                }
            };
            if config.command == "info" {
                device_info(&*provider, &config).await
            } else {
                location_session(&*provider, &config).await
            }
        }
        _ => unreachable!(),
    };

    if let Err(error) = result {
        emit("error", json!({"error": error}));
        log_error(&error);
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decimals_of_counts_fraction_digits() {
        assert_eq!(decimals_of("30.493434"), 6);
        assert_eq!(decimals_of("114"), 0);
        assert_eq!(decimals_of("-7.12"), 2);
    }

    #[test]
    fn meters_per_degree_matches_wgs84_at_center() {
        // 中心 30.493434N：纬度方向约 110860 m/度，经度方向约 96005 m/度。
        let lat_m = meters_per_degree_lat(30.493434);
        let lng_m = meters_per_degree_lng(30.493434);
        assert!((lat_m - 110860.8).abs() < 1.0, "lat m/deg = {}", lat_m);
        assert!((lng_m - 96005.4).abs() < 1.0, "lng m/deg = {}", lng_m);
    }

    #[test]
    fn square_jitter_stays_within_ten_meter_square() {
        let (clat, clng) = (30.493434, 114.476313);
        let lat_m = meters_per_degree_lat(clat);
        let lng_m = meters_per_degree_lng(clat);
        for _ in 0..500 {
            let (lat, lng) = square_jitter(clat, clng, 6, 6, JITTER_SIDE_METERS);
            let offset_lat_m = (lat - clat).abs() * lat_m;
            let offset_lng_m = (lng - clng).abs() * lng_m;
            // 半边长 5m，四舍五入到 6 位小数后再多留一点浮点容差。
            assert!(offset_lat_m <= 5.2, "lat offset {} m", offset_lat_m);
            assert!(offset_lng_m <= 5.2, "lng offset {} m", offset_lng_m);
        }
    }

    #[test]
    fn square_jitter_rounds_to_requested_precision() {
        let (lat, lng) = square_jitter(30.493434, 114.476313, 6, 4, JITTER_SIDE_METERS);
        // 值应分别量化到 6 位和 4 位小数（f64 的 to_string 会省略末尾 0，
        // 因此用“乘以 10^n 后为整数”来验证精度，而不是数字符串位数）。
        assert!((lat * 1e6 - (lat * 1e6).round()).abs() < 1e-6, "lat = {}", lat);
        assert!((lng * 1e4 - (lng * 1e4).round()).abs() < 1e-6, "lng = {}", lng);
    }

    #[test]
    fn read_gps_file_returns_center_and_decimals() {
        let path = std::env::temp_dir().join("gps-faker-test.json");
        fs::write(&path, r#"{"lat": 30.493434, "lng": 114.476313}"#).unwrap();
        let (lat, lng, ld, gd) = read_gps_file(path.to_str().unwrap()).expect("valid file");
        assert!((lat - 30.493434).abs() < 1e-9);
        assert!((lng - 114.476313).abs() < 1e-9);
        assert_eq!(ld, 6);
        assert_eq!(gd, 6);
        let _ = fs::remove_file(path);
    }

    #[test]
    fn default_coordinates_match_expected_value() {
        let config = Config::default();
        assert!((config.lat - 30.489749).abs() < 1e-9);
        assert!((config.lng - 114.464684).abs() < 1e-9);
        assert_eq!(config.lat_decimals, 6);
        assert_eq!(config.lng_decimals, 6);
    }
}
