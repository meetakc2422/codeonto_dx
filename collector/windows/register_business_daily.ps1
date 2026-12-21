# Registers the two business-report jobs (Zomato and Swiggy sales, orders, prep time, ads and so on) to run once a day, so the
# dashboard numbers stay current without anyone running anything. Run from the collector folder, as the Windows user that stays
# logged in on the server:
#     powershell -ExecutionPolicy Bypass -File windows\register_business_daily.ps1               # daily at 07:30 and 07:35
#     powershell -ExecutionPolicy Bypass -File windows\register_business_daily.ps1 -At "06:45"   # another time
#     powershell -ExecutionPolicy Bypass -File windows\register_business_daily.ps1 -Remove       # take them off the schedule
#
# Each run re-reads a recent window and updates what is stored, so a late correction by Zomato or Swiggy is picked up the next
# day: Zomato's last 10 days (ending yesterday) and Swiggy's last 7 days (ending two days ago, when Swiggy's report is ready).
# The tasks use the same names as register_tasks.ps1, so running either script updates them in place and never doubles them up.
param([string]$At = "07:30", [switch]$Remove)
$ErrorActionPreference = "Stop"

$Collector = Split-Path $PSScriptRoot -Parent
$Python = Join-Path $Collector ".venv\Scripts\python.exe"
$Folder = "\SocialSpork collector\"
$First = [datetime]::ParseExact($At, "HH:mm", $null)
$Jobs = @(
    @{ Name = "Zomato business"; Args = "run.py zomato business --headless"; At = $First.ToString("HH:mm") },
    @{ Name = "Swiggy business"; Args = "run.py swiggy business --headless"; At = $First.AddMinutes(5).ToString("HH:mm") }
)

if ($Remove) {
    foreach ($job in $Jobs) { Unregister-ScheduledTask -TaskPath $Folder -TaskName $job.Name -Confirm:$false -ErrorAction SilentlyContinue }
    Write-Host "Removed the business tasks."
    return
}
if (-not (Test-Path $Python)) { throw "No .venv yet: run windows\setup.ps1 first." }

$User = "$env:USERDOMAIN\$env:USERNAME"
foreach ($job in $Jobs) {
    $action = New-ScheduledTaskAction -Execute $Python -Argument $job.Args -WorkingDirectory $Collector
    $trigger = New-ScheduledTaskTrigger -Daily -At $job.At
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 10) -ExecutionTimeLimit (New-TimeSpan -Hours 3) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Highest
    Register-ScheduledTask -TaskPath $Folder -TaskName $job.Name -Action $action -Trigger $trigger `
        -Settings $settings -Principal $principal -Force | Out-Null
    Write-Host ("{0,-18} daily at {1}   python {2}" -f $job.Name, $job.At, $job.Args)
}
Write-Host ""
Write-Host "Done. To test one now without waiting:"
Write-Host "    Start-ScheduledTask -TaskPath '$Folder' -TaskName 'Zomato business'"
