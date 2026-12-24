function Get-Card([string]$Smi) {
    if (-not $Smi) { $Smi = Join-Path ([Environment]::SystemDirectory) 'nvidia-smi.exe' }
    $line = $null
    if (Test-Path -LiteralPath $Smi) {
        $line = @(& $Smi '--query-gpu=name,driver_version,memory.total,compute_cap' '--format=csv,noheader,nounits' 2>$null) | Where-Object { ($_ -split ',').Count -eq 4 } |
            Sort-Object { -[double](($_ -split ',')[2]) } | Select-Object -First 1
    }
    if ($line) {
        $part = $line -split ',' | ForEach-Object { $_.Trim() }
        return @{ name = $part[0]; driver = $part[1]; memory_gb = [math]::Round([double]$part[2] / 1024); compute = $part[3] }
    }
    $listed = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
    @{ name = "$($listed | Where-Object { $_ -match 'NVIDIA' } | Select-Object -First 1)"; driver = ''; memory_gb = 0; compute = '' }
}

function Assert-Computer($Engine, [string]$Smi) {
    if ([Environment]::OSVersion.Version.Build -lt 17763 -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { Stop-With 'windows_too_old' }
    $card = Get-Card $Smi
    if (-not $card.name) { Stop-With 'no_nvidia' }
    $drivers = 'https://www.nvidia.com/en-us/drivers/'
    if (-not $card.driver) { Stop-With 'no_driver' @{ card = $card.name } $drivers }
    if ([version]$card.compute -lt [version]$Engine.compute) { Stop-With 'card_too_old' @{ card = $card.name } $Engine.page }
    if ([version]$card.driver -lt [version]$Engine.driver) { Stop-With 'driver_too_old' @{ has = $card.driver; needs = $Engine.driver } $drivers }
    if (-not (Test-Path (Join-Path ([Environment]::SystemDirectory) 'msvcp140.dll'))) { Stop-With 'runtime_missing' @{} 'https://aka.ms/vc14/vc_redist.x64.exe' }
    $card
}

function Get-FreeBytes([string]$Folder) { ([IO.DriveInfo]([IO.Path]::GetPathRoot($Folder))).AvailableFreeSpace }

function Test-Ours([string]$Folder) { Test-Path -LiteralPath (Join-Path $Folder '_setup\install.log') }

function Get-Mark([string]$Folder) { Join-Path $Folder '_setup\unpacking' }

# A ComfyUI of which some files are still missing.
function Test-Begun([string]$ComfyUI) { Test-Path -LiteralPath (Get-Mark (Split-Path $ComfyUI)) }

function Test-Unpacked([string]$Folder, $Engine) {
    $comfy = Join-Path $Folder $Engine.folder
    (Test-Path -LiteralPath $comfy) -and -not (Test-Begun $comfy)
}

function Test-Unfinished([string]$Folder, $Engine) {
    ((Test-Ours $Folder) -and -not (Test-Unpacked $Folder $Engine)) -or $Folder -eq (Get-Begun)
}

function Test-Empty([string]$Folder) { -not (Test-Path -LiteralPath $Folder) -or -not @([IO.Directory]::EnumerateFileSystemEntries($Folder) | Select-Object -First 1) }

# The next double-click on Install goes on in the folder that the person chose, wherever it is.
function Get-BegunNote { Join-Path $script:Pack '.state\begun.txt' }

function Set-Begun([string]$Folder) {
    try { [void][IO.Directory]::CreateDirectory((Split-Path (Get-BegunNote))); [IO.File]::WriteAllText((Get-BegunNote), $Folder) } catch { Write-Log "$_" }
}

function Clear-Begun { if (Test-Path -LiteralPath (Get-BegunNote)) { [IO.File]::Delete((Get-BegunNote)) } }

function Get-Begun {
    if (Test-Path -LiteralPath (Get-BegunNote)) {
        $noted = [IO.File]::ReadAllText((Get-BegunNote))
        if (Test-Ours $noted) { $noted }
    }
}

function Get-Here([string]$Folder, $Engine) {
    $whole = Join-Path $Folder "_setup\$($Engine.archive.file)"
    foreach ($file in $whole, "$whole.part") { if (Test-Path -LiteralPath $file) { return (Get-Item -LiteralPath $file).Length } }
    0
}

function Get-Size([string]$Folder) {
    $bytes = [long]0
    if (Test-Path -LiteralPath $Folder) { foreach ($file in ([IO.DirectoryInfo]$Folder).EnumerateFiles('*', 'AllDirectories')) { $bytes += $file.Length } }
    $bytes
}

function Get-SuggestedFolder {
    $noted = Get-Begun
    if ($noted) { return $noted }
    $drives = @([IO.DriveInfo]::GetDrives() | Where-Object { $_.DriveType -eq 'Fixed' -and $_.IsReady } | Sort-Object { -$_.AvailableFreeSpace })
    $begun = $drives | ForEach-Object { Join-Path $_.Name 'Underlight' } | Where-Object { Test-Unfinished $_ $script:Engine } | Select-Object -First 1
    if ($begun) { return $begun }
    foreach ($number in '', 2, 3, 4, 5) {
        $folder = Join-Path $drives[0].Name "Underlight$number"
        if (Test-Empty $folder) { return $folder }
    }
}

function Resolve-Folder([string]$Folder) {
    # A folder that holds other things gets one of its own inside.
    $folder = [IO.Path]::GetFullPath($Folder).TrimEnd('\')
    if ($folder.EndsWith(':')) { $folder += '\' }
    if ((Test-Ours $folder) -or (Test-Empty $folder)) { $folder } else { Join-Path $folder 'Underlight' }
}

function Assert-Folder([string]$Folder, $Engine) {
    $root = [IO.Path]::GetPathRoot($Folder)
    if ($root -notmatch '^[A-Za-z]:\\$' -or ([IO.DriveInfo]$root).DriveType -ne 'Fixed') { Stop-With 'folder_drive' }
    foreach ($cloud in @($env:OneDrive, $env:OneDriveConsumer, $env:OneDriveCommercial) | Where-Object { $_ }) {
        if ("$Folder\".StartsWith("$cloud\", 'OrdinalIgnoreCase')) { Stop-With 'folder_cloud' }
    }
    foreach ($system in $env:SystemRoot, $env:ProgramFiles, ${env:ProgramFiles(x86)}) {
        if ("$Folder\".StartsWith("$system\", 'OrdinalIgnoreCase')) { Stop-With 'folder_system' }
    }
    # Windows stops at 259 letters unless somebody has allowed more.
    if ($Folder.Length + '\'.Length + $Engine.longest_path -gt 259) { Stop-With 'folder_long' }
    if (-not (Test-Ours $Folder) -and -not (Test-Empty $Folder)) { Stop-With 'folder_not_empty' @{ folder = $Folder } }
    if (-not (Test-Unpacked $Folder $Engine)) {
        $free = Get-FreeBytes $Folder
        if ($free + (Get-Here $Folder $Engine) + (Get-Size (Join-Path $Folder $Engine.folder)) -lt $Engine.free_gb * 1e9) { Stop-With 'folder_full' @{ free = (Format-Size $free); needs = "$($Engine.free_gb) GB" } }
    }
    try { [void][IO.Directory]::CreateDirectory((Join-Path $Folder '_setup')) } catch { Stop-With 'folder_refused' @{ detail = $_.Exception.GetBaseException().Message } }
}

function Find-Python([string]$Near) {
    # Any Python from 3.10 on will do for looking around and copying. A ComfyUI brings one.
    $places = @()
    if ($Near) { foreach ($at in $Near, (Split-Path $Near)) { if ($at) { $places += "$at\python_embeded\python.exe", "$at\.venv\Scripts\python.exe", "$at\venv\Scripts\python.exe", "$at\python\python.exe", "$at\standalone-env\python.exe" } } }
    $places += @(Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'main\.py' } | ForEach-Object { $_.ExecutablePath })
    foreach ($drive in [IO.DriveInfo]::GetDrives() | Where-Object { $_.DriveType -eq 'Fixed' -and $_.IsReady }) {
        foreach ($first in Get-ChildItem -LiteralPath $drive.Name -Directory -ErrorAction SilentlyContinue) {
            $places += "$($first.FullName)\python_embeded\python.exe"
            if ($first.Name -notmatch '^(Windows|Users|Program Files.*|ProgramData)$') {
                $places += Get-ChildItem -LiteralPath $first.FullName -Directory -ErrorAction SilentlyContinue | ForEach-Object { "$($_.FullName)\python_embeded\python.exe" }
            }
        }
    }
    foreach ($hive in 'HKCU:', 'HKLM:') {
        $places += Get-ChildItem "$hive\Software\Python\PythonCore" -ErrorAction SilentlyContinue | ForEach-Object { "$((Get-ItemProperty "$($_.PSPath)\InstallPath" -ErrorAction SilentlyContinue).'(default)')\python.exe" }
    }
    foreach ($python in $places | Where-Object { $_ } | Select-Object -Unique) {
        if ((Test-Path -LiteralPath $python) -and -not (Test-Begun (Split-Path (Split-Path $python))) -and "$(& $python -I -c 'import sys; print(sys.version_info >= (3, 10))' 2>$null)" -eq 'True') { return $python }
    }
}
