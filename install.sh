#!/usr/bin/env bash
# Install / uninstall the Rust gps-faker binary from the latest GitHub Release.
#
# Usage:
#   ./install.sh                 # install (or reinstall) latest release
#   ./install.sh uninstall       # remove the installed binary
#   ./install.sh help            # show this help
#
# The repository is public. GITHUB_TOKEN is optional and only raises the
# GitHub API rate limit:
#   GITHUB_TOKEN=ghp_xxx ./install.sh
#
# Environment:
#   GPS_INSTALL_DIR   install directory (default: "$HOME/.local/bin")
#   GPS_ASSET         override the detected release asset name

set -euo pipefail

REPO="Tao31415/gps-faker"
API="https://api.github.com/repos/${REPO}/releases/latest"
INSTALL_DIR="${GPS_INSTALL_DIR:-$HOME/.local/bin}"
BINARY="gps"

usage() {
  sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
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

curl_auth() {
  # shellcheck disable=SC2046
  if [[ -n "${GITHUB_TOKEN:-}" ]]; then
    curl -fsSL --retry-all-errors --retry 5 --retry-delay 2 -H "Authorization: Bearer ${GITHUB_TOKEN}" -H "Accept: application/vnd.github+json" "$@"
  else
    curl -fsSL --retry-all-errors --retry 5 --retry-delay 2 -H "Accept: application/vnd.github+json" "$@"
  fi
}

json_field() {
  # $1 = raw JSON, $2 = key name
  printf '%s' "$1" | grep -o "\"$2\"[[:space:]]*:[[:space:]]*\"[^\"]*\"" | head -1 \
    | sed 's/.*:[[:space:]]*"\([^"]*\)"/\1/'
}

asset_url() {
  # $1 = raw JSON, $2 = asset file name. Match on the URL's basename: splitting
  # JSON on commas would separate an asset's "name" from its download URL.
  local release="$1" name="$2" url
  while IFS= read -r url; do
    case "$url" in
      */"$name") printf '%s\n' "$url"; return 0 ;;
    esac
  done < <(printf '%s' "$release" \
    | grep -o '"browser_download_url"[[:space:]]*:[[:space:]]*"[^"]*"' \
    | sed 's/.*:[[:space:]]*"\([^"]*\)"/\1/')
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
  local asset tag release binary_url sums_url expected actual
  command -v curl >/dev/null 2>&1 || fail "需要 curl"
  asset="$(detect_asset)"
  printf '获取最新版本信息…\n'
  release="$(curl_auth "$API")" || fail "无法访问 GitHub API（可能是速率限制，请设置 GITHUB_TOKEN）"
  tag="$(json_field "$release" tag_name)"
  [[ -n "$tag" ]] || fail "暂无 Release 或 API 响应异常（可设置 GITHUB_TOKEN 后重试）"

  binary_url="$(asset_url "$release" "$asset")"
  sums_url="$(asset_url "$release" "SHA256SUMS")"
  [[ -n "$binary_url" ]] || fail "Release 中没有资产 $asset"
  [[ -n "$sums_url" ]] || fail "Release 中没有 SHA256SUMS"

  tmp="$(mktemp -d)"
  trap 'rm -rf "${tmp:-}"' EXIT
  printf '下载 %s（%s）…\n' "$tag" "$asset"
  curl_auth -o "$tmp/$asset" "$binary_url" \
    || fail "下载二进制失败（release-assets.githubusercontent.com 连接异常）。可尝试开启/关闭代理后重试：proxy 或 unproxy"
  curl_auth -o "$tmp/SHA256SUMS" "$sums_url" \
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
