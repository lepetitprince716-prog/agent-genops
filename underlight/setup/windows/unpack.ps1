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

function Expand-Engine([string]$Archive, [string]$Root, $Engine) {
    $draft = Join-Path $Root '_setup\unpacked'
    $whole = Join-Path $Root '_setup\unpacked.whole'
    if (-not (Test-Path -LiteralPath $whole)) {
        Expand-Archive7z $Archive $Root $draft $Engine
        [IO.File]::WriteAllText($whole, '')
    }
    Move-WhenFree (Join-Path $draft $Engine.folder) (Join-Path $Root $Engine.folder)
    [IO.File]::Delete($whole)
    [IO.Directory]::Delete($draft)
}

# A virus scanner may still be reading the new files, and Windows moves the folder only when it is done.
function Move-WhenFree([string]$From, [string]$To, [int]$Seconds = 180) {
    Start-Step 'settle'
    foreach ($try in 1..$Seconds) {
        try { [IO.Directory]::Move($From, $To); return } catch { $detail = $_.Exception.GetBaseException().Message; Start-Sleep 1 }
    }
    Write-Log $detail
    Stop-With 'files_busy'
}

function Expand-Archive7z([string]$Archive, [string]$Root, [string]$draft, $Engine) {
    [void][IO.Directory]::CreateDirectory($draft)
    # Windows 11 can open .7z by itself, faster than 7-Zip here. The tar of Windows 10 lacks that part.
    $tar = Join-Path ([Environment]::SystemDirectory) 'tar.exe'
    $ended = 1
    if ("$(& $tar --version 2>$null)" -match 'liblzma') { $ended = Invoke-Watched $tar "-xf `"$Archive`"" $draft $Engine.unpacked_bytes }
    if ($ended) {
        $seven = Find-Loaded $Engine.unpacker ''
        if (-not $seven) { $seven = Get-Wanted $Engine.unpacker (Get-Places $Engine.unpacker) (Join-Path $Root '_setup') }
        Start-Step 'unpack'
        $ended = Invoke-Watched $seven "x -y -bso0 -bsp0 -o. `"$Archive`"" $draft $Engine.unpacked_bytes
    }
    if ($ended) { Stop-With 'unpack_failed' @{ log = $script:Log } }
    $count = 0
    foreach ($file in [IO.Directory]::EnumerateFiles($draft, '*', 'AllDirectories')) { $count++ }
    Write-Log "$count files"
    if ($count -lt $Engine.files) { Stop-With 'files_missing' @{ count = $Engine.files - $count } 'https://support.microsoft.com/windows/protection-history-f1e5fd95-09b4-46d1-b8c7-1059a1e09708' }
}
