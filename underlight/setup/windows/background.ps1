# AI programs end a call after a minute or two, and an installation takes longer. So it can go on by itself.

$Ending = 0

function Get-ProgressFile([string]$Root) { Join-Path $Root '_setup\progress.json' }

function Test-Running([string]$Root) {
    $lock = Join-Path $Root '_setup\lock'
    if (-not (Test-Path -LiteralPath $lock)) { return $false }
    try { [IO.File]::Open($lock, 'Open', 'Read', 'ReadWrite').Dispose(); $false } catch { $true }
}

function Start-Background([string]$Folder) {
    $root = Resolve-Folder $Folder
    if (Test-Running $root) { Write-Progress-Of $root 0; return }
    if (-not (Test-Ours $root) -and (Test-Unanswered)) { Write-Questions; return }
    [void](Assert-Computer $Engine $Smi)
    Assert-Folder $root $Engine
    $script:Log = Join-Path $root '_setup\install.log'
    Write-Log "goes on in the background. The person said: $PersonSaid"
    $file = Get-ProgressFile $root
    [IO.File]::WriteAllText($file, '{"step":""}')
    $words = "-NoProfile -ExecutionPolicy Bypass -File $(Get-Quoted (Join-Path $PSScriptRoot 'underlight.ps1')) -New $(Get-Quoted $root) $(if ($Start) { '-Start' }) $script:HandedOn -Language $script:Language -Report `"$file`""
    Start-Apart $words
    Write-Host "$(Say 'setup.begun') $(Say 'setup.time')`n`nTELL THE PERSON THIS NOW. This line shows how far it is:`n$(Get-Line "-Progress $(Get-Quoted $root)")"
}

# An AI does what the last answer tells it, and forgets what stood before. Without the person's words it hears the questions again.
function Test-Unanswered { -not $PersonSaid.Trim() -or $PersonSaid -match '[<>]' }

function Write-Questions {
    $script:Ending = 1
    Get-Found
    Write-Host "`nNot begun: -PersonSaid has to hold what the person answered."
    Write-Found $script:State.done
}

# Through the shell of Windows: only so it inherits nothing. A caller that reads our output waits until everybody has closed it.
function Start-Apart([string]$Words) {
    $begin = New-Object Diagnostics.ProcessStartInfo 'powershell.exe', $Words
    $begin.UseShellExecute = $true; $begin.WindowStyle = 'Hidden'; $begin.WorkingDirectory = (Get-Location).ProviderPath
    [void][Diagnostics.Process]::Start($begin)
}

function Read-Progress([string]$Root) { try { Read-Json (Get-ProgressFile $Root) } catch { } }

# What is still to come after a step, in seconds.
$Later = @{ fetch = 240; check = 240; unpack = 120 }

function Format-Progress($Now) {
    $step = "$($Now.step)"; if (-not $step) { $step = 'look' }
    $said = @("$(Say "setup.step.$step"):")
    if ($Later[$step]) {
        if ($Now.share) { $said += "$([math]::Floor(100 * $Now.share))%." }
        if ($Now.amount) { $said += $Now.amount }
        if ($step -ne 'fetch' -or $Now.left -ge 0) { $said += Format-Left ($Later[$step] + [math]::Max(0, $Now.left)) }
    } elseif ($step -ne 'look') { $said += Say 'setup.start.first' }
    $said -join ' '
}

# Ends with 1 when somebody has to do something.
function Write-Progress-Of([string]$Folder, [int]$Seconds) {
    $root = Resolve-Folder $Folder
    $file = Get-ProgressFile $root
    if (-not (Test-Path -LiteralPath $file)) { $script:Ending = 1; Write-Host "Nothing was begun with -Background in $root"; return }
    $until = [DateTime]::Now.AddSeconds($Seconds); $silent = 0
    while ($true) {
        $now = Read-Progress $root
        if ($now.step -eq 'end') { break }
        # The first seconds pass before it holds its lock, and the last word comes just after it.
        $young = ([DateTime]::Now - (Get-Item -LiteralPath $file).LastWriteTime).TotalSeconds -lt 20
        if ($young -or (Test-Running $root)) { $silent = 0 } else { $silent++ }
        if ($silent -ge 3) { break }
        if (-not $silent -and [DateTime]::Now -ge $until) { break }
        Start-Sleep 1
    }
    if ($now.step -ne 'end' -and -not $silent) { Write-Host "$(Format-Progress $now)`n`nTell the person. Then run the same line again." }
    elseif ($now.step -ne 'end') { Write-Host "It ended in the middle. This goes on where it stopped:`n$(Get-NewLine $root)`nIf it ends again, leave out -Background and give the call an hour."; $script:Ending = 1 }
    elseif ($now.trouble) { Write-Trouble $now.trouble; Write-Host "`nTell the person. When that is done, this goes on where it stopped:`n$(Get-NewLine $root)"; $script:Ending = 1 }
    else { Write-Done $now.done }
}
