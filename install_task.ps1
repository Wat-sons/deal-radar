# Register / remove a Windows scheduled task that runs one scan.
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\install_task.ps1
#   powershell -ExecutionPolicy Bypass -File .\install_task.ps1 -Interval 30
#   powershell -ExecutionPolicy Bypass -File .\install_task.ps1 -Remove
param(
    [int]$Interval = 60,
    [switch]$Remove,
    [string]$Python = "D:\Miniconda\pythonw.exe",
    [string]$TaskName = "DealRadar"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $root "radar.py"

if ($Remove) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Scheduled task '$TaskName' removed."
    exit 0
}

if (-not (Test-Path $Python)) {
    Write-Host "pythonw not found: $Python (use -Python <path>)" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $script)) {
    Write-Host "radar.py not found: $script" -ForegroundColor Red
    exit 1
}

$action = New-ScheduledTaskAction -Execute $Python -Argument ('"{0}" scan' -f $script) -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes $Interval) `
    -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "Deal radar: scan Meituan / Douyin group-buy deals and notify on cheap prices." `
    -Force | Out-Null

Write-Host "Scheduled task '$TaskName' created: every $Interval minute(s)."
Write-Host "  query  : Get-ScheduledTask -TaskName $TaskName"
Write-Host "  run    : Start-ScheduledTask -TaskName $TaskName"
Write-Host "  remove : powershell -ExecutionPolicy Bypass -File .\install_task.ps1 -Remove"
