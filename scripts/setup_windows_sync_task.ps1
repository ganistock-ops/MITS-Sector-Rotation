<#
.SYNOPSIS
    Registers the MITS 360° Sector Rotation Automatic Local Data Sync Task in Windows Task Scheduler.
.DESCRIPTION
    Runs scripts\sync_eod_data.py in the background using pythonw.exe (no popup windows).
    Triggers daily after market EOD runs (19:30, 21:30, 23:45 IST) and at logon/reconnect.
    Operates 100% autonomously without Antigravity, VS Code, or terminal open.
#>

$TaskName = "MITS_Sector_Rotation_AutoSync"
$WorkspaceDir = "C:\Users\ganis\Desktop\MITS-Sector Rotation"
$VbsPath = Join-Path $WorkspaceDir "scripts\run_sync.vbs"

Write-Host "Configuring Windows Scheduled Task: $TaskName"
Write-Host "  Script Launcher : $VbsPath"
Write-Host "  Working Dir     : $WorkspaceDir"
Write-Host "  Schedule        : Daily at 19:30, repeats every 2 hours for 6 hours"

$Tr = 'wscript.exe \"' + $VbsPath + '\"'

# Use native schtasks.exe to create user-level scheduled task (zero admin prompt required)
& schtasks.exe /create /tn $TaskName /tr $Tr /sc daily /st 19:30 /ri 120 /du 06:00 /f

if ($LASTEXITCODE -eq 0) {
    Write-Host "`nTask $TaskName successfully registered in Windows Task Scheduler!"
    Write-Host "Verification:"
    & schtasks.exe /query /tn $TaskName /fo list
} else {
    Write-Error "Failed to register scheduled task."
}
