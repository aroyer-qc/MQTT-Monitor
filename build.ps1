# Rebuilds dist\MQTT-Monitor.exe from MQTT-Monitor.spec
$ErrorActionPreference = "Stop"

Set-Location -Path $PSScriptRoot

$python = "python"
if (-not (Get-Command $python -ErrorAction SilentlyContinue)) {
    Write-Error "Python introuvable dans le PATH."
}

Write-Host "Compilation de MQTT-Monitor..." -ForegroundColor Cyan
& $python -m PyInstaller "MQTT-Monitor.spec" --noconfirm

if ($LASTEXITCODE -ne 0) {
    Write-Error "Echec de la compilation (code $LASTEXITCODE)."
}

$builtExe = Join-Path $PSScriptRoot "dist\MQTT-Monitor.exe"
if (-not (Test-Path $builtExe)) {
    Write-Error "Executable introuvable : $builtExe"
}

Copy-Item -Path $builtExe -Destination $PSScriptRoot -Force

Write-Host "OK : $PSScriptRoot\MQTT-Monitor.exe" -ForegroundColor Green
