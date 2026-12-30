# Registers every collector service and job in Task Scheduler, under the folder \Codeonto collector\.
# Run from the collector folder, as the Windows user that is logged in on the server (logins open a browser):
#     powershell -ExecutionPolicy Bypass -File windows\register_tasks.ps1            # create / update all
#     powershell -ExecutionPolicy Bypass -File windows\register_tasks.ps1 -Remove    # remove all
#     ... register_tasks.ps1 -Skip "Zomato uptime","Zomato stock-outs"                # all but these (they run elsewhere)
#     ... register_tasks.ps1 -Only "All reviews","All complaints"                      # just these
# Edit $Jobs below to change what runs and when; running the script again updates the tasks in place.
param([switch]$Remove, [string[]]$Only = @(), [string[]]$Skip = @())
$ErrorActionPreference = "Stop"
# `powershell -File ... -Only "a","b"` arrives as the one text "a,b": split it so several names work however the script is started
$Only = @($Only | ForEach-Object { $_ -split "," } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$Skip = @($Skip | ForEach-Object { $_ -split "," } | ForEach-Object { $_.Trim() } | Where-Object { $_ })

$Collector = Split-Path $PSScriptRoot -Parent
$Python = Join-Path $Collector ".venv\Scripts\python.exe"
$Folder = "\Codeonto collector\"

# Name, arguments to run.py (or "menu_proxy.py"), and when:
#   "logon"  starts when this user logs on and keeps running (the job repeats itself, e.g. --every 15)
#   "HH:MM"  once a day at that time; "HH:MM,HH:MM" several times a day
# Zomato jobs split over two servers by login: run these on both, each with its own logins in ACCOUNTS (see core/logins.py): uptime, stock-outs,
# rejected orders, reviews, review replies, business, item sales, orders, timings, payouts, menu score, offline hours, today sales, complaints.
# Everything else (logins, outlets, alerts, checks, ratings, offers, menu checks, dining, Google) runs on ONE server only.
$Jobs = @(
    @{ Name = "Login refresh worker";   Args = "run.py worker";                    When = "logon" },
    @{ Name = "Zomato menu proxy";      Args = "menu_proxy.py";                    When = "logon" },
    @{ Name = "Zomato uptime";          Args = "run.py zomato uptime --headless";  When = "logon" },
    # Zomato's own menu score for every mapped outlet (with what top restaurants nearby score and what it suggests), each morning, about 3 s per outlet
    @{ Name = "Zomato menu score";      Args = "run.py zomato menu_score";        When = "07:30" },
    @{ Name = "Zomato offline hours";   Args = "run.py zomato offline_hours --headless"; When = "07:00" },
    @{ Name = "Zomato stock-outs";      Args = "run.py zomato stockouts --headless"; When = "logon" },
    @{ Name = "Alerts";                 Args = "run.py alerts send --every 15";    When = "logon" },
    @{ Name = "Zomato rejected orders"; Args = "run.py zomato rejected_orders --every 3"; When = "logon" },
    @{ Name = "Data health check";      Args = "run.py alerts health";            When = "12:30" },
    # numbers that look wrong (payouts that don't add up, sales far off normal, identical outlets), after each wave of data; each finding is emailed once
    @{ Name = "Odd data check";         Args = "run.py alerts odd";               When = "10:20,12:45,19:15" },
    # each app has its own task, so the two can run on different servers (Swiggy blocks some servers' addresses, and a server's database access can drop)
    @{ Name = "Zomato live offers";     Args = "run.py zomato offers --every 120"; When = "logon" },
    @{ Name = "Swiggy live offers";     Args = "run.py swiggy offers --every 120"; When = "logon" },
    # photos, descriptions, add-ons and dishes lost on the restaurants picked on the site's Menu & Discounts page
    @{ Name = "Zomato menu check";      Args = "run.py zomato menus";             When = "08:00,20:00" },
    @{ Name = "Swiggy menu check";      Args = "run.py swiggy menus";             When = "08:00,20:00" },
    @{ Name = "Swiggy partner offers";  Args = "run.py swiggy partner_offers";    When = "06:40" },  # does work only on the 1st, 11th and 21st
    @{ Name = "Zomato partner offers";  Args = "run.py zomato partner_offers";    When = "06:50" },  # same: reads everything on the 1st, 11th and 21st
    @{ Name = "Zomato reviews";         Args = "run.py zomato reviews --headless --every 120"; When = "logon" },
    @{ Name = "Zomato review replies";  Args = "run.py zomato replies --every 15"; When = "logon" },
    @{ Name = "Swiggy reviews";         Args = "run.py swiggy reviews --headless --every 120"; When = "logon" },
    @{ Name = "Swiggy review replies";  Args = "run.py swiggy replies --every 15"; When = "logon" },
    @{ Name = "Google reviews";         Args = "run.py google reviews --headless --every 120"; When = "logon" },
    @{ Name = "Google review replies";  Args = "run.py google replies --every 10"; When = "logon" },
    @{ Name = "All complaints";         Args = "run.py all complaints --headless --every 120"; When = "logon" },
    @{ Name = "All logins (daily)";     Args = "run.py all session";               When = "05:30" },
    @{ Name = "All outlets";            Args = "run.py all outlets --headless";    When = "06:00" },
    @{ Name = "Zomato business";        Args = "run.py zomato business --headless"; When = "12:00,14:00,19:00" },
    @{ Name = "Swiggy business";        Args = "run.py swiggy business --headless"; When = "12:05,14:05,19:05" },
    # "today so far" figures for the internal 8 pm sales WhatsApp (Reports control page); the site sends it at the time set there
    # 19:58 and 20:15 read again in case a login failed: the report holds a total back until every outlet is in, up to 20:30
    @{ Name = "Zomato today sales";     Args = "run.py zomato today_sales --headless"; When = "19:50,19:58,20:15" },
    @{ Name = "Swiggy today sales";     Args = "run.py swiggy today_sales --headless"; When = "19:50,19:58,20:15" },
    @{ Name = "Swiggy business yesterday"; Args = "run.py swiggy business_yesterday --headless"; When = "07:30,11:10" },
    @{ Name = "Zomato item sales";      Args = "run.py zomato item_sales --headless"; When = "12:15,14:15,19:15" },
    @{ Name = "Zomato orders";          Args = "run.py zomato orders --headless";  When = "10:00" },
    @{ Name = "Swiggy orders";          Args = "run.py swiggy orders --headless";  When = "10:05" },
    @{ Name = "Zomato timings";         Args = "run.py zomato timings --headless"; When = "07:00" },
    @{ Name = "Zomato payouts";         Args = "run.py zomato payouts --headless"; When = "11:00,19:00" },
    @{ Name = "Swiggy payouts";         Args = "run.py swiggy payouts --headless"; When = "11:05,19:05" },
    # 00:05: District gives ages, not dates, and just after midnight all of yesterday still reads "N hours ago" (for the 8:00 report)
    @{ Name = "Zomato dining reviews";  Args = "run.py zomato dining_reviews";     When = "00:05,09:15,18:15" },
    # every dining bill up to yesterday, from the report Zomato emails to the login's own mailbox: the daily dining sales
    @{ Name = "Zomato dining sales";    Args = "run.py zomato dining_payouts --account codeonto"; When = "08:20,11:20" },
    @{ Name = "Zomato dining payouts";  Args = "run.py zomato dining_cycles";  When = "10:30" },
    @{ Name = "All ratings";            Args = "run.py all ratings --headless";    When = "06:00" },
    @{ Name = "Google performance";     Args = "run.py google performance --headless"; When = "08:00" },
    @{ Name = "Google profile";         Args = "run.py google profile --headless"; When = "08:15" }
)

if ($Remove) {
    Get-ScheduledTask -TaskPath $Folder -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false
    Write-Host "Removed every task in $Folder"
    return
}
if (-not (Test-Path $Python)) { throw "No .venv yet: run windows\setup.ps1 first." }

$known = $Jobs | ForEach-Object { $_.Name }
foreach ($n in $Only + $Skip) { if ($known -notcontains $n) { throw "No job named '$n'. Names: $($known -join ', ')" } }
if ($Only.Count) { $Jobs = $Jobs | Where-Object { $Only -contains $_.Name } }
if ($Skip.Count) { $Jobs = $Jobs | Where-Object { $Skip -notcontains $_.Name } }

$User = "$env:USERDOMAIN\$env:USERNAME"
foreach ($job in $Jobs) {
    $action = New-ScheduledTaskAction -Execute $Python -Argument $job.Args -WorkingDirectory $Collector
    if ($job.When -eq "logon") {
        $trigger = @(New-ScheduledTaskTrigger -AtLogOn -User $User)
        $limit = [TimeSpan]::Zero                      # services: no time limit
    } else {
        $trigger = @($job.When -split "," | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_.Trim() })
        $limit = New-TimeSpan -Hours 3                 # daily jobs: stop one that hangs
    }
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit $limit `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Highest
    Register-ScheduledTask -TaskPath $Folder -TaskName $job.Name -Action $action -Trigger $trigger `
        -Settings $settings -Principal $principal -Force | Out-Null
    Write-Host ("{0,-24} {1,-18} python {2}" -f $job.Name, $job.When, $job.Args)
}
Write-Host ""
Write-Host "Registered in Task Scheduler under $Folder. Start the logon services now without logging off:"
Write-Host "    Get-ScheduledTask -TaskPath '$Folder' | Where-Object { `$_.Triggers[0].CimClass.CimClassName -like '*Logon*' } | Start-ScheduledTask"
