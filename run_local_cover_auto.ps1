param(
    [string]$ScanDir = "referensi_cover",
    [int]$MaxItems = 1,
    [ValidateSet("koplo_jazz_gamelan", "koplo_modern", "acoustic_koplo", "dj_koplo_full_bass")]
    [string]$Style = "koplo_jazz_gamelan",
    [ValidateSet("original_clean", "instrumental")]
    [string]$VocalMode = "original_clean",
    [ValidateSet("unlisted", "private", "public")]
    [string]$Privacy = "unlisted",
    [switch]$Upload,
    [switch]$NotifyTelegram,
    [switch]$AudioOnly,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

$LogDir = Join-Path $RepoRoot "output_cover_studio\_logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$LogFile = Join-Path $LogDir "auto_cover_$Stamp.log"

$PyArgs = @(
    "auto_cover_pipeline.py",
    "--scan-dir", $ScanDir,
    "--max-items", "$MaxItems",
    "--style", $Style,
    "--vocal-mode", $VocalMode,
    "--privacy", $Privacy,
    "--fps", "24"
)
if ($Upload) { $PyArgs += "--upload" }
if ($NotifyTelegram) { $PyArgs += "--notify-telegram" }
if ($AudioOnly) { $PyArgs += "--audio-only" }
if ($Force) { $PyArgs += "--force" }

Write-Host "=== Studio Koplo Beats: Auto Cover Versi C Runner ===" -ForegroundColor Cyan
Write-Host "Folder : $ScanDir | Style: $Style | Mode: $VocalMode | Upload: $Upload ($Privacy)"
Write-Host "Log    : $LogFile"

& python @PyArgs 2>&1 | Tee-Object -FilePath $LogFile
exit $LASTEXITCODE
