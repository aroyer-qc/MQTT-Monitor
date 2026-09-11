# Creates (or removes with -Remove) the scheduled task that starts MQTT-Monitor.exe after a reboot.
# The task runs as the current user at logon only.
param(
    [switch]$Remove
)

$ErrorActionPreference = "Stop"

$taskName = "MQTT Monitor Watchdog"
$watchdogScript = Join-Path $PSScriptRoot "watchdog.ps1"

if ($Remove) {
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        Write-Host "Tache supprimee : $taskName" -ForegroundColor Green
    } else {
        Write-Host "Tache introuvable : $taskName" -ForegroundColor Yellow
    }
    return
}

if (-not (Test-Path $watchdogScript)) {
    Write-Error "Script introuvable : $watchdogScript"
}

$user = "$env:USERDOMAIN\$env:USERNAME"

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$watchdogScript`"" `
    -WorkingDirectory $PSScriptRoot

$logonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $user

# Interactive logon type is mandatory: a Tkinter window cannot be shown from session 0.
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
    -Hidden

if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
}

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $logonTrigger `
    -Principal $principal `
    -Settings $settings | Out-Null

Write-Host "Tache creee : $taskName" -ForegroundColor Green
Write-Host "Mettre `"restart`": `"on`" dans mqtt_monitor.json pour activer le redemarrage automatique." -ForegroundColor Cyan
