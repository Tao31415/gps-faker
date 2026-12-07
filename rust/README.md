# gps-faker-rs

Minimal reimplementation of `gps-faker` in Rust, built on the open-source
[`idevice`](https://github.com/jkcoxson/idevice) crate (MIT).

**Scope: iOS 17+ only.** The legacy `com.apple.dt.simulatelocation` path (iOS 16 and
below) is intentionally not implemented. iOS 17+ uses `CoreDeviceProxy` → software
tunnel → RSD → DVT `LocationSimulation`, exactly like the Python version.

## Build

```bash
cargo build --release
ls -lh target/release/gps-faker-rs
```

The release profile uses `opt-level = "z"`, `lto = true`, `codegen-units = 1`,
`panic = "abort"` and `strip = true`. The resulting macOS arm64 binary is ~1.3 MB,
compared with ~29.5 MB for the Python/PyInstaller build.

Cross-building for Windows x86_64 / Linux x86_64 requires the corresponding Rust
targets and linkers (`rustup target add x86_64-pc-windows-gnu
x86_64-unknown-linux-gnu`, plus mingw-w64 / a Linux cross linker).

## Commands

```
gps-faker-rs info                       # device info JSON
gps-faker-rs loop --gps-file gps.json   # loop until Ctrl+C, then clear
gps-faker-rs clear                      # clear simulated location
gps-faker-rs doctor | version | update  # environment / version / self-update
```

Supported flags: `--lat`, `--lng`, `--interval`, `--count`, `--udid`, `--gps-file`,
`--quiet`, `--verbose`, `--check`, `--yes`.

## License

GPL-3.0-or-later, matching the Python implementation and the GPL dependencies it
replaces.
