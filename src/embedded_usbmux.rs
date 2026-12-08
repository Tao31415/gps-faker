//! Windows-only embedded usbmuxd server, powered by a vendored netmuxd.
//! Started as a Tokio task inside the gps process and exposed on a private
//! loopback port so it never conflicts with Apple Mobile Device Service.

use idevice::usbmuxd::{Connection, UsbmuxdAddr, UsbmuxdConnection};
use netmuxd::config::NetmuxdConfig;
use std::net::{SocketAddr, TcpListener};
use std::time::Duration;
use tokio::net::TcpStream;

fn private_port() -> Result<u16, String> {
    let listener = TcpListener::bind("127.0.0.1:0")
        .map_err(|e| format!("无法分配私有 usbmux 端口: {}", e))?;
    let port = listener
        .local_addr()
        .map_err(|e| format!("读取私有 usbmux 端口失败: {}", e))?
        .port();
    drop(listener);
    Ok(port)
}

/// Start the embedded usbmux server and return the address clients should use.
pub async fn start() -> Result<UsbmuxdAddr, String> {
    let port = private_port()?;
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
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

    tokio::spawn(async move {
        netmuxd::embed::serve(config).await;
    });

    // Wait until the server is listening and USB discovery has registered the
    // phone. Otherwise the first ListDevices can race hotplug and return an
    // empty list even though the device is connected.
    for _ in 0..100 {
        if let Ok(socket) = TcpStream::connect(addr).await {
            let mut mux = UsbmuxdConnection::new(Box::new(socket), 1);
            if let Ok(devices) = mux.get_devices().await
                && devices.iter().any(|d| d.connection_type == Connection::Usb)
            {
                return Ok(UsbmuxdAddr::TcpSocket(addr));
            }
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    // No device (or a slow one): return the address anyway so callers produce
    // their usual "device not found" error instead of hanging.
    Ok(UsbmuxdAddr::TcpSocket(addr))
}

pub fn describe() -> &'static str {
    "内置 netmuxd（Apple 驱动后端，私有端口）"
}
