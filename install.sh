#!/usr/bin/env bash
# Install / uninstall the Rust gps-faker binary from the latest GitHub Release.
#
# Usage:
#   ./install.sh                 # install (or reinstall) latest release
#   ./install.sh uninstall       # remove the installed binary
#   ./install.sh help            # show this help
#
# Downloads go through GitHub's public "latest/download" redirect endpoint.
# No GitHub API is used, so there is no 60 req/hour rate limit and no token
# is needed.
#
# Environment:
#   GPS_INSTALL_DIR   install directory (default: "$HOME/.local/bin")
#   GPS_ASSET         override the detected release asset name

set -euo pipefail

REPO="Tao31415/gps-faker"
BASE="https://github.com/${REPO}/releases/latest/download"
INSTALL_DIR="${GPS_INSTALL_DIR:-$HOME/.local/bin}"
BINARY="gps"

usage() {
  sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
}

fail() {
  printf '错误: %s\n' "$*" >&2
  exit 1
}

detect_asset() {
  if [[ -n "${GPS_ASSET:-}" ]]; then
    printf '%s\n' "$GPS_ASSET"
    return
  fi
  local os arch
  os="$(uname -s)"
  arch="$(uname -m)"
  case "$os" in
    Darwin)
      [[ "$arch" == "arm64" ]] || fail "macOS 仅提供 arm64 二进制（当前 $arch）"
      printf 'gps-macos-arm64\n'
      ;;
    Linux)
      [[ "$arch" == "x86_64" ]] || fail "Linux 仅提供 x86_64 二进制（当前 $arch）"
      printf 'gps-linux-x86_64\n'
      ;;
    MINGW*|MSYS*|CYGWIN*)
      printf 'gps-windows-x86_64.exe\n'
      ;;
    *)
      fail "不支持的操作系统: $os"
      ;;
  esac
}

fetch() {
  # Retry only transient failures; a 403/404 is permanent and must not be retried.
  curl -fsSL --connect-timeout 15 --max-time 300 \
    --retry 3 --retry-connrefused --retry-delay 2 "$@"
}

latest_tag() {
  local headers
  headers="$(curl -sSIL --max-time 20 "$BASE/SHA256SUMS" 2>/dev/null || true)"
  printf '%s\n' "$headers" | tr -d '\r' \
    | grep -i -m1 '^location:' \
    | sed -n 's#.*/releases/download/\([^/]*\)/.*#\1#p'
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  else
    fail "需要 sha256sum 或 shasum 来校验下载文件"
  fi
}

do_install() {
  local asset tag expected actual target
  command -v curl >/dev/null 2>&1 || fail "需要 curl"
  asset="$(detect_asset)"
  tag="$(latest_tag)"
  [[ -n "$tag" ]] || tag="最新版本"

  tmp="$(mktemp -d)"
  trap 'rm -rf "${tmp:-}"' EXIT
  printf '下载 %s（%s）…\n' "$tag" "$asset"
  fetch -o "$tmp/$asset" "$BASE/$asset" \
    || fail "下载二进制失败，请检查网络或代理（proxy / unproxy）"
  fetch -o "$tmp/SHA256SUMS" "$BASE/SHA256SUMS" \
    || fail "下载 SHA256SUMS 失败，请检查网络或代理"

  expected="$(awk -v n="$asset" '$2 == n || $2 == "*" n {print $1}' "$tmp/SHA256SUMS")"
  [[ -n "$expected" ]] || fail "SHA256SUMS 中没有 $asset"
  actual="$(sha256_of "$tmp/$asset")"
  [[ "$actual" == "$expected" ]] || fail "SHA256 校验失败（期望 $expected，实际 $actual）"

  mkdir -p "$INSTALL_DIR"
  if [[ "$asset" == *.exe ]]; then
    target="$INSTALL_DIR/gps.exe"
  else
    target="$INSTALL_DIR/$BINARY"
  fi
  cp "$tmp/$asset" "$target"
  chmod +x "$target"
  printf '已安装 %s 到 %s\n' "$tag" "$target"
  case ":$PATH:" in
    *":$INSTALL_DIR:"*) ;;
    *) printf '提示: 将 %s 加入 PATH 后即可直接运行 gps\n' "$INSTALL_DIR" ;;
  esac
  printf '运行 `%s doctor` 检查运行环境。\n' "$target"
}

do_uninstall() {
  local removed=0 target
  for target in "$INSTALL_DIR/gps" "$INSTALL_DIR/gps.exe"; do
    if [[ -e "$target" ]]; then
      rm -f "$target"
      printf '已删除 %s\n' "$target"
      removed=1
    fi
  done
  [[ "$removed" == 1 ]] || printf '未找到已安装的 gps（安装目录 %s）\n' "$INSTALL_DIR"
}

case "${1:-install}" in
  install) do_install ;;
  uninstall|remove) do_uninstall ;;
  help|-h|--help) usage ;;
  *) fail "未知命令: $1（可用: install / uninstall / help）" ;;
esac
