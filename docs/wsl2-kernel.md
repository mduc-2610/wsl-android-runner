# WSL2 kernel setup for ReDroid

ReDroid is not a conventional Android emulator VM. It runs Android in a container but depends on Android-related kernel features in the Linux host kernel. The stock WSL2 kernel may not expose every required feature for a given WSL build, so verify first and build a custom kernel only when needed.

## 1. Install kernel build dependencies

Run inside the Ubuntu WSL2 distribution that will host the Docker Engine:

```bash
sudo apt update
sudo apt install -y build-essential bc bison flex git libelf-dev libssl-dev dwarves
```

## 2. Build a WSL kernel with BinderFS and DMA-BUF heaps

From the project root:

```bash
./scripts/build-wsl-kernel.sh
```

The helper clones the current Microsoft WSL2 kernel source, starts from `Microsoft/config-wsl`, enables Binder IPC/BinderFS, DMA-BUF heap, and Docker bridge/NAT networking options, builds the kernel, and copies `bzImage` to `%UserProfile%\\wsl-kernels\\bzImage-redroid` when Windows interop is available.

For reproducible builds, check out a specific Microsoft WSL kernel tag before building. The helper intentionally uses the repository's current default branch unless you pin a revision yourself.

## 3. Configure `%UserProfile%\\.wslconfig`

Open the file from PowerShell:

```powershell
notepad $env:USERPROFILE\.wslconfig
```

Merge the following into the existing `[wsl2]` section. Do not create a duplicate `[wsl2]` section if one already exists.

```ini
[wsl2]
kernel=C:\\Users\\<WindowsUser>\\wsl-kernels\\bzImage-redroid
```

Replace `<WindowsUser>` with the Windows profile directory name. The `kernel` setting is a Windows absolute path. This setting applies globally to WSL2 distributions, not only the Ubuntu distro.

Restart WSL from PowerShell:

```powershell
wsl --shutdown
wsl -d Ubuntu
```

Confirm the new kernel is active:

```bash
uname -r
```

## 4. Mount BinderFS

Inside the Ubuntu WSL2 distribution:

```bash
sudo mkdir -p /dev/binderfs
sudo mount -t binder binder /dev/binderfs
mountpoint -q /dev/binderfs && ls -la /dev/binderfs
```

If `mount -t binder` fails, check the kernel configuration and `dmesg`. Do not proceed to ReDroid until BinderFS is available.

To mount BinderFS automatically on each WSL startup, add an appropriate mount command to your distro startup configuration. For an initial test, manual mounting is simpler.

## 5. Docker Engine startup and networking

Docker Engine must be running inside this WSL2 distribution. If `docker.service` fails with an `iptables` error mentioning `addrtype` or the `nat-PREROUTING` chain, the active WSL kernel is missing Docker's required netfilter/NAT support. Rebuild the custom kernel with `./scripts/build-wsl-kernel.sh`, confirm `%UserProfile%\\.wslconfig` points to the newly built `bzImage-redroid`, then restart WSL from PowerShell:

```powershell
wsl --shutdown
wsl -d Ubuntu
```

In Ubuntu, verify the new kernel is active and start Docker:

```bash
uname -r
sudo systemctl reset-failed docker.service
sudo systemctl start docker.service
docker info
```

Do not work around this by disabling Docker's firewall management; ReDroid startup depends on the daemon and its normal container networking.

## 6. Important Docker Engine placement

Use a Docker Engine whose Linux daemon runs on the same WSL2 kernel where BinderFS is available. For this project, the simplest arrangement is Docker Engine installed inside the Ubuntu WSL2 distribution.

If you use Docker Desktop, its daemon may run in its own managed WSL environment. Do not assume that enabling WSL integration makes the custom kernel/BinderFS from your Ubuntu distro visible to that daemon. Verify the actual Docker host and kernel/device visibility before using it.

## References

- ReDroid WSL deployment guide: https://github.com/remote-android/redroid-doc/blob/master/deploy/wsl.md
- ReDroid deployment requirements: https://github.com/remote-android/redroid-doc/blob/master/deploy/README.md
- Microsoft WSL advanced settings (`.wslconfig`): https://learn.microsoft.com/en-us/windows/wsl/wsl-config
