# Checks of the installer that need no download: the computer, the folder, and a small file from a server that breaks off.
$ErrorActionPreference = 'Stop'
foreach ($part in 'words', 'report', 'computer', 'fetch', 'unpack') { . (Join-Path $PSScriptRoot "$part.ps1") }
Set-Language 'en'
$Engine = Read-Json (Join-Path $PSScriptRoot '..\engine.json')
$Beside = 'the folder of Install'
$Log = ''
$script:Report = ''
$Failed = 0
$Home1 = Join-Path ([IO.Path]::GetTempPath()) "ul-$PID"
[void][IO.Directory]::CreateDirectory($Home1)

function Assert-Equal($Wanted, $Got, [string]$About) {
    if ("$Wanted" -ne "$Got") { $script:Failed++; Write-Output "FAIL $About : wanted '$Wanted', got '$Got'" } else { Write-Output "ok   $About" }
}
function Get-TroubleOf([scriptblock]$Act) {
    $script:State.trouble = $null
    try { [void](& $Act) } catch { if (-not $script:State.trouble) { return "$_" } }
    $said = $script:State.trouble
    $script:State.trouble = $null
    if ($said) { $said.code } else { 'none' }
}
function New-Smi([string]$Line) {
    $file = Join-Path $Home1 "smi-$([guid]::NewGuid().ToString('N')).cmd"
    [IO.File]::WriteAllText($file, "@echo $Line`r`n")
    $file
}

try {
    Assert-Equal 'driver_too_old' (Get-TroubleOf { Assert-Computer $Engine (New-Smi 'NVIDIA GeForce RTX 3060, 566.36, 12288, 8.6') }) 'an older driver'
    Assert-Equal 'card_too_old' (Get-TroubleOf { Assert-Computer $Engine (New-Smi 'NVIDIA GeForce GTX 1080 Ti, 591.10, 11264, 6.1') }) 'an older card'
    Assert-Equal 'none' (Get-TroubleOf { Assert-Computer $Engine (New-Smi 'NVIDIA GeForce GTX 1660 Ti, 580.88, 6144, 7.5') }) 'the oldest card and driver that work'

    $busy = Join-Path $Home1 'busy'; [void][IO.Directory]::CreateDirectory($busy); [IO.File]::WriteAllText("$busy\mine.txt", 'x')
    Assert-Equal 'folder_not_empty' (Get-TroubleOf { Assert-Folder $busy $Engine }) 'a folder with other things'
    Assert-Equal "$busy\Underlight" (Resolve-Folder $busy) 'gets a folder of its own inside'
    Assert-Equal 'folder_system' (Get-TroubleOf { Assert-Folder "$env:ProgramFiles\Underlight" $Engine }) 'Program Files'
    Assert-Equal 'folder_drive' (Get-TroubleOf { Assert-Folder '\\server\share\Underlight' $Engine }) 'a network folder'
    Assert-Equal 'folder_long' (Get-TroubleOf { Assert-Folder "$([IO.Path]::GetPathRoot($Home1))$('a' * 55)" $Engine }) 'a folder in which the longest file of ComfyUI would not fit'
    $env:OneDrive = Join-Path $Home1 'cloud'
    Assert-Equal 'folder_cloud' (Get-TroubleOf { Assert-Folder "$env:OneDrive\Underlight" $Engine }) 'OneDrive'

    $Pack = Join-Path $Home1 'pack'
    $chosen = Join-Path $Home1 'a place of their own'
    [void][IO.Directory]::CreateDirectory("$chosen\_setup"); [IO.File]::WriteAllText("$chosen\_setup\install.log", ''); [IO.File]::WriteAllText("$chosen\_setup\$($Engine.archive.file).part", '12345')
    Set-Begun $chosen
    Assert-Equal $chosen (Get-SuggestedFolder) 'the folder in which an earlier time stopped is proposed again'
    Assert-Equal 'True' (Test-Unfinished $chosen $Engine) 'as unfinished'
    Assert-Equal 5 (Get-Here $chosen $Engine) 'with what lies there already'
    Clear-Begun
    [void][IO.Directory]::CreateDirectory("$chosen\$($Engine.folder)")
    Assert-Equal 'False' (Test-Unfinished $chosen $Engine) 'one that is complete'
    Assert-Equal 'False' ((Get-SuggestedFolder) -eq $chosen) 'and not any more when it is finished'

    $new = Join-Path $Home1 'unpacked'; [void][IO.Directory]::CreateDirectory("$new\inside")
    $held = [IO.File]::Open("$new\inside\scanned.txt", 'Create', 'Write', 'None')
    Assert-Equal 'files_busy' (Get-TroubleOf { Move-WhenFree $new "$new.there" 2 }) 'new files that a virus scanner still reads'
    $held.Dispose()
    Assert-Equal 'none' (Get-TroubleOf { Move-WhenFree $new "$new.there" 2 }) 'and are free again'

    $began = [DateTime]::Now; $script:Lately = @()
    Assert-Equal -1 (Get-SecondsLeft $began 1500e6 2000e6) 'no time is told before it can be known'
    [void](Get-SecondsLeft $began.AddSeconds(5) 1501e6 2000e6)
    Assert-Equal 490 (Get-SecondsLeft $began.AddSeconds(10) 1510e6 2000e6) 'what was here before is not taken for speed'
    foreach ($s in 11..60) { $left = Get-SecondsLeft $began.AddSeconds($s) (1510e6 + ($s - 10) * 5e6) 2000e6 }
    Assert-Equal 48 $left 'a slow start is forgotten'
    $script:Lately = @()
    [void](Get-SecondsLeft $began 0 2000e6); [void](Get-SecondsLeft $began.AddSeconds(20) 0 2000e6); [void](Get-SecondsLeft $began.AddSeconds(20.1) 1e6 2000e6)
    Assert-Equal 190 (Get-SecondsLeft $began.AddSeconds(30) 100e6 2000e6) 'nor is the wait for the first byte'

    $bytes = New-Object byte[] 3000000; (New-Object Random 5).NextBytes($bytes)
    $given = Join-Path $Home1 'given.bin'; [IO.File]::WriteAllBytes($given, $bytes)
    $wanted = @{ file = 'got.bin'; url = 'https://example.org/got.bin'; bytes = $bytes.Length; sha256 = (Get-Hash $given) }
    Assert-Equal 'True' (Test-Whole $given $wanted) 'the right file is known by its hash'

    # Each answer sends one more third of the file and then hangs up.
    $door = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback), 0
    $door.Start()
    $port = $door.LocalEndpoint.Port
    $server = [PowerShell]::Create()
    [void]$server.AddScript({
        param($door, $bytes, $ranges)
        while ($true) {
            $client = $door.AcceptTcpClient(); $stream = $client.GetStream(); $reader = New-Object IO.StreamReader $stream
            $from = 0
            while ($line = $reader.ReadLine()) { if ($line -match 'Range: bytes=(\d+)-') { $from = [int]$Matches[1] } }
            $ranges.Add($from)
            $head = "HTTP/1.1 $(if ($from) { '206 Partial Content' } else { '200 OK' })`r`nContent-Length: $($bytes.Length - $from)`r`nConnection: close`r`n`r`n"
            $raw = [Text.Encoding]::ASCII.GetBytes($head); $stream.Write($raw, 0, $raw.Length)
            $stream.Write($bytes, $from, [math]::Min(1000000, $bytes.Length - $from)); $stream.Flush(); $client.Close()
        }
    }).AddArgument($door).AddArgument($bytes)
    $ranges = [Collections.ArrayList]::Synchronized((New-Object Collections.ArrayList))
    [void]$server.AddArgument($ranges); [void]$server.BeginInvoke()
    $met = Get-TroubleOf { $script:Got = Get-Wanted $wanted "http://127.0.0.1:$port/got.bin" $Home1 }
    Assert-Equal 'none' $met 'a connection that breaks off twice'
    Assert-Equal $wanted.sha256 (Get-Hash (Join-Path $Home1 'got.bin')) 'the file is whole'
    Assert-Equal '0 1000000 2000000' ($ranges -join ' ') 'each try goes on where the last one ended'
    $other = @{ file = 'other.bin'; url = 'https://example.org/other.bin'; bytes = $bytes.Length; sha256 = 'f' * 64 }
    Assert-Equal 'download_damaged' (Get-TroubleOf { Get-Wanted $other "http://127.0.0.1:$port/other.bin" $Home1 }) 'a file that is not the pinned one'
    Assert-Equal 'False' (Test-Path (Join-Path $Home1 'other.bin')) 'is not kept'

} finally { if ($door) { $door.Stop() }; [IO.Directory]::Delete($Home1, $true) }
exit $Failed
