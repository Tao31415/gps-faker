# Changelog

Changes are grouped by release. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [v0.3.4] - 2026-12-22

### Added
- `Makefile` with OS/arch detection for release builds (`make release`, `make test`, `make clean`), producing `dist/gps-<os>-<arch>[.exe]` matching the release asset names.

### Fixed
- `gps update` now automatically replaces the running executable instead of only staging `gps.new` (Unix rename; Windows `.old` rotation with rollback on failure).
- Failed downloads caused by curl `--retry` exiting 0 on TLS errors now report the curl error instead of a misleading `No such file or directory (os error 2)`.

## [v0.3.3] - 2026-12-22

### Changed
- GPS jitter now picks a uniform random point inside a 10m x 10m square centered on the configured coordinate (was: appending random decimal digits up to 10 places). Output keeps the same number of decimal places as the input.
- Default behavior: with no arguments, `gps.json` in the current directory is used as the center and jitter is enabled; explicit `--lat`/`--lng` are also treated as a jitter center.

### Fixed
- Windows embedded usbmux now stops Apple Mobile Device Service (AMDS) cleanly via the SCM (`SERVICE_CONTROL_STOP`) when started, and restarts it on exit. This avoids the failure-recovery "restart on failure" that revived AMDS 60s after a forced kill, and no longer requires killing a SYSTEM process directly.

## [v0.3.2] - 2026-12-08

### Fixed
- `gps update` now marks the staged `gps.new` binary executable on Unix (`0o755`), so it can be swapped in without an extra `chmod`.

## [v0.3.1] - 2026-12-08

### Changed
- `gps update` and `install.sh` no longer call the GitHub REST API. They use the public `releases/latest/download` redirect endpoint instead, removing the 60 requests/hour unauthenticated rate limit and the need for `GITHUB_TOKEN`. A 403 no longer occurs during update/install.

### Fixed
- Transient-only retries: curl no longer retries permanent HTTP errors such as 403/404, so failures are reported once instead of six times.
- Documented Windows Apple Mobile Device Service (AMDS) troubleshooting steps.

## [v0.3.0] - 2026-12-08

### Added
- Embedded usbmux server for Linux and WSL, and embedded netmuxd usbmux server for Windows builds — no external usbmuxd installation required on those platforms.

## [v0.2.1] - 2026-12-07

### Fixed
- Startup banner and help text label corrected from `gps-faker-rs` to `gps-faker`.

## [v0.2.0] - 2026-12-07

### Changed
- `main` is now a Rust-only project built on the open-source `idevice` crate; the Python implementation moved to the `python-branch` branch.
- Binary size reduced from ~29.5 MB (Python/PyInstaller) to ~1.3 MB.
- iOS 17+ only: `CoreDeviceProxy` → software tunnel → RSD → DVT `LocationSimulation`.
- CI gates all three-platform tests before building, then publishes release assets with `SHA256SUMS`.
- `install.sh` installs the Rust binary from GitHub Releases via curl.
- Default GPS coordinates changed to `30.489749, 114.464684`.

## [v0.1.0] - 2026-12-06

### Added
- Initial Python release: `info`, `loop`, `clear`, `doctor`, `version`, `update`.
- Graceful shutdown on SIGINT/SIGTERM with automatic location clearing.
- Readable stderr logs and JSON events on stdout, ASCII startup banner.
- Multi-platform PyInstaller binaries and installer script.
