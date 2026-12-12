param(
  [Parameter(Mandatory=$true)][string]$Event,
  [int]$Code = 0,
  [string]$StateFile = "logs\wrapper-state.json",
  [string]$EnvFile = ".env",
  [string]$OutFile = "",
  [double]$Now = 0
)

function Get-NowUnix {
  if ($Now -gt 0) { return [double]$Now }
  return [double]([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()) / 1000
}

function Save-State($started, [int]$fast, [bool]$alerted) {
  $p = [System.IO.Path]::GetFullPath($StateFile)
  $dir = Split-Path -Path $p -Parent
  if ($dir -and -not (Test-Path -LiteralPath $dir)) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
  }
  $obj = [ordered]@{ started = $started; fast_exits = [int]$fast; alerted = [bool]$alerted }
  $json = ConvertTo-Json -Compress $obj
  [System.IO.File]::WriteAllText($p, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function Send-Alert([string]$text) {
  if ($OutFile.Length -gt 0) {
    $body = ConvertTo-Json -Compress @{ content = $text }
    $p = [System.IO.Path]::GetFullPath($OutFile)
    $dir = Split-Path -Path $p -Parent
    if ($dir -and -not (Test-Path -LiteralPath $dir)) {
      New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    [System.IO.File]::WriteAllText($p, $body, (New-Object System.Text.UTF8Encoding($false)))
    return
  }
  if (-not (Test-Path -LiteralPath $EnvFile)) { return }
  $url = ""
  foreach ($line in @(Get-Content -LiteralPath $EnvFile -Encoding UTF8)) {
    $t = $line.Trim()
    if ($t.Length -eq 0) { continue }
    if ($t.StartsWith("#")) { continue }
    if ($t.StartsWith("DISCORD_WEBHOOK_URL=")) {
      $v = $t.Substring(20).Trim()
      if ($v.Length -ge 2) {
        $first = $v.Substring(0,1)
        $last = $v.Substring($v.Length - 1,1)
        if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) {
          $v = $v.Substring(1, $v.Length - 2).Trim()
        }
      }
      $url = $v
    }
  }
  if ($url.StartsWith("https://discord.com/api/webhooks/") -or $url.StartsWith("https://discordapp.com/api/webhooks/")) {
    try {
      $body = ConvertTo-Json -Compress @{ content = $text }
      Invoke-RestMethod -Uri $url -Method Post -ContentType "application/json" -Body $body -TimeoutSec 10 | Out-Null
    } catch { }
  }
}

try {
  $now = Get-NowUnix
  $started = 0.0
  $fast = 0
  $alerted = $false
  if (Test-Path -LiteralPath $StateFile) {
    try {
      $raw = Get-Content -Raw -Encoding UTF8 -LiteralPath $StateFile
      if ($raw -and $raw.Length -gt 0) {
        $j = ConvertFrom-Json $raw
        if ($null -ne $j.started) { $started = [double]$j.started }
        if ($null -ne $j.fast_exits) { $fast = [int]$j.fast_exits }
        if ($null -ne $j.alerted) { $alerted = [bool]$j.alerted }
      }
    } catch { }
  }
  if ($Event -eq "start") {
    Save-State $now $fast $alerted
    exit 0
  }
  if ($Event -eq "exit") {
    if ($Code -eq 3) { exit 0 }
    $run = $now - $started
    if ($run -lt 60) { $fast = $fast + 1 } else { $fast = 0 }
    if ($fast -ge 3 -and $alerted -eq $false) {
      $text = "DeadLeagueBot: the bot keeps stopping right after start (exit code $Code). Check the laptop."
      if ($Code -eq 9009) { $text = $text + " Python was not found for the task." }
      $alerted = $true
      Send-Alert $text
    }
    elseif ($run -ge 600 -and $alerted -eq $true) {
      $text = "DeadLeagueBot: the bot ran 10+ minutes again after crashing; it looks back up."
      $alerted = $false
      Send-Alert $text
    }
    Save-State $started $fast $alerted
  }
} catch { }
exit 0