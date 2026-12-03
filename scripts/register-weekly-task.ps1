# Registers (or replaces) the Windows scheduled task FaultLinesWeeklyReview: every Monday at 18:00 it
# runs scripts/weekly-reminder.ps1, which shows a notification only when the site-ready flag exists.
# Runs as the current user, only while logged in, no elevation. Remove with:
#   Unregister-ScheduledTask -TaskName FaultLinesWeeklyReview -Confirm:$false
$script = Join-Path $PSScriptRoot 'weekly-reminder.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 18:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName 'FaultLinesWeeklyReview' -Action $action -Trigger $trigger `
    -Settings $settings -Description 'Fault Lines: weekly 20-item label review (shows only when site_ready.flag exists)' `
    -Force | Out-Null
Get-ScheduledTask -TaskName 'FaultLinesWeeklyReview' | Select-Object TaskName, State
