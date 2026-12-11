#!/usr/bin/env bash
set -Eeuo pipefail

fail=0
check() {
  local label="$1"; shift
  if "$@"; then
    printf '[ OK ] %s\n' "$label"
  else
    printf '[MISSING] %s\n' "$label"
    fail=1
  fi
}

check "Linux x86_64 WSL environment" bash -c '[[ "$(uname -m)" == "x86_64" ]]'
check "Docker CLI" command -v docker
check "Docker Compose v2" docker compose version
check "ADB CLI" command -v adb
check "aapt (Android build-tools)" command -v aapt
check "unzip" command -v unzip
check "PowerShell interop" command -v powershell.exe
check "WSL kernel exposes binder filesystem" bash -c 'grep -qE "(^|[[:space:]])binder([[:space:]]|$)" /proc/filesystems'

if command -v docker >/dev/null 2>&1; then
  echo
  echo "Docker context: $(docker context show 2>/dev/null || echo unknown)"
  docker info --format 'Docker server: {{.OperatingSystem}} / {{.Architecture}}' 2>/dev/null || true
fi

if [[ ! -d /dev/binderfs ]]; then
  echo "[INFO] /dev/binderfs does not exist yet. After enabling BinderFS in the kernel, run:"
  echo "       sudo mkdir -p /dev/binderfs && sudo mount -t binder binder /dev/binderfs"
else
  echo "[INFO] /dev/binderfs exists; ensure it is mounted: mountpoint -q /dev/binderfs"
fi

if [[ "$fail" -ne 0 ]]; then
  echo
  echo "Resolve missing prerequisites. See README.md and docs/wsl2-kernel.md."
  exit 1
fi
