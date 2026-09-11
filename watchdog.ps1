# Starts MQTT-Monitor.exe when "restart" is "on" in mqtt_monitor.json.
# Run once at logon by the scheduled task created by install-watchdog.ps1.
$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
$configFile = Join-Path $root "mqtt_monitor.json"
$exeFile = Join-Path $root "MQTT-Monitor.exe"

if (-not (Test-Path $configFile) -or -not (Test-Path $exeFile)) {
    exit 0
}

try {
    $config = Get-Content -Path $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
    exit 0
}

if ("$($config.restart)".Trim().ToLower() -ne "on") {
    exit 0
}

if (Get-Process -Name "MQTT-Monitor" -ErrorAction SilentlyContinue) {
    exit 0
}

Start-Process -FilePath $exeFile -WorkingDirectory $root
