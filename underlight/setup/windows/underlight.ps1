<#
Puts Underlight on this computer.

  underlight.ps1                    opens the window, which hands on -From, -Smi, -ShortcutIn, -NoShortcut and -KeepDownload
  underlight.ps1 -Check             says what is here and what to ask the person, and changes nothing
  underlight.ps1 -New <folder>      a ComfyUI of its own in a new folder
  underlight.ps1 -Progress <folder> how far the one with -Background is
  underlight.ps1 -Into <folder>     one folder in a ComfyUI that is here already
  underlight.ps1 -Remove <folder>   takes that one folder out again
  underlight.ps1 -RemoveAll <folder> asks the person in a small window, then puts all that -New made into the recycle bin

  -Start          open the desk when it is done
  -Background     with -New: comes back at once, and the work goes on by itself
  -Language       en, zh-Hans, zh-Hant, ja, ko: what the person speaks. The desk speaks it too
  -From           another address of the ComfyUI archive, or the file itself; it still has to be the right one
  -NoShortcut     no shortcut on the desktop
  -KeepDownload   keep the archive
#>
param(
    [string]$New, [string]$Into, [string]$Remove, [string]$RemoveAll, [string]$Progress, [switch]$Check, [switch]$Start, [switch]$Background, [string]$Language, [string]$From,
    [switch]$NoShortcut, [switch]$KeepDownload, [string]$ShortcutIn, [string]$Smi, [string]$Report
)
$ErrorActionPreference = 'Stop'
foreach ($part in 'words', 'report', 'computer', 'fetch', 'unpack', 'told', 'background', 'away') { . (Join-Path $PSScriptRoot "$part.ps1") }
if (-not $Language) { $Language = Get-PersonsLanguage }
Set-Language (Get-NearestLanguage $Language)
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$Engine = Read-Json (Join-Path $PSScriptRoot '..\engine.json')
$Pack = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$Beside = Get-InstallFolder $PSScriptRoot $Pack
$Nearby = @(Get-Nearby $PSScriptRoot $Pack)
$Log = ''
$HandedOn = @(foreach ($name in 'From', 'Smi', 'ShortcutIn') { if ($PSBoundParameters[$name]) { "-$name `"$($PSBoundParameters[$name])`"" } }) + @(foreach ($name in 'NoShortcut', 'KeepDownload') { if ($PSBoundParameters[$name]) { "-$name" } }) -join ' '

function Invoke-Pack([string]$Python, [string]$From, [string]$Operation, [hashtable]$Given = @{}) {
    $file = [IO.Path]::GetTempFileName()
    # What Python writes to its error stream is a remark here, not the end.
    $ErrorActionPreference = 'Continue'
    try {
        [IO.File]::WriteAllText($file, ($Given | ConvertTo-Json -Compress))
        $said = & $Python -s -B (Join-Path $From 'setup\window_door.py') $script:Language $Operation $file 2>&1
        $line = "$($said | Where-Object { "$_".StartsWith('{') } | Select-Object -Last 1)"
        if (-not $line) { Write-Log "$said"; Stop-With 'python_failed' @{ detail = "$($said | Select-Object -Last 1)" } }
        $answer = $line | ConvertFrom-Json
        if (-not $answer.ok) {
            Write-Log "$Operation : $($answer.trouble.code)"
            $script:State.trouble = @{ code = $answer.trouble.code; say = $answer.trouble.say; link = ''; link_says = '' }
            throw "trouble: $($answer.trouble.code)"
        }
        $answer
    } finally { [IO.File]::Delete($file) }
}

function Open-Desk([string]$Python, [string]$Installed) {
    Start-Step 'start'
    foreach ($try in 1..15) {
        $answer = Invoke-Pack $Python $Installed 'open_desk'
        if ($answer.result.address) { $script:State.done.address = $answer.result.address; $script:State.done.opened = $answer.result.page; return }
        Set-Share $try 15
    }
    Stop-With 'slow_start'
}

function Install-New([string]$Folder) {
    $root = Resolve-Folder $Folder
    $card = Assert-Computer $Engine $Smi
    Assert-Folder $root $Engine
    $script:Log = Join-Path $root '_setup\install.log'
    # Whoever asks how far it is holds the lock for an instant.
    foreach ($pause in 200, 200, 0) { try { $lock = [IO.File]::Open((Join-Path $root '_setup\lock'), 'OpenOrCreate', 'Write', 'None'); break } catch { Start-Sleep -Milliseconds $pause } }
    if (-not $lock) { Stop-With 'already_installing' }
    try {
        if ($Background) { Confirm-Person $root 'setup.ask' "$(Say 'setup.new.size' @{ fetch = (Format-Size $Engine.archive.bytes); disk = (Format-Size $Engine.unpacked_bytes); free = (Format-Size (Get-FreeBytes $root)) })`n$(Say 'setup.time')" }
        Set-Begun $root
        Write-Log "ComfyUI $($Engine.version) into $root, $($card.name) $($card.memory_gb) GB, driver $($card.driver), Windows $([Environment]::OSVersion.Version)"
        $comfy = Join-Path $root $Engine.folder
        if (-not (Test-Unpacked $root $Engine)) {
            Start-Step 'check'
            $archive = Find-Loaded $Engine.archive $From
            $fetched = -not $archive
            if ($fetched) {
                $first = ''; if ($From -match '^https?:') { $first = $From }
                $archive = Get-Wanted $Engine.archive (Get-Places $Engine.archive $first) (Join-Path $root '_setup')
            }
            Start-Step 'unpack'
            Expand-Engine $archive $root $Engine
            if ($fetched -and -not $KeepDownload) { [IO.File]::Delete($archive) }
        }
        Start-Step 'settle'
        $python = Join-Path $comfy 'python_embeded\python.exe'
        $links = ''
        if (-not $NoShortcut) { $links = $ShortcutIn; if (-not $links) { $links = [Environment]::GetFolderPath('Desktop') } }
        $added = Invoke-Pack $python $Pack 'add_to_comfyui' @{ folder = $comfy; start_file_too = $true; shortcut_in = $links; speaks = $Language }
        $script:State.done = @{ python = $python; pack = $added.result.folder; then = $added.result.then; address = ''; opened = ''; can_start = $true }
        if ($Start) { Open-Desk $python $added.result.folder }
        Clear-Begun
        Write-Log 'done'
    } finally { $lock.Dispose() }
}

function Install-Into([string]$Folder) {
    Start-Step 'look'
    $python = Find-Python $Folder
    if (-not $python) { Stop-With 'no_python' @{ folder = $Folder } }
    # The window has asked already.
    if (-not $Report) { Confirm-Person $Folder 'setup.ask.into' "$(Say 'setup.into.what')`n$(Say 'setup.whose')" }
    Start-Step 'settle'
    $added = Invoke-Pack $python $Pack 'add_to_comfyui' @{ folder = $Folder; speaks = $Language }
    $script:State.done = @{ python = $python; pack = $added.result.folder; then = $added.result.then; address = ''; opened = ''; can_start = $false }
    if ($Start) {
        if ($added.result.close_first) { Stop-With 'close_first' }
        Open-Desk $python $added.result.folder
    }
}

function Remove-From([string]$Folder) {
    Start-Step 'remove'
    $python = Find-Python $Folder
    if (-not $python) { Stop-With 'no_python' @{ folder = $Folder } }
    $installed = (Invoke-Pack $python $Pack 'list_comfyui' @{ folder = $Folder }).result.comfyui[0].pack
    $gone = Invoke-Pack $python $installed 'remove_underlight'
    $script:State.done = @{ python = $python; pack = ''; then = $gone.result.then; address = ''; opened = ''; can_start = $false }
}

function Get-Found {
    Start-Step 'look'
    $found = @{ folder = (Get-SuggestedFolder); fetch = (Format-Size $Engine.archive.bytes); disk = (Format-Size $Engine.unpacked_bytes); trouble = $null; card = $null; comfyui = @(); old = @() }
    $found.free = Format-Size (Get-FreeBytes $found.folder)
    $here = Get-Here $found.folder $Engine
    if ($here) { $found.here = Format-Size $here }
    $found.begun = Test-Unfinished $found.folder $Engine
    try { $found.card = Assert-Computer $Engine $Smi } catch { if (-not $script:State.trouble) { throw }; $found.trouble = $script:State.trouble; $script:State.trouble = $null }
    $python = Find-Python ''
    if ($python) { try { $all = @((Invoke-Pack $python $Pack 'list_comfyui').result.comfyui); $found.comfyui = @($all | Where-Object { -not $_.too_old }); $found.old = @($all | Where-Object { $_.too_old } | ForEach-Object { $_.folder }) } catch { Write-Log "$_"; $script:State.trouble = $null } }
    $script:State.done = $found
}

try {
    $begun = ''; if ($Check -and -not $Report) { $begun = Get-Begun }
    if ($Progress) { Write-Progress-Of $Progress 30; exit $Ending }
    elseif ($begun -and (Test-Path -LiteralPath (Get-ProgressFile $begun)) -and (Test-Running $begun)) { Write-Progress-Of $begun 0; exit $Ending }
    elseif ($RemoveAll -and $Background) { Remove-Everything $RemoveAll; exit 0 }
    elseif ($RemoveAll) { Start-Away $RemoveAll; exit 0 }
    elseif ($Check) { Get-Found }
    elseif ($New -and $Background -and -not $Report) { Start-Background $New; exit $Ending }
    elseif ($New) { Install-New $New }
    elseif ($Into) { Install-Into $Into }
    elseif ($Remove) { Remove-From $Remove }
    else {
        . (Join-Path $PSScriptRoot 'window.ps1')
        exit 0
    }
} catch {
    if (-not $State.trouble) {
        $State.trouble = @{ code = 'unknown'; say = (Say 'setup.trouble.unknown' @{ detail = $_.Exception.Message }); link = ''; link_says = '' }
        Write-Log "$($_.Exception.Message) $($_.ScriptStackTrace)"
    }
}
$State.step = 'end'
Write-State
if ($State.trouble) {
    Write-Log "trouble $($State.trouble.code)"
    Write-Trouble $State.trouble
    exit 1
}
if ($Check) { Write-Found $State.done } else { Write-Done $State.done }
