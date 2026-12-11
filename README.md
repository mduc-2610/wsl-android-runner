# Android Runner for WSL2 (ReDroid + ADB + scrcpy)

A small CLI project for starting an Android container in WSL2, installing an APK, launching its main activity, and opening its screen in a native Windows GUI window through **scrcpy**.

Target setup:

- Windows 11 + WSL2 (Ubuntu x86_64)
- Docker Engine running inside the same WSL2 distribution/kernel
- ReDroid Android container (`redroid/redroid:14.0.0-latest` by default)
- APKs containing x86 and/or x86_64 native libraries (or APKs without native libraries)
- Windows scrcpy GUI connected to the forwarded ADB TCP port

> **Important:** this is a project scaffold, not a prebuilt emulator runtime. ReDroid requires host kernel features such as BinderFS and DMA-BUF heaps. A stock WSL2 kernel may not have the required options enabled. Complete the kernel setup below before starting the Android container. The project has not been run against your specific Windows/WSL machine.

## 1. Architecture

```text
Windows 11
  └─ scrcpy.exe (native Windows GUI)
       │ ADB TCP, 127.0.0.1:5555
       ▼
WSL2 Ubuntu
  ├─ android-runner (CLI)
  ├─ adb + aapt
  └─ Docker Engine
       └─ ReDroid container
            └─ Android OS + ART + installed APK

WSL2 host kernel: Binder IPC / BinderFS / DMA-BUF heaps
```

ReDroid is containerized Android, not a nested Hyper-V Android VM. The Windows GUI is provided by scrcpy; Android itself runs in the WSL2 Linux environment.

## 2. Prerequisites

### Windows

1. Windows 11 with WSL2 enabled.
2. Ubuntu (or another supported Linux distribution) installed as WSL2.
3. Install the official Windows scrcpy release that matches your Windows architecture (for example, Windows x64 on an x64 PC), and add the folder containing `scrcpy.exe` and `adb.exe` to Windows `PATH`.
   - Releases: https://github.com/Genymobile/scrcpy/releases
   - The helper expects `scrcpy.exe` to be discoverable by PowerShell. Alternatively set `SCRCPY_PATH` in `.env` to its full Windows path.
4. Ensure WSL interoperability is enabled so `powershell.exe` can be invoked from WSL.

### Inside WSL2 Ubuntu

Install the CLI tools:

```bash
sudo apt update
sudo apt install -y adb aapt unzip
```

Install Docker Engine and Docker Compose v2 **inside this same WSL2 distribution**, or otherwise ensure the Docker daemon is running on the same WSL2 kernel where BinderFS is enabled. Docker install guide: https://docs.docker.com/engine/install/ubuntu/

Check prerequisites:

```bash
./scripts/check-host.sh
```

The check may report BinderFS missing until the custom-kernel step is completed.

## 3. Configure WSL2 kernel features

ReDroid's WSL2 deployment guide lists kernel options for Binder IPC/BinderFS and DMA-BUF heaps. See [docs/wsl2-kernel.md](docs/wsl2-kernel.md).

Quick setup:

```bash
sudo apt install -y build-essential bc bison flex git libelf-dev libssl-dev dwarves
./scripts/build-wsl-kernel.sh
```

Then merge this into `%UserProfile%\\.wslconfig` on Windows (do not duplicate an existing `[wsl2]` section):

```ini
[wsl2]
kernel=C:\\Users\\<WindowsUser>\\wsl-kernels\\bzImage-redroid
```

Restart WSL in PowerShell:

```powershell
wsl --shutdown
wsl -d Ubuntu
```

Mount BinderFS in WSL:

```bash
sudo mkdir -p /dev/binderfs
sudo mount -t binder binder /dev/binderfs
mountpoint -q /dev/binderfs && ls -la /dev/binderfs
```

Do not continue until BinderFS mounts successfully. See [docs/wsl2-kernel.md](docs/wsl2-kernel.md) for details and caveats.

## 4. Configure the project

The project includes a default `.env`. Review it before starting:

```dotenv
ANDROID_IMAGE=redroid/redroid:14.0.0-latest
ANDROID_CONTAINER_NAME=android-runner
ANDROID_DATA_VOLUME=android-runner-data
ADB_PORT=5555
ANDROID_WIDTH=1080
ANDROID_HEIGHT=1920
ANDROID_DPI=320
ANDROID_FPS=30
SCRCPY_PATH=
```

- The default image is the standard multi-ABI `amd64` ReDroid image, **not** the `_64only` variant. This is intentional because 32-bit x86 APKs may require 32-bit Android ABI support.
- `platform: linux/amd64` is specified in Compose; use this on an x86_64 Windows PC/WSL2 host.
- Rendering starts in ReDroid's `guest` (software-rendering) mode for a conservative WSL2 baseline. GPU acceleration is not configured by this starter.
- The ADB port is bound to `127.0.0.1` only. Do not expose ADB to a public or untrusted network.

If scrcpy is not on Windows `PATH`, set `SCRCPY_PATH` to the full Windows path, for example:

```dotenv
SCRCPY_PATH='C:\Tools\scrcpy\scrcpy.exe'
```

## 5. Start Android

From the project directory in WSL2:

```bash
./android-runner start
```

The command starts the container, connects the WSL-side ADB client, waits for Android boot completion, and prints Android's ABI list. Install the WSL command-line tools from section 2 before starting; starting the container does not install `adb` in WSL.

Useful commands:

```bash
./android-runner status
./android-runner logs -f
./android-runner connect
./android-runner stop
```

`stop` stops the container but preserves the named volume containing Android's `/data` partition. Use `reset-data` only when you intentionally want to erase installed apps and Android user data:

```bash
./android-runner reset-data
```

## 6. Install and launch an APK or XAPK

Install a standalone APK or a split APK package (`.xapk`) without launching it:

```bash
./android-runner install ./apks/example.apk
./android-runner install ./apks/example.xapk
```

For XAPK files, the runner installs all bundled APK splits together and copies bundled OBB expansion files into Android's app-specific OBB folder.

Launch an already-installed package:

```bash
./android-runner launch com.example.app
```

Run the complete workflow (start Android, inspect package metadata, install, launch, and open GUI):

```bash
./android-runner run ./apks/sahht-sl-1.5.0.apk
./android-runner run ./apks/example.xapk
```

The runner uses `aapt dump badging` to read the package name and `monkey` to invoke the app's launcher activity. XAPK files must contain at least one valid APK; all APKs in the archive are installed as a split set. APKs without a launcher activity may need a custom launch command.

For this sample APK, the package name is `vn.sahht.sl`. To launch it again later without reinstalling:

```bash
./android-runner launch vn.sahht.sl
```

After installation, open Android's app drawer (swipe up from the bottom of the screen) to browse installed apps. To verify third-party package names from WSL:

```bash
adb -s 127.0.0.1:5555 shell pm list packages -3
```

`WARNING: APK has no x86/x86_64 native library directory` is informational, not an installation failure. An APK with no `lib/<abi>/` entries may be architecture-independent; check that installation ends with `Success`. The runner launches the app before opening scrcpy, so a later scrcpy error does not by itself mean installation or launch failed.

### x86 ABI notes

The runner prints the Android ABI list from `ro.product.cpu.abilist` and inspects native library folders in the APK or XAPK:

```bash
adb -s 127.0.0.1:5555 shell getprop ro.product.cpu.abilist
unzip -Z1 ./apks/example.apk | grep '^lib/'
unzip -Z1 ./apks/example.xapk
```

Common native ABI folder names:

- `lib/x86/`: 32-bit x86
- `lib/x86_64/`: 64-bit x86
- `lib/arm64-v8a/` or `lib/armeabi-v7a/`: ARM native code

An APK without `lib/<abi>/` entries may be Java/Kotlin-only or use dynamically delivered native code and may not be architecture-specific. A universal APK can include more than one ABI. Actual compatibility is confirmed by successful installation and execution, not by the filename alone.

## 7. Transfer files between Android and the project

Files exported by an app to Android's Download folder can be copied into the project with ADB:

```bash
mkdir -p data
adb -s 127.0.0.1:5555 pull /sdcard/Download ./data/emulator-downloads
```

This copies the Download folder's contents to `data/emulator-downloads`. To check the filenames first:

```bash
adb -s 127.0.0.1:5555 shell ls -lah /sdcard/Download/
```

To copy a project file back into Android's Download folder:

```bash
adb -s 127.0.0.1:5555 push ./data/<filename> /sdcard/Download/
```

## 8. GUI and interaction

The `run` command starts the Windows scrcpy GUI after the app is launched. You can also open the screen separately:

```bash
./android-runner gui
```

Or manually from Windows PowerShell:

```powershell
adb.exe connect 127.0.0.1:5555
scrcpy.exe -s 127.0.0.1:5555 --no-audio
```

scrcpy supports mouse and keyboard interaction and mirrors the Android display in a Windows window. The Android GUI is not rendered by WSLg in this design; it is rendered by the Windows scrcpy client.

Use the scrcpy package built for the Windows host architecture. For an explicit executable path, run it from PowerShell with the device serial:

```powershell
& 'C:\Tools\scrcpy\scrcpy.exe' -s 127.0.0.1:5555 --no-audio
& 'C:\scrcpy\adb.exe' devices -l
& 'C:\scrcpy\adb.exe' connect 127.0.0.1:5555
& 'C:\scrcpy\adb.exe' devices -l
C:\scrcpy\scrcpy.exe -s 127.0.0.1:5555 --no-audio --force-adb-forward --verbosity=debug
C:\scrcpy\scrcpy.exe -s 127.0.0.1:5555 --no-audio --force-adb-forward --verbosity=debug
```

## 9. Troubleshooting

### Container exits immediately

Check:

```bash
./android-runner logs
 dmesg | tail -n 100
```

Most commonly, ReDroid cannot access required host kernel features. Verify BinderFS and DMA-BUF heap support and use the correct Docker daemon/kernel pairing.

### ADB stays offline or never connects

Check container logs and port binding:

```bash
docker compose ps
docker compose logs --tail=200 android
ss -lnt | grep 5555
adb connect 127.0.0.1:5555
```

Make sure no other emulator is already using host port 5555. Change `ADB_PORT` in `.env` if needed.

### scrcpy window does not open

- Confirm `scrcpy.exe` is on Windows `PATH`, or set `SCRCPY_PATH` in `.env`.
- Confirm the downloaded Windows build matches the Windows OS architecture. For example, an ARM64 `scrcpy.exe` cannot run on an x64 Windows installation.
- Confirm the Windows scrcpy release has access to `adb.exe` (normally included next to `scrcpy.exe`).
- Test manually from Windows PowerShell using the commands in section 8. Add `--verbosity=debug` to capture diagnostic output.
- Confirm the WSL2 localhost forwarding path can reach `127.0.0.1:<ADB_PORT>`.
- If scrcpy reports `Server connection failed` after detecting the Android device, test with `--no-video` to distinguish a video-stream issue. If it still fails, the problem is not specific to video encoding; inspect the debug output and Android logs:

  ```powershell
  & 'C:\Tools\scrcpy\scrcpy.exe' -s 127.0.0.1:5555 --no-audio --no-video --verbosity=debug
  & 'C:\Tools\scrcpy\adb.exe' -s 127.0.0.1:5555 logcat -d -t 300 |
    Select-String 'AndroidRuntime|scrcpy|MediaCodec|FATAL'
  ```

### APK install fails with ABI error

Check the Android ABI list and APK native library folders. A 32-bit x86 APK needs an Android image that exposes the `x86` ABI; do not switch to a `_64only` image if 32-bit native libraries are required. If the APK only contains ARM native libraries, the x86 Android environment may depend on native-bridge translation and is not guaranteed to work for every app.

### `mount -t binder` fails

The active WSL2 kernel may not have BinderFS built in. Review [docs/wsl2-kernel.md](docs/wsl2-kernel.md), confirm `.wslconfig` points to the intended kernel, then run `wsl --shutdown` from PowerShell and retry.

## 10. Project limitations

- This starter targets one Android container and one ADB port.
- It does not install Google Play Services / Play Store.
- Software rendering is selected initially; GPU acceleration is not configured.
- Root/privileged container mode is required by the upstream ReDroid deployment model. Run only trusted APKs and images.
- Some apps may depend on Google certification, Play Integrity, DRM, hardware codecs, sensors, telephony, camera, or other device features that this environment does not fully emulate.
- WSL2 + ReDroid is more involved than a normal Docker workload because it requires Android kernel interfaces.

## 11. Upstream documentation

- ReDroid project and image tags: https://github.com/remote-android/redroid-doc
- ReDroid WSL2 deployment: https://github.com/remote-android/redroid-doc/blob/master/deploy/wsl.md
- ReDroid deployment/kernel requirements: https://github.com/remote-android/redroid-doc/blob/master/deploy/README.md
- Microsoft WSL `.wslconfig`: https://learn.microsoft.com/en-us/windows/wsl/wsl-config
- scrcpy: https://github.com/Genymobile/scrcpy
- scrcpy TCP/IP connection docs: https://github.com/Genymobile/scrcpy/blob/master/doc/connection.md

## 12. Automation scripts

Reusable emulator automation scripts are stored in [automation_scripts/](automation_scripts/). See [automation_scripts/README.md](automation_scripts/README.md) for setup and run instructions for the daily reward date-cycle and bulk-buy scripts.

## 13. Debug-build API tracing

For source-side HTTP tracing in an app you control, see [docs/api-tracing.md](docs/api-tracing.md). The example requires an instrumented debug build; it does not inspect or modify an installed APK.
