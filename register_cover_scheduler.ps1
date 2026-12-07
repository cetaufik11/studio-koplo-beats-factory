param(
    [ValidateSet("register", "unregister", "status")]
    [string]$Action = "status",
    [string]$TaskName = "StudioKoploBeats_AutoCover",
    [string]$Time = "18:00",
    [switch]$UploadUnlisted,
    [switch]$NotifyTelegram
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Runner = Join-Path $RepoRoot "run_local_cover_auto.ps1"

if ($Action -eq "status") {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $t) {
        Write-Host "Task '$TaskName' belum terdaftar."
    } else {
        $t | Format-List TaskName, State, Description
    }
    exit 0
}

if ($Action -eq "unregister") {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Task '$TaskName' dihapus."
    exit 0
}

$Extra = ""
if ($UploadUnlisted) { $Extra += " -Upload -Privacy unlisted" }
if ($NotifyTelegram) { $Extra += " -NotifyTelegram" }

$ActionObj = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Runner`" -MaxItems 1$Extra" `
    -WorkingDirectory $RepoRoot

$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Tuesday,Saturday -At $Time
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $ActionObj `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Studio Koplo Beats — Auto Cover Koplo Versi C (Selasa & Sabtu $Time WIB)" `
    -Force | Out-Null

Write-Host "Task '$TaskName' terdaftar aktif untuk setiap Selasa & Sabtu jam $Time WIB."
