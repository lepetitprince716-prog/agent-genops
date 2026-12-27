# What the work says while it goes on: lines for a terminal, one small file for the window.
$script:State = @{ step = ''; began = 0; share = 0; amount = ''; left = -1; note = ''; trouble = $null; done = $null }
$script:LastTold = [DateTime]::MinValue
$script:Lately = @()

function Write-State {
    if (-not $script:Report) { return }
    $text = $script:State | ConvertTo-Json -Depth 8 -Compress
    # The window may be reading at this moment.
    foreach ($try in 1..20) { try { [IO.File]::WriteAllText($script:Report, $text); return } catch { Start-Sleep -Milliseconds 50 } }
}

function Write-Log([string]$Line) {
    # On a full drive there is no room for it either.
    if ($script:Log) { try { [IO.File]::AppendAllText($script:Log, "$([DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss'))  $Line`r`n") } catch { } }
}

function Start-Step([string]$Name) {
    $script:State.step = $Name; $script:State.began = [DateTimeOffset]::Now.ToUnixTimeSeconds(); $script:State.share = 0; $script:State.amount = ''; $script:State.left = -1; $script:State.note = ''
    $script:Lately = @()
    Write-Log "step $Name"
    if (-not $script:Report) { Write-Host (Say "setup.step.$Name") }
    Write-State
}

# From the last half minute only: a connection starts slowly, and what lay here from an earlier time took no time now.
function Get-SecondsLeft([DateTime]$Now, [double]$Done, [double]$Total) {
    # Waiting for the first byte says nothing about the speed.
    if ($script:Lately.Count -and $script:Lately[0].done -eq $Done) { $script:Lately = @() }
    $script:Lately = @($script:Lately | Where-Object { ($Now - $_.at).TotalSeconds -le 30 -and $_.done -le $Done }) + @{ at = $Now; done = $Done }
    $first = $script:Lately[0]
    $seconds = ($Now - $first.at).TotalSeconds
    if ($seconds -lt 8 -or $Done -le $first.done) { return -1 }
    # A connection that just begins would promise days.
    $left = ($Total - $Done) * $seconds / ($Done - $first.done)
    if ($left -gt 4 * 3600 -and $seconds -lt 20) { -1 } else { [int][math]::Min($left, 1e9) }
}

function Format-Left([int]$Seconds) {
    if ($Seconds -ge 7200) { Say 'setup.hours' @{ n = [math]::Round($Seconds / 3600) } }
    elseif ($Seconds -ge 60) { Say 'setup.minutes' @{ n = [math]::Ceiling($Seconds / 60) } }
    elseif ($Seconds -ge 0) { Say 'setup.soon' }
}

function Set-Note([string]$Text) {
    $script:State.note = $Text
    if (-not $script:Report) { Write-Host $Text }
    Write-State
}

function Set-Share([double]$Done, [double]$Total) {
    $now = [DateTime]::Now
    if (($now - $script:LastTold).TotalMilliseconds -lt 300 -and $Done -lt $Total) { return }
    $script:LastTold = $now
    $script:State.share = [math]::Round([math]::Min($Done / $Total, 1), 4)
    if ($script:State.step -eq 'fetch') { $script:State.amount = Say 'setup.amount' @{ here = (Format-Size $Done); all = (Format-Size $Total) } }
    $script:State.left = Get-SecondsLeft $now $Done $Total
    Write-State
}

function Stop-With([string]$Code, [hashtable]$Facts = @{}, [string]$Link = '') {
    $script:State.trouble = @{ code = $Code; say = (Say "setup.trouble.$Code" $Facts); link = $Link; link_says = (Say "setup.trouble.$Code.link") }
    throw "trouble: $Code"
}
