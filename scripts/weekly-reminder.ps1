# Shown by the FaultLinesWeeklyReview task every Monday 18:00. Silent unless data/state/site_ready.flag
# exists (written by `python -m analysis.learning ready` only when the site, the collector and the
# 4.6 checks all pass). Names the newest weekly queue so the user knows what to label.
$root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path (Join-Path $root 'data\state\site_ready.flag'))) { exit 0 }
$queue = Get-ChildItem (Join-Path $root 'data\labelling') -Filter 'weekly-*.json' -ErrorAction SilentlyContinue |
    Sort-Object { [int]($_.BaseName -replace '\D', '') } | Select-Object -Last 1
$name = if ($queue) { $queue.BaseName } else { 'weekly-N (run: make loop-sample)' }
Add-Type -AssemblyName System.Windows.Forms
$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = [System.Drawing.SystemIcons]::Information
$icon.Visible = $true
$icon.ShowBalloonTip(15000, 'Fault Lines weekly review', "Label 20 items blind: make label QUEUE=$name", 'Info')
Start-Sleep -Seconds 16
$icon.Dispose()
