param(
    [Parameter(Mandatory = $true)]
    [string]$Device,
    [string]$ScrcpyPath = ""
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($ScrcpyPath)) {
    $scrcpyCommand = Get-Command "scrcpy.exe" -ErrorAction Stop
    $ScrcpyPath = $scrcpyCommand.Source
}

if (-not (Test-Path -LiteralPath $ScrcpyPath)) {
    throw "scrcpy.exe was not found at: $ScrcpyPath"
}

$scrcpyDirectory = Split-Path -Parent $ScrcpyPath
$adbPath = Join-Path $scrcpyDirectory "adb.exe"

if (-not (Test-Path -LiteralPath $adbPath)) {
    $adbCommand = Get-Command "adb.exe" -ErrorAction SilentlyContinue
    if ($null -eq $adbCommand) {
        throw "adb.exe was not found next to scrcpy.exe or on Windows PATH. Use the official Windows scrcpy package, which includes adb.exe."
    }
    $adbPath = $adbCommand.Source
}

Write-Host "Connecting Windows ADB to $Device ..."
& $adbPath connect $Device
if ($LASTEXITCODE -ne 0) {
    throw "Windows adb could not connect to $Device"
}

Write-Host "Starting scrcpy ..."
Start-Process -FilePath $ScrcpyPath -ArgumentList @("-s", $Device, "--no-audio")
