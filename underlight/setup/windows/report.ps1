# What the work says while it goes on: lines for a terminal, one small file for the window.
$script:State = @{ step = ''; share = 0; left = -1; trouble = $null; done = $null }
$script:LastTold = [DateTime]::MinValue

function Write-State {
    if (-not $script:Report) { return }
    $text = $script:State | ConvertTo-Json -Depth 8 -Compress
    # The window may be reading at this moment.
    foreach ($try in 1..20) { try { [IO.File]::WriteAllText($script:Report, $text); return } catch { Start-Sleep -Milliseconds 50 } }
}

function Write-Log([string]$Line) {
    if ($script:Log) { [IO.File]::AppendAllText($script:Log, "$([DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss'))  $Line`r`n") }
}

function Start-Step([string]$Name) {
    $script:State.step = $Name; $script:State.share = 0; $script:State.left = -1
    $script:StepBegan = [Diagnostics.Stopwatch]::StartNew(); $script:StepFrom = 0
    Write-Log "step $Name"
    if (-not $script:Report) { Write-Host (Say "setup.step.$Name") }
    Write-State
}

function Set-Share([double]$Done, [double]$Total) {
    $now = [DateTime]::Now
    if (($now - $script:LastTold).TotalMilliseconds -lt 300 -and $Done -lt $Total) { return }
    $script:LastTold = $now
    $script:State.share = [math]::Round([math]::Min($Done / $Total, 1), 4)
    $seconds = $script:StepBegan.Elapsed.TotalSeconds
    if ($seconds -gt 4 -and $Done -gt $script:StepFrom) { $script:State.left = [int](($Total - $Done) * $seconds / ($Done - $script:StepFrom)) }
    Write-State
}

function Stop-With([string]$Code, [hashtable]$Facts = @{}, [string]$Link = '') {
    $script:State.trouble = @{ code = $Code; say = (Say "setup.trouble.$Code" $Facts); link = $Link; link_says = (Say "setup.trouble.$Code.link") }
    throw "trouble: $Code"
}
