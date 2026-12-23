<#
Puts Underlight on this computer.

  underlight.ps1                    opens the window, which hands on -From, -Smi, -ShortcutIn, -NoShortcut and -KeepDownload
  underlight.ps1 -Check             says what is here, and changes nothing
  underlight.ps1 -New <folder>      a ComfyUI of its own in a new folder
  underlight.ps1 -Into <folder>     one folder in a ComfyUI that is here already
  underlight.ps1 -Remove <folder>   takes that one folder out again

  -Start          open the desk when it is done
  -Language       en, zh-Hans, zh-Hant, ja, ko
  -From           another address of the ComfyUI archive, or the file itself; it still has to be the right one
  -NoShortcut     no shortcut on the desktop
  -KeepDownload   keep the archive
#>
param(
    [string]$New, [string]$Into, [string]$Remove, [switch]$Check, [switch]$Start, [string]$Language, [string]$From,
    [switch]$NoShortcut, [switch]$KeepDownload, [string]$ShortcutIn, [string]$Smi, [string]$Report
)
$ErrorActionPreference = 'Stop'
foreach ($part in 'words', 'report', 'computer', 'fetch', 'unpack') { . (Join-Path $PSScriptRoot "$part.ps1") }
if (-not $Language) { $Language = Get-PersonsLanguage }
Set-Language $Language
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$Engine = Read-Json (Join-Path $PSScriptRoot '..\engine.json')
$Pack = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$Beside = Split-Path $Pack
$Log = ''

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
        if ($answer.result.address) { return $answer.result.address }
        Set-Share $try 15
    }
    Stop-With 'slow_start'
}

function Install-New([string]$Folder) {
    $root = Resolve-Folder $Folder
    $card = Assert-Computer $Engine $Smi
    Assert-Folder $root $Engine
    $script:Log = Join-Path $root '_setup\install.log'
    try { $lock = [IO.File]::Open((Join-Path $root '_setup\lock'), 'OpenOrCreate', 'Write', 'None') } catch { Stop-With 'already_installing' }
    Set-Begun $root
    try {
        Write-Log "ComfyUI $($Engine.version) into $root, $($card.name) $($card.memory_gb) GB, driver $($card.driver), Windows $([Environment]::OSVersion.Version)"
        $comfy = Join-Path $root $Engine.folder
        if (-not (Test-Path -LiteralPath $comfy)) {
            Start-Step 'fetch'
            $archive = ''
            foreach ($given in $From, (Join-Path $Beside $Engine.archive.file), (Join-Path ([Environment]::GetFolderPath('UserProfile')) "Downloads\$($Engine.archive.file)")) {
                if (-not $archive -and $given -and $given -notmatch '^https?:' -and (Test-Path -LiteralPath $given)) {
                    if (Test-Whole $given $Engine.archive -Tell) { $archive = [IO.Path]::GetFullPath($given) }
                }
            }
            $fetched = -not $archive
            if ($fetched) {
                $url = $Engine.archive.url
                if ($From -match '^https?:') { $url = $From }
                $archive = Get-Wanted $Engine.archive $url (Join-Path $root '_setup')
            }
            Start-Step 'unpack'
            Expand-Engine $archive $root $Engine
            if ($fetched -and -not $KeepDownload) { [IO.File]::Delete($archive) }
        }
        Start-Step 'settle'
        $python = Join-Path $comfy 'python_embeded\python.exe'
        $links = ''
        if (-not $NoShortcut) { $links = $ShortcutIn; if (-not $links) { $links = [Environment]::GetFolderPath('Desktop') } }
        $added = Invoke-Pack $python $Pack 'add_to_comfyui' @{ folder = $comfy; start_file_too = $true; shortcut_in = $links }
        $script:State.done = @{ python = $python; pack = $added.result.folder; then = $added.result.then; address = ''; can_start = $true }
        if ($Start) { $script:State.done.address = Open-Desk $python $added.result.folder }
        Clear-Begun
        Write-Log 'done'
    } finally { $lock.Dispose() }
}

function Install-Into([string]$Folder) {
    Start-Step 'settle'
    $python = Find-Python $Folder
    if (-not $python) { Stop-With 'no_python' @{ folder = $Folder } }
    $added = Invoke-Pack $python $Pack 'add_to_comfyui' @{ folder = $Folder }
    $script:State.done = @{ python = $python; pack = $added.result.folder; then = $added.result.then; address = ''; can_start = $false }
    if ($Start) {
        if ($added.result.close_first) { Stop-With 'close_first' }
        $script:State.done.address = Open-Desk $python $added.result.folder
    }
}

function Remove-From([string]$Folder) {
    Start-Step 'remove'
    $python = Find-Python $Folder
    if (-not $python) { Stop-With 'no_python' @{ folder = $Folder } }
    $installed = (Invoke-Pack $python $Pack 'list_comfyui' @{ folder = $Folder }).result.comfyui[0].pack
    $gone = Invoke-Pack $python $installed 'remove_underlight'
    $script:State.done = @{ python = $python; pack = ''; then = $gone.result.then; address = ''; can_start = $false }
}

function Get-Found {
    Start-Step 'look'
    $found = @{ folder = (Get-SuggestedFolder); fetch = (Format-Size $Engine.archive.bytes); disk = (Format-Size $Engine.unpacked_bytes); trouble = $null; card = $null; comfyui = @() }
    $found.free = Format-Size (Get-FreeBytes $found.folder)
    $here = Get-Here $found.folder $Engine
    if ($here) { $found.here = Format-Size $here }
    $found.begun = Test-Unfinished $found.folder $Engine
    try { $found.card = Assert-Computer $Engine $Smi } catch { if (-not $script:State.trouble) { throw }; $found.trouble = $script:State.trouble; $script:State.trouble = $null }
    $python = Find-Python ''
    if ($python) { try { $found.comfyui = @((Invoke-Pack $python $Pack 'list_comfyui').result.comfyui | Where-Object { -not $_.too_old }) } catch { Write-Log "$_"; $script:State.trouble = $null } }
    $script:State.done = $found
}

try {
    if ($Check) { Get-Found }
    elseif ($New) { Install-New $New }
    elseif ($Into) { Install-Into $Into }
    elseif ($Remove) { Remove-From $Remove }
    else {
        $HandedOn = @(foreach ($name in 'From', 'Smi', 'ShortcutIn') { if ($PSBoundParameters[$name]) { "-$name `"$($PSBoundParameters[$name])`"" } }) + @(foreach ($name in 'NoShortcut', 'KeepDownload') { if ($PSBoundParameters[$name]) { "-$name" } }) -join ' '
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
    Write-Host ''
    Write-Host $State.trouble.say
    if ($State.trouble.link) { Write-Host "$($State.trouble.link_says): $($State.trouble.link)" }
    exit 1
}
if ($Check) { $State.done | ConvertTo-Json -Depth 5 } else { Write-Host ''; Write-Host $State.done.then; if ($State.done.address) { Write-Host $State.done.address } }
