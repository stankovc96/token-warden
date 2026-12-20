# Registers (or removes) the nightly Token Warden job in Windows Task Scheduler.
# It runs nightly.py, which runs the steps switched on in config.json: route learning (0 tokens), the model
# price check (one GET of Anthropic's public pricing page), reports, and the optional extras:
# daily at -Time, 10 minutes after each logon, and as soon as possible after a missed run.
#
#   powershell -ExecutionPolicy Bypass -File schedule_windows.ps1              # daily at 03:00
#   powershell -ExecutionPolicy Bypass -File schedule_windows.ps1 -Time 02:30
#   powershell -ExecutionPolicy Bypass -File schedule_windows.ps1 -Remove
param([string]$Time = "03:00", [switch]$Remove)

$name = "Token Warden nightly"
if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Output "Removed '$name'."
    return
}

$gov = Join-Path $env:USERPROFILE ".claude\governor"
if (-not (Test-Path (Join-Path $gov "nightly.py"))) { throw "Run install.py first: $gov\retro.py not found." }

$python = (Get-Command python -ErrorAction Stop).Source
$pythonw = Join-Path (Split-Path $python) "pythonw.exe"   # no console window at night
if (-not (Test-Path $pythonw)) { $pythonw = $python }

# nightly.py runs only the steps switched on in config.json (config.py)
$nightly = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$gov\nightly.py`"" -WorkingDirectory $gov
$daily = New-ScheduledTaskTrigger -Daily -At $Time
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$logon.Delay = "PT10M"   # also catch up 10 minutes after you log in (the learner is safe to run twice)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName $name -Description "Token Warden: learn model/effort routes from the local ledger and refresh report.html (no tokens used)" `
    -Action $nightly -Trigger $daily, $logon -Settings $settings -Force | Out-Null
Write-Output "Registered '$name': daily at $Time, and 10 minutes after you log in. A missed run starts as soon as the PC is on. Log: $gov\retro.log"
