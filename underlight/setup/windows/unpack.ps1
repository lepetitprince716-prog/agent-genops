function Invoke-Watched([string]$Program, [string]$Arguments, [string]$In, [double]$Total) {
    $start = New-Object Diagnostics.ProcessStartInfo $Program, $Arguments
    $start.WorkingDirectory = $In; $start.UseShellExecute = $false; $start.CreateNoWindow = $true; $start.RedirectStandardError = $true
    $process = [Diagnostics.Process]::Start($start)
    $said = $process.StandardError.ReadToEndAsync()
    while (-not $process.WaitForExit(1000)) {
        $seen = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.Id)" -Property WriteTransferCount -ErrorAction SilentlyContinue
        if ($seen) { Set-Share $seen.WriteTransferCount $Total }
    }
    $words = $said.Result.Trim()
    if ($process.ExitCode) { Write-Log "$([IO.Path]::GetFileName($Program)) ended with $($process.ExitCode): $words" }
    $process.ExitCode
}

# Unpacked where it stays: Windows moves no folder while a virus scanner reads one of its new files, and that can take minutes.
# Until every file is there, the mark keeps everybody from taking the folder for a ComfyUI.
function Expand-Engine([string]$Archive, [string]$Root, $Engine) {
    $again = Test-Begun (Join-Path $Root $Engine.folder)
    [IO.File]::WriteAllText((Get-Mark $Root), '')
    # What a scanner holds of the last time cannot be written over at that moment.
    $pauses = @(0); if ($again) { $pauses = 0, 5, 20 }
    Expand-Archive7z $Archive $Root $Engine $pauses
    [IO.File]::Delete((Get-Mark $Root))
}

function Expand-Archive7z([string]$Archive, [string]$Root, $Engine, [double[]]$Pauses = @(0)) {
    # Windows 11 can open .7z by itself, faster than 7-Zip here. The tar of Windows 10 lacks that part.
    $tar = Join-Path ([Environment]::SystemDirectory) 'tar.exe'
    $ended = 1
    if ("$(& $tar --version 2>$null)" -match 'liblzma') { $ended = Invoke-Unpacker $tar "-xf `"$Archive`"" $Root $Engine $Pauses }
    if ($ended) {
        $seven = Find-Loaded $Engine.unpacker ''
        if (-not $seven) { $seven = Get-Wanted $Engine.unpacker (Get-Places $Engine.unpacker) (Join-Path $Root '_setup') }
        Start-Step 'unpack'
        $ended = Invoke-Unpacker $seven "x -y -bso0 -bsp0 -o. `"$Archive`"" $Root $Engine $Pauses
    }
    if ($ended) { Stop-With 'unpack_failed' @{ log = $script:Log } }
    $count = 0
    foreach ($file in [IO.Directory]::EnumerateFiles((Join-Path $Root $Engine.folder), '*', 'AllDirectories')) { $count++ }
    Write-Log "$count files"
    if ($count -lt $Engine.files) { Stop-With 'files_missing' @{ count = $Engine.files - $count } 'https://support.microsoft.com/windows/protection-history-f1e5fd95-09b4-46d1-b8c7-1059a1e09708' }
}

function Invoke-Unpacker([string]$Program, [string]$Arguments, [string]$Root, $Engine, [double[]]$Pauses) {
    foreach ($pause in $Pauses) {
        Start-Sleep -Milliseconds (1000 * $pause)
        $ended = Invoke-Watched $Program $Arguments $Root $Engine.unpacked_bytes
        if (-not $ended) { break }
    }
    $ended
}
