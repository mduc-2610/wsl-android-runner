#!/usr/bin/env bash
set -Eeuo pipefail

# Build a custom Microsoft WSL2 kernel for ReDroid and native Docker CE.
#
# The build enables the requested Android Binder/DMA-BUF features and both
# iptables-legacy and iptables-nft Netfilter paths. It also packages the
# matching kernel modules into a WSL kernelModules VHDX.
#
# Optional environment variables:
#   WSL_KERNEL_DIR          Kernel source checkout (default: ~/src/WSL2-Linux-Kernel)
#   WSL_KERNEL_BRANCH       Microsoft WSL kernel branch (default: linux-msft-wsl-6.18.y)
#   WSL_KERNEL_JOBS         Parallel build jobs (default: nproc)
#   WSL_KERNEL_OUTPUT_DIR   Windows-accessible output directory (default: %USERPROFILE%\\wsl-kernels)
#   BUILD_WSL_ARTIFACTS     Set to 0 to build only the kernel image (default: 1)

readonly REPO="https://github.com/microsoft/WSL2-Linux-Kernel.git"
WORK_DIR="${WSL_KERNEL_DIR:-$HOME/src/WSL2-Linux-Kernel}"
BRANCH="${WSL_KERNEL_BRANCH:-linux-msft-wsl-6.18.y}"
JOBS="${WSL_KERNEL_JOBS:-$(nproc)}"
BUILD_WSL_ARTIFACTS="${BUILD_WSL_ARTIFACTS:-1}"

log() { printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || die "WSL_KERNEL_JOBS must be a positive integer; got '$JOBS'."
[[ "$BUILD_WSL_ARTIFACTS" == "0" || "$BUILD_WSL_ARTIFACTS" == "1" ]] || die "BUILD_WSL_ARTIFACTS must be 0 or 1."

case "$(uname -m)" in
  x86_64)
    ARCH="x86"
    KERNEL_IMAGE_REL="arch/x86/boot/bzImage"
    BASE_CONFIG_REL="arch/x86/configs/config-wsl"
    ;;
  aarch64)
    ARCH="arm64"
    KERNEL_IMAGE_REL="arch/arm64/boot/Image"
    BASE_CONFIG_REL="arch/arm64/configs/config-wsl"
    ;;
  *)
    die "Unsupported build architecture '$(uname -m)'. Build from x86_64 or aarch64 WSL."
    ;;
esac

# Check build tools before cloning/building. Install the listed Ubuntu packages
# if any command is missing.
REQUIRED_COMMANDS=(git make gcc flex bison bc pahole perl python3 openssl rsync cpio depmod pkg-config)
if [[ "$BUILD_WSL_ARTIFACTS" == "1" ]]; then
  REQUIRED_COMMANDS+=(qemu-img mke2fs awk)
fi
MISSING=()
for cmd in "${REQUIRED_COMMANDS[@]}"; do
  command -v "$cmd" >/dev/null 2>&1 || MISSING+=("$cmd")
done
if ((${#MISSING[@]})); then
  cat >&2 <<'MSG'
Missing build tools. Install the Ubuntu dependencies with:

  sudo apt update
  sudo apt install -y git build-essential flex bison dwarves libssl-dev \
    libelf-dev libdw-dev bc python3 cpio qemu-utils rsync e2fsprogs kmod

Then rerun this script.
MSG
  printf 'Missing commands: %s\n' "${MISSING[*]}" >&2
  exit 1
fi

mkdir -p "$(dirname "$WORK_DIR")"

if [[ ! -d "$WORK_DIR/.git" ]]; then
  log "Cloning Microsoft WSL kernel branch '$BRANCH'"
  git clone --depth=1 --branch "$BRANCH" "$REPO" "$WORK_DIR"
else
  log "Updating existing kernel checkout to '$BRANCH'"
  if ! git -C "$WORK_DIR" diff --quiet || ! git -C "$WORK_DIR" diff --cached --quiet; then
    die "Kernel source has tracked local changes. Commit/stash them before updating, or use a separate WSL_KERNEL_DIR."
  fi
  git -C "$WORK_DIR" fetch --depth=1 origin "$BRANCH"
  git -C "$WORK_DIR" checkout -B "$BRANCH" FETCH_HEAD
fi

cd "$WORK_DIR"

BASE_CONFIG="$WORK_DIR/Microsoft/config-wsl"
if [[ ! -f "$BASE_CONFIG" ]]; then
  BASE_CONFIG="$WORK_DIR/$BASE_CONFIG_REL"
fi
[[ -f "$BASE_CONFIG" ]] || die "Cannot find Microsoft's WSL config (looked for Microsoft/config-wsl and $BASE_CONFIG_REL)."

log "Cleaning previous in-tree kernel build outputs"
# mrproper also removes stale generated headers from interrupted builds.
make ARCH="$ARCH" mrproper
cp "$BASE_CONFIG" .config

log "Enabling ReDroid, Docker CE and WSL kernel features"
# ReDroid: Android Binder IPC/BinderFS and DMA-BUF heaps.
# This WSL 6.18 tree has no umbrella CONFIG_ANDROID symbol; Binder options
# are configured directly in drivers/android/Kconfig.
./scripts/config --enable CONFIG_IPV6
./scripts/config --enable CONFIG_ANDROID_BINDER_IPC
./scripts/config --enable CONFIG_ANDROID_BINDERFS
./scripts/config --set-str CONFIG_ANDROID_BINDER_DEVICES "binder,hwbinder,vndbinder"
./scripts/config --enable CONFIG_DMABUF_HEAPS
./scripts/config --enable CONFIG_DMABUF_HEAPS_SYSTEM

# Docker bridge networking and overlay filesystem.
./scripts/config --enable CONFIG_BRIDGE
./scripts/config --enable CONFIG_BRIDGE_NETFILTER
./scripts/config --enable CONFIG_VETH
./scripts/config --enable CONFIG_OVERLAY_FS

# Common Netfilter/connection-tracking/NAT infrastructure.
./scripts/config --enable CONFIG_NETFILTER
./scripts/config --enable CONFIG_NETFILTER_ADVANCED
./scripts/config --enable CONFIG_NF_CONNTRACK
./scripts/config --enable CONFIG_NF_NAT
./scripts/config --enable CONFIG_NETFILTER_XTABLES

# iptables-legacy: Linux 6.13+ has a separate legacy Xtables gate and
# IP_NF_IPTABLES_LEGACY produces the ip_tables kernel module.
./scripts/config --enable CONFIG_NETFILTER_XTABLES_LEGACY
./scripts/config --enable CONFIG_IP_NF_IPTABLES_LEGACY
./scripts/config --enable CONFIG_IP_NF_FILTER
./scripts/config --enable CONFIG_IP_NF_NAT
./scripts/config --enable CONFIG_NETFILTER_XT_MATCH_ADDRTYPE
./scripts/config --enable CONFIG_NETFILTER_XT_TARGET_MASQUERADE

# IPv6 legacy ip6tables support (IPv6 itself is enabled above).
./scripts/config --enable CONFIG_IP6_NF_IPTABLES_LEGACY
./scripts/config --enable CONFIG_IP6_NF_FILTER
./scripts/config --enable CONFIG_IP6_NF_NAT

# iptables-nft/nftables support. Docker's previous logs showed the nf_tables
# iptables frontend, so keep this backend available as well as legacy.
./scripts/config --enable CONFIG_NF_TABLES
./scripts/config --enable CONFIG_NF_TABLES_INET
./scripts/config --enable CONFIG_NFT_NAT
./scripts/config --enable CONFIG_NFT_MASQ
./scripts/config --enable CONFIG_NFT_COMPAT

# Use a distinguishable release string so modules from the stock WSL kernel
# cannot be mistaken for modules built with this custom config.
./scripts/config --set-str CONFIG_LOCALVERSION "-microsoft-standard-WSL2-redroid"
./scripts/config --disable CONFIG_LOCALVERSION_AUTO

log "Resolving kernel configuration dependencies"
make ARCH="$ARCH" olddefconfig

# A kernel option may legitimately resolve to 'm' when it is tristate and
# Kconfig dependencies cap it at module level. This is expected for options
# such as CONFIG_IP_NF_FILTER. The modules are included in the WSL VHDX below.
require_enabled() {
  local symbol="$1"
  local setting
  setting="$(grep -E "^${symbol}=(y|m)$" .config || true)"
  if [[ -z "$setting" ]]; then
    printf 'ERROR: %s is disabled or unresolved by Kconfig. Current setting: ' "$symbol" >&2
    grep -E "^${symbol}=|^# ${symbol} is not set$" .config >&2 || echo "unset" >&2
    exit 1
  fi
}

REQUIRED_ENABLED=(
  CONFIG_IPV6
  CONFIG_ANDROID_BINDER_IPC
  CONFIG_ANDROID_BINDERFS
  CONFIG_DMABUF_HEAPS
  CONFIG_DMABUF_HEAPS_SYSTEM
  CONFIG_BRIDGE
  CONFIG_BRIDGE_NETFILTER
  CONFIG_VETH
  CONFIG_OVERLAY_FS
  CONFIG_NETFILTER
  CONFIG_NETFILTER_ADVANCED
  CONFIG_NF_CONNTRACK
  CONFIG_NF_NAT
  CONFIG_NETFILTER_XTABLES
  CONFIG_NETFILTER_XTABLES_LEGACY
  CONFIG_IP_NF_IPTABLES_LEGACY
  CONFIG_IP_NF_FILTER
  CONFIG_IP_NF_NAT
  CONFIG_NETFILTER_XT_MATCH_ADDRTYPE
  CONFIG_NETFILTER_XT_TARGET_MASQUERADE
  CONFIG_IP6_NF_IPTABLES_LEGACY
  CONFIG_IP6_NF_FILTER
  CONFIG_IP6_NF_NAT
  CONFIG_NF_TABLES
  CONFIG_NF_TABLES_INET
  CONFIG_NFT_NAT
  CONFIG_NFT_MASQ
  CONFIG_NFT_COMPAT
  CONFIG_MODULES
)
for symbol in "${REQUIRED_ENABLED[@]}"; do
  require_enabled "$symbol"
done

# Module support itself must be built into the kernel because WSL loads the
# separately packaged modules VHDX at startup.
grep -qx 'CONFIG_MODULES=y' .config || die "CONFIG_MODULES must be built into the kernel (CONFIG_MODULES=y)."

grep -qx 'CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"' .config || \
  die "CONFIG_ANDROID_BINDER_DEVICES did not retain the requested Binder device list."

KERNEL_RELEASE="$(make -s ARCH="$ARCH" kernelrelease)"
log "Resolved kernel release: $KERNEL_RELEASE"

log "Building kernel with $JOBS parallel jobs"
make -j"$JOBS" ARCH="$ARCH"

KERNEL_IMAGE="$WORK_DIR/$KERNEL_IMAGE_REL"
[[ -s "$KERNEL_IMAGE" ]] || die "Kernel build completed but image was not found: $KERNEL_IMAGE"

# Determine a Windows-accessible output directory. The user may override it
# with WSL_KERNEL_OUTPUT_DIR if Windows interop is unavailable.
WIN_PROFILE_WIN=""
if [[ -n "${WSL_KERNEL_OUTPUT_DIR:-}" ]]; then
  OUTPUT_DIR="$WSL_KERNEL_OUTPUT_DIR"
elif command -v powershell.exe >/dev/null 2>&1 && command -v wslpath >/dev/null 2>&1; then
  WIN_PROFILE_WIN="$(powershell.exe -NoProfile -NonInteractive -Command '[Console]::Write($env:USERPROFILE)' 2>/dev/null | tr -d '\r\n' || true)"
  [[ -n "$WIN_PROFILE_WIN" ]] || die "Could not read Windows USERPROFILE. Set WSL_KERNEL_OUTPUT_DIR explicitly."
  WIN_PROFILE="$(wslpath -u "$WIN_PROFILE_WIN")"
  OUTPUT_DIR="$WIN_PROFILE/wsl-kernels"
else
  OUTPUT_DIR="$HOME/wsl-kernels"
  log "Windows interop is unavailable; artifacts will be written to $OUTPUT_DIR."
fi

mkdir -p "$OUTPUT_DIR"
KERNEL_DEST="$OUTPUT_DIR/bzImage-redroid"
install -m 0644 "$KERNEL_IMAGE" "$KERNEL_DEST"

MODULES_VHDX_DEST=""
if [[ "$BUILD_WSL_ARTIFACTS" == "1" ]]; then
  log "Building and packaging kernel modules, UAPI headers and perf for WSL"
  MODULES_STAGE="$WORK_DIR/modules"
  HEADERS_STAGE="$WORK_DIR/headers"
  PERF_STAGE="$WORK_DIR/perf"
  MODULES_VHDX_STAGE="$WORK_DIR/modules-redroid.vhdx"

  rm -rf "$MODULES_STAGE" "$HEADERS_STAGE" "$PERF_STAGE" "$MODULES_VHDX_STAGE"
  mkdir -p "$MODULES_STAGE" "$HEADERS_STAGE" "$PERF_STAGE"

  make ARCH="$ARCH" INSTALL_MOD_PATH="$MODULES_STAGE" modules_install

  # Fail early if Kconfig selected a required networking feature as a module
  # but modules_install did not place that module in the WSL modules image.
  require_staged_module_if_m() {
    local symbol="$1"
    local module="$2"
    if grep -qx "${symbol}=m" .config; then
      if ! find "$MODULES_STAGE/lib/modules/$KERNEL_RELEASE" -type f \
          \( -name "${module}.ko" -o -name "${module}.ko.*" \) -print -quit | grep -q .; then
        die "$symbol is set to m, but ${module}.ko was not installed under $MODULES_STAGE/lib/modules/$KERNEL_RELEASE."
      fi
      log "Verified staged kernel module: ${module}.ko (from ${symbol}=m)"
    fi
  }

  require_staged_module_if_m CONFIG_IP_NF_IPTABLES_LEGACY ip_tables
  require_staged_module_if_m CONFIG_IP_NF_FILTER iptable_filter
  require_staged_module_if_m CONFIG_IP_NF_NAT iptable_nat
  require_staged_module_if_m CONFIG_NF_CONNTRACK nf_conntrack
  require_staged_module_if_m CONFIG_NF_NAT nf_nat
  require_staged_module_if_m CONFIG_NETFILTER_XT_MATCH_ADDRTYPE xt_addrtype
  require_staged_module_if_m CONFIG_NETFILTER_XT_TARGET_MASQUERADE xt_MASQUERADE
  require_staged_module_if_m CONFIG_NF_TABLES nf_tables
  require_staged_module_if_m CONFIG_NFT_NAT nft_nat
  require_staged_module_if_m CONFIG_NFT_MASQ nft_masq

  make ARCH="$ARCH" INSTALL_HDR_PATH="$HEADERS_STAGE" headers_install
  make -C tools/perf NO_JEVENTS=1 NO_JVMTI=1 NO_LIBTRACEEVENT=1 \
    install DESTDIR="$PERF_STAGE" prefix=/

  [[ -x "$PERF_STAGE/bin/perf" ]] || die "perf build did not produce $PERF_STAGE/bin/perf."

  [[ -f ./Microsoft/scripts/gen_artifacts_vhdx.sh ]] || \
    die "Microsoft/scripts/gen_artifacts_vhdx.sh is missing from this kernel checkout."
  bash ./Microsoft/scripts/gen_artifacts_vhdx.sh \
    "$MODULES_STAGE" "$HEADERS_STAGE" "$PERF_STAGE" \
    "$KERNEL_RELEASE" "$MODULES_VHDX_STAGE"

  MODULES_VHDX_DEST="$OUTPUT_DIR/modules-redroid.vhdx"
  install -m 0644 "$MODULES_VHDX_STAGE" "$MODULES_VHDX_DEST"
fi

windows_ini_path() {
  local path="$1"
  local win_path
  win_path="$(wslpath -w "$path" | tr -d '\r\n')"
  # .wslconfig requires backslashes to be escaped.
  printf '%s' "${win_path//\\/\\\\}"
}

log "Build completed"
printf '\nKernel image: %s\n' "$KERNEL_DEST"
printf 'Kernel release: %s\n' "$KERNEL_RELEASE"
if [[ -n "$MODULES_VHDX_DEST" ]]; then
  printf 'Kernel modules VHDX: %s\n' "$MODULES_VHDX_DEST"
fi

if command -v wslpath >/dev/null 2>&1; then
  printf '\nAdd/merge these keys under the existing [wsl2] section in %%UserProfile%%\\.wslconfig:\n'
  printf '[wsl2]\n'
  printf 'kernel=%s\n' "$(windows_ini_path "$KERNEL_DEST")"
  if [[ -n "$MODULES_VHDX_DEST" ]]; then
    printf 'kernelModules=%s\n' "$(windows_ini_path "$MODULES_VHDX_DEST")"
  fi
  cat <<'MSG'

Do not add a second [wsl2] section if one already exists. Preserve your other
settings, save the file, then run this from Windows PowerShell:

  wsl --shutdown

Start Ubuntu again and verify the custom kernel before starting Docker.
MSG
else
  printf '\nCopy the artifacts to a Windows-accessible path and set kernel= (and\n'
  printf 'kernelModules= when built) in %%UserProfile%%\\.wslconfig.\n'
fi
