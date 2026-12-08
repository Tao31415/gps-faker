//! Embedded usbmux server, powered by a vendored netmuxd.
//!
//! Windows: private loopback TCP port (never touches port 27015 / AMDS).
//! Linux:   private Unix socket in the temp dir (never touches /var/run/usbmuxd).

use idevice::usbmuxd::{Connection, UsbmuxdAddr, UsbmuxdConnection};
use netmuxd::config::NetmuxdConfig;
use std::time::Duration;

#[cfg(windows)]
fn private_addr() -> Result<(UsbmuxdAddr, NetmuxdConfig), String> {
    use std::net::{SocketAddr, TcpListener};

    let listener = TcpListener::bind("127.0.0.1:0")
        .map_err(|e| format!("无法分配私有 usbmux 端口: {}", e))?;
    let port = listener
        .local_addr()
        .map_err(|e| format!("读取私有 usbmux 端口失败: {}", e))?
        .port();
    drop(listener);

    let config = NetmuxdConfig {
        port,
        host: Some("127.0.0.1".to_string()),
        plist_storage: None,
        use_heartbeat: false,
        use_mdns: false,
        use_usb: true,
        apple_mux: true,
        kill_amds: false,
        restart_amds_on_exit: false,
        upstream: None,
    };
    Ok((
        UsbmuxdAddr::TcpSocket(SocketAddr::from(([127, 0, 0, 1], port))),
        config,
    ))
}

#[cfg(target_os = "linux")]
fn private_addr() -> Result<(UsbmuxdAddr, NetmuxdConfig), String> {
    let path = std::env::temp_dir().join(format!("gps-faker-usbmuxd-{}.sock", std::process::id()));
    let path = path
        .to_str()
        .ok_or_else(|| "临时目录路径不是合法 UTF-8".to_string())?
        .to_string();

    let config = NetmuxdConfig {
        port: 27015, // unused: no TCP listener on Linux
        host: None,
        plist_storage: None,
        use_heartbeat: false,
        use_unix: true,
        use_mdns: false,
        use_usb: true,
        apple_mux: false, // ignored on non-Windows; nusb backend is used
        upstream: None,
        socket_path: path.clone(),
    };
    Ok((UsbmuxdAddr::UnixSocket(path), config))
}

async fn connect(addr: &UsbmuxdAddr) -> Result<Box<dyn idevice::ReadWrite>, String> {
    addr.to_socket().await.map_err(|e| format!("连接内置 usbmux 失败: {:?}", e))
}

/// Start the embedded usbmux server and return the address clients should use.
pub async fn start() -> Result<UsbmuxdAddr, String> {
    let (addr, config) = private_addr()?;

    tokio::spawn(async move {
        netmuxd::embed::serve(config).await;
    });

    // Wait until the server is listening and USB discovery has registered the
    // phone. Otherwise the first ListDevices can race hotplug (or the first
    // pairing prompt) and return an empty list even though the device is there.
    let wait_ms = std::env::var("GPS_USB_WAIT_MS")
        .ok()
        .and_then(|v| v.parse::<u64>().ok())
        .unwrap_or(10_000);
    let attempts = (wait_ms / 50).max(1);
    for _ in 0..attempts {
        if let Ok(socket) = connect(&addr).await {
            let mut mux = UsbmuxdConnection::new(socket, 1);
            if let Ok(devices) = mux.get_devices().await
                && devices.iter().any(|d| d.connection_type == Connection::Usb)
            {
                return Ok(addr);
            }
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    // No device (or a slow one): return the address anyway so callers produce
    // their usual "device not found" error instead of hanging.
    Ok(addr)
}

pub fn describe() -> &'static str {
    #[cfg(windows)]
    {
        "内置 netmuxd（Apple 驱动后端，私有端口）"
    }
    #[cfg(target_os = "linux")]
    {
        "内置 netmuxd（nusb 后端，私有 Unix socket）"
    }
}
