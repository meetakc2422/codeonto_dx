<#
  Read-only health check for one collector server. It changes nothing and prints no passwords, tokens or cookie contents.
  Run it in PowerShell from the collector folder:
      powershell -ExecutionPolicy Bypass -File windows\status.ps1
  Then copy everything it prints.

  If a second copy of the collector lives on the same machine, check it too by naming its collector folder:
      powershell -ExecutionPolicy Bypass -File windows\status.ps1 -Root C:\Users\Administrator\Documents\codeonto-collector-live\collector
#>
param([string]$Root = "")
$ErrorActionPreference = "SilentlyContinue"
$root = if ($Root) { $Root } else { Split-Path -Parent $PSScriptRoot }   # the collector folder to report on
Set-Location $root
function Head($t) { Write-Host ""; Write-Host "=== $t ===" -ForegroundColor Cyan }

Head "MACHINE"
$os = Get-CimInstance Win32_OperatingSystem
"Host:        $env:COMPUTERNAME"
"IPv4:        " + ((Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.*' }).IPAddress -join ", ")
"Time now:    " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "  (" + (Get-TimeZone).Id + ")"
"Last boot:   " + $os.LastBootUpTime.ToString("yyyy-MM-dd HH:mm:ss") + "  (up " + [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1) + " h)"
"Windows:     " + $os.Caption + " " + $os.Version
$c = Get-PSDrive C
"Disk C:      " + [math]::Round($c.Free / 1GB, 1) + " GB free of " + [math]::Round(($c.Free + $c.Used) / 1GB, 1) + " GB"
"Memory free: " + [math]::Round($os.FreePhysicalMemory / 1MB, 1) + " GB of " + [math]::Round($os.TotalVisibleMemorySize / 1MB, 1) + " GB"
"Signed-in users (tasks need the session to stay signed in):"
query user 2>$null

Head "CODE"
"Folder:      $root"
$g = git -C $root log -1 --format="%h  %ad  %s" --date=format:"%Y-%m-%d %H:%M" 2>$null
"Commit:      $g"
"Uncommitted: " + ((git -C $root status --short 2>$null | Measure-Object).Count) + " changed file(s)"

Head ".ENV (only whether a key is set, never its value)"
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
  $lines = Get-Content $envFile
  foreach ($k in "CODEONTO_DATABASE_URL", "ALERT_OPS_EMAILS", "MENU_PROXY_SECRET", "GOOGLE_TOKEN_KEY", "WHATSAPP_TOKEN") {
    $hit = $lines | Where-Object { $_ -match "^\s*$k\s*=\s*\S" }
    "{0,-26} {1}" -f $k, $(if ($hit) { "set" } else { "MISSING or empty" })
  }
} else { ".env not found at $envFile" }

Head "SCHEDULED TASKS (every task on this machine that runs the collector, wherever it is registered)"
$all = Get-ScheduledTask | Where-Object { ($_.Actions.Execute + " " + $_.Actions.Arguments) -match 'run\.py|menu_proxy' }
if (-not $all) { "No collector tasks found" }
else {
  $all | ForEach-Object {
    $i = $_ | Get-ScheduledTaskInfo
    $code = $i.LastTaskResult
    # run.py's exit codes: 1 failed, 2 done but some outlets skipped on purpose (emailed), 3 rate limited (429) even after waiting (emailed)
    $note = switch ($code) { 0 { "ok" } 2 { "ok, outlets skipped" } 3 { "RATE LIMITED" } 267009 { "running now" } 267011 { "never run" } 267014 { "stopped by timeout/user" } default { "FAILED ($code)" } }
    $folder = if ($_.Actions.WorkingDirectory -match '\\([^\\]+)\\collector\\?$') { $Matches[1] } else { "?" }
    [pscustomobject]@{
      Task = ($_.TaskPath.Trim('\') + " \ " + $_.TaskName); State = $_.State; Folder = $folder
      LastRun = $(if ($i.LastRunTime -and $i.LastRunTime.Year -gt 2000) { $i.LastRunTime.ToString("MM-dd HH:mm") } else { "-" })
      Result = $note
      Next = $(if ($i.NextRunTime -and $i.NextRunTime.Year -gt 2000) { $i.NextRunTime.ToString("MM-dd HH:mm") } else { "-" })
    }
  } | Sort-Object Folder, Task | Format-Table -AutoSize | Out-String -Width 220
}

Head "RUNNING COLLECTOR PROCESSES"
$procs = Get-CimInstance Win32_Process | Where-Object { $_.Name -match "^python" -and $_.CommandLine -match "run\.py|menu_proxy|worker" }
if (-not $procs) { "No collector python process is running right now" }
else { $procs | ForEach-Object { $cl = $_.CommandLine -replace '\s+', ' '; $fo = if ($cl -match 'Documents\\([^\\]+)\\collector') { $Matches[1] } else { "?" }; $what = ($cl -replace '^.*?(run\.py|menu_proxy\.py)', '$1'); "{0,6}  {1}  {2,-24} {3}" -f $_.ProcessId, $_.CreationDate.ToString("MM-dd HH:mm"), $fo, $what.Substring(0, [math]::Min(90, $what.Length)) } }
"Menu proxy (port 5000): " + $(if (Get-NetTCPConnection -LocalPort 5000 -State Listen 2>$null) { "listening" } else { "NOT listening" })

Head "LOG (logs\collector.log)"
$log = Join-Path $root "logs\collector.log"
if (Test-Path $log) {
  $f = Get-Item $log
  "Last written: " + $f.LastWriteTime.ToString("yyyy-MM-dd HH:mm:ss") + "  (" + [math]::Round(((Get-Date) - $f.LastWriteTime).TotalMinutes) + " min ago), " + [math]::Round($f.Length / 1MB, 1) + " MB"
  $since = (Get-Date).AddHours(-24)
  $recent = Get-Content $log -Tail 20000 | Where-Object { $_ -match '^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)' -and ([datetime]$Matches[1]) -ge $since }
  $err = $recent | Where-Object { $_ -match '\[(ERROR|CRITICAL)\]' }
  $warn = $recent | Where-Object { $_ -match '\[WARNING\]' }
  $rate = $recent | Where-Object { $_ -match 'RATE LIMIT' }
  "Last 24 h: " + ($recent | Measure-Object).Count + " lines, " + ($err | Measure-Object).Count + " errors, " + ($warn | Measure-Object).Count + " warnings"
  "Rate limits (429), last 24 h: " + ($rate | Where-Object { $_ -match 'answered 429 \(too many requests\); waiting' } | Measure-Object).Count + " waited out, " + ($rate | Where-Object { $_ -match 'still answered 429' } | Measure-Object).Count + " still refused after waiting"
  "Most common errors (last 24 h):"
  $err | ForEach-Object { ($_ -replace '^\[[^\]]*\]\s*\[[^\]]*\]\s*', '') -replace '\d{4,}', '#' } | ForEach-Object { $_.Substring(0, [math]::Min(140, $_.Length)) } |
    Group-Object | Sort-Object Count -Descending | Select-Object -First 8 | ForEach-Object { "{0,5} x  {1}" -f $_.Count, $_.Name }
  "Last 6 lines:"
  Get-Content $log -Tail 6 | ForEach-Object { $_.Substring(0, [math]::Min(170, $_.Length)) }
} else { "No log file at $log" }

Head "SESSIONS (file names and age only)"
Get-ChildItem (Join-Path $root "sessions") -File 2>$null | Sort-Object LastWriteTime |
  ForEach-Object { "{0,-34} updated {1:yyyy-MM-dd HH:mm}  ({2} h ago)" -f $_.Name, $_.LastWriteTime, [math]::Round(((Get-Date) - $_.LastWriteTime).TotalHours) }

Write-Host ""
Write-Host "Done. Copy everything above and send it." -ForegroundColor Green
