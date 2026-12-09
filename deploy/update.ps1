param([switch]$CheckOnly, [switch]$Force, [string]$TaskName = "DeadLeagueBot", [switch]$NoTask,
      [string]$Branch = "main", [switch]$StopOnly, [switch]$StartOnly)

# -StopOnly: run only the bot-stop step.  -StartOnly: run only the bot-start step.
# -Remove (in install-task.ps1) unregisters the task; this script never removes it.

$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
# Keep the repo clean for git checks: the logs folder is local-only (git exclude, no tracked files change).
if (Test-Path (Join-Path $root ".git")) {
    $gi = Join-Path $root ".git\info"
    if (-not (Test-Path $gi)) { New-Item -ItemType Directory -Path $gi | Out-Null }
    $excl = Join-Path $gi "exclude"
    if (-not (Test-Path $excl)) { New-Item -ItemType File -Path $excl | Out-Null }
    if (-not (Select-String -Path $excl -Pattern "^logs/" -Quiet)) { Add-Content -Path $excl -Value "logs/" }
}
function Log([string]$msg) {
    $ld = Join-Path $root "logs"; if (-not (Test-Path $ld)) { New-Item -ItemType Directory -Path $ld | Out-Null }
    Write-Output $msg
    Add-Content -Path (Join-Path $root "logs\update.log") -Value ((Get-Date -Format "yyyy-MM-dd HH:mm:ss") + " " + $msg)
}

function Stop-Bot {
    if (-not $NoTask) {
        $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($t) { Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue }
    }
    $rootPat = [regex]::Escape($root)
    $procs = @()
    for ($i = 0; $i -lt 30; $i++) {
        $procs = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and ($_.CommandLine -like "*deadleaguebot.py*") -and ($_.CommandLine -match $rootPat) })
        if ($procs.Count -eq 0) { break }
        Start-Sleep -Seconds 1
    }
    foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
}

function Start-Bot {
    if (-not $NoTask) {
        $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($t) { Start-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue }
    }
}

if ($StopOnly) {
    Stop-Bot
    Log "Bot stopped."
    exit 0
}
if ($StartOnly) {
    if ($NoTask) { Log "Bot started (no task)." }
    else {
        Start-Bot
        Log "Bot started."
    }
    exit 0
}

$fetchOut = & git fetch --quiet origin 2>&1
if ($LASTEXITCODE -ne 0) {
    Log "Could not reach GitHub. Nothing changed."
    exit 1
}

$oldOut = & git rev-parse HEAD 2>&1
if ($LASTEXITCODE -ne 0) { Log "Could not read local version."; exit 1 }
$old = "$oldOut".Trim()
$newOut = & git rev-parse "origin/$Branch" 2>&1
if ($LASTEXITCODE -ne 0) { Log "Could not read GitHub version."; exit 1 }
$new = "$newOut".Trim()
$old7 = $old.Substring(0, [Math]::Min(7, $old.Length))
$new7 = $new.Substring(0, [Math]::Min(7, $new.Length))

if ($old -eq $new) {
    if (-not $Force) {
        Log "Already up to date ($old7)."
        exit 0
    }
    Log "Force update requested."
}

if ($CheckOnly) {
    Log "Update available: $old7 -> $new7"
    $logLines = & git log --oneline "HEAD..origin/$Branch" 2>&1
    if ($LASTEXITCODE -eq 0) {
        foreach ($line in $logLines) {
            $line = "$line".Trim()
            if ($line) { Log $line }
        }
    }
    exit 0
}

$statusOut = & git status --porcelain --untracked-files=no 2>&1
if ($LASTEXITCODE -ne 0) { Log "Could not check local changes."; exit 1 }
$dirty = @($statusOut | Where-Object { "$_".Trim() -ne "" })
if ($dirty.Count -gt 0) {
    Log "Local code changes found; update stopped so nothing is lost."
    exit 1
}

Stop-Bot
Log "Bot stopped."

$pullOut = & git pull --ff-only origin $Branch 2>&1
if ($LASTEXITCODE -ne 0) {
    $firstLine = ""
    foreach ($l in $pullOut) { if ("$l".Trim() -ne "") { $firstLine = "$l".Trim(); break } }
    Log "Update failed: $firstLine. Restarting the old version."
    Start-Bot
    exit 1
}

$checkOut = & python -B -c "import deadleaguebot" 2>&1
if ($LASTEXITCODE -ne 0) {
    Log "New version does not start; going back to $old7."
    & git reset --hard $old | Out-Null
    if ($LASTEXITCODE -ne 0) { Log "Could not roll back." }
    Start-Bot
    exit 1
}

Start-Bot
Log "Updated $old7 -> $new7. Bot restarted."
exit 0
