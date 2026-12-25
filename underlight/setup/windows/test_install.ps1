# Checks of the installer that need no download: the computer, the folder, and a small file from a server that breaks off.
$ErrorActionPreference = 'Stop'
foreach ($part in 'words', 'report', 'computer', 'fetch', 'unpack', 'told', 'background', 'away') { . (Join-Path $PSScriptRoot "$part.ps1") }
Set-Language 'en'
$Engine = Read-Json (Join-Path $PSScriptRoot '..\engine.json')
$Beside = 'the folder of Install'
$Log = ''
$script:Report = ''
$Failed = 0
$Home1 = Join-Path ([IO.Path]::GetTempPath()) "ul-$PID"
[void][IO.Directory]::CreateDirectory($Home1)

function Assert-Equal($Wanted, $Got, [string]$About) {
    if ("$Wanted" -ne "$Got") { $script:Failed++; Write-Output "FAIL $About : wanted '$Wanted', got '$Got'"; if ($script:Log -and (Test-Path -LiteralPath $script:Log)) { Get-Content -LiteralPath $script:Log -Tail 12 | ForEach-Object { "     $_" } } } else { Write-Output "ok   $About" }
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
    Assert-Equal 'none' (Get-TroubleOf { Set-Share 1 2 }) 'how far it is can be told before the first step has a name'
    Assert-Equal 'driver_too_old' (Get-TroubleOf { Assert-Computer $Engine (New-Smi 'NVIDIA GeForce RTX 3060, 566.36, 12288, 8.6') }) 'an older driver'
    Assert-Equal 'card_too_old' (Get-TroubleOf { Assert-Computer $Engine (New-Smi 'NVIDIA GeForce GTX 1080 Ti, 591.10, 11264, 6.1') }) 'an older card'
    Assert-Equal 'none' (Get-TroubleOf { Assert-Computer $Engine (New-Smi 'NVIDIA GeForce GTX 1660 Ti, 580.88, 6144, 7.5') }) 'the oldest card and driver that work'

    $busy = Join-Path $Home1 'busy'; [void][IO.Directory]::CreateDirectory($busy); [IO.File]::WriteAllText("$busy\mine.txt", 'x')
    Assert-Equal 'folder_not_empty' (Get-TroubleOf { Assert-Folder $busy $Engine }) 'a folder with other things'
    Assert-Equal "$busy\Underlight" (Resolve-Folder $busy) 'gets a folder of its own inside'
    Assert-Equal 'folder_system' (Get-TroubleOf { Assert-Folder "$env:ProgramFiles\Underlight" $Engine }) 'Program Files'
    Assert-Equal 'folder_drive' (Get-TroubleOf { Assert-Folder '\\server\share\Underlight' $Engine }) 'a network folder'
    Assert-Equal 'folder_long' (Get-TroubleOf { Assert-Folder "$([IO.Path]::GetPathRoot($Home1))$('a' * 75)" $Engine }) 'a folder in which the longest file of ComfyUI would not fit'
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

    $small = [pscustomobject]@{ folder = 'Comfy'; files = 3; unpacked_bytes = 30; unpacker = $Engine.unpacker; archive = $Engine.archive }
    $tar = Join-Path ([Environment]::SystemDirectory) 'tar.exe'
    if ("$(& $tar --version 2>$null)" -match 'liblzma') {
        $given = Join-Path $Home1 'given'; $there = Join-Path $Home1 'there'; $comfy = "$there\Comfy"
        [void][IO.Directory]::CreateDirectory("$given\Comfy\python_embeded"); [void][IO.Directory]::CreateDirectory("$there\_setup"); [IO.File]::WriteAllText("$there\_setup\install.log", '')
        foreach ($name in 'a.txt', 'b.txt', 'python_embeded\python.exe') { [IO.File]::WriteAllText("$given\Comfy\$name", "right $name") }
        & $tar -cf "$Home1\small.7z" --format 7zip -C $given Comfy

        $small.files = 4
        Assert-Equal 'files_missing' (Get-TroubleOf { Expand-Engine "$Home1\small.7z" $there $small }) 'a file that is gone right after unpacking'
        Assert-Equal 'True True' "$(Test-Unfinished $there $small) $(Test-Begun $comfy)" 'leaves the mark of one that is not whole'
        Assert-Equal 'False' ((Find-Python $comfy) -like "$comfy*") 'whose Python nobody starts'
        Assert-Equal 53 (Get-Size $comfy) 'and what lies there counts for the room it takes'

        $small.files = 3
        [IO.File]::WriteAllText("$comfy\a.txt", 'ha'); [IO.File]::Delete("$comfy\b.txt")
        $scanner = [PowerShell]::Create(); $held = [IO.File]::Open("$comfy\a.txt", 'Open', 'Read', 'Read')
        [void]$scanner.AddScript({ param($held) Start-Sleep 3; $held.Dispose() }).AddArgument($held)
        [void]$scanner.BeginInvoke()
        Assert-Equal 'none' (Get-TroubleOf { Expand-Engine "$Home1\small.7z" $there $small }) 'the next time unpacks over it, also what a virus scanner still reads'
        Assert-Equal 'right a.txt right b.txt False' "$([IO.File]::ReadAllText("$comfy\a.txt")) $([IO.File]::ReadAllText("$comfy\b.txt")) $(Test-Unfinished $there $small)" 'and then it is whole'
        $scanner.Dispose()
    }

    function Get-Told([scriptblock]$Act) { (& $Act 6>&1 | ForEach-Object { "$_" }) -join "`n" }
    Assert-Equal 'zh-Hant zh-Hans ja en' "$(Get-NearestLanguage 'zh-TW') $(Get-NearestLanguage 'zh_CN') $(Get-NearestLanguage 'ja-JP') $(Get-NearestLanguage 'fr')" 'a language is known under its other names'
    $HandedOn = ''; $going = Join-Path $Home1 'going on'; $file = Get-ProgressFile $going
    $found = @{ folder = $going; fetch = '2.1 GB'; disk = '4.6 GB'; free = '50 GB'; trouble = $null; old = @('X:\old'); comfyui = @(foreach ($n in 'theirs', 'more') { [pscustomobject]@{ folder = "E:\$n"; has_underlight = $false } }) }
    $told = Get-Told { Write-Found $found }
    foreach ($part in 'ASK THE PERSON', '2.1 GB', '50 GB', (Say 'setup.time'), (Say 'setup.whose'), '5.6 GB', '18.6 GB', '10.2 GB', '1 more ComfyUI', "A. $(Get-NewLine $going)", "   $(Get-Line '-Into "E:\theirs"')") { Assert-Equal 'True' ($told.Contains($part)) "whoever looks is told to ask, with $part" }
    Assert-Equal 'True False' "$($told.IndexOf('E:\theirs') -gt $told.IndexOf('ONLY AFTER')) $($told.Contains('X:\old'))" 'and no path of a ComfyUI is read out to somebody who has not chosen it'
    Assert-Equal 'True' ($told.IndexOf((Say 'setup.kind').Substring(0, 20)) -lt $told.IndexOf('-New')) 'and the lines come after the questions'
    $computer = $found.trouble; $found.trouble = @{ say = 'No card.'; link = '' }
    Assert-Equal 'True False' "$($told = Get-Told { Write-Found $found }; $told.Contains('A. Only now ask which')) $($told.Contains('-New'))" 'where no new one runs, only the one that is there is offered'
    $found.trouble = $computer

    Assert-Equal 'Go? Go?' "$(Format-Asked 'Go?' 'YesNo' 'en-GB') $(Format-Asked 'Go?' 'OK' 'zh-CN')" 'buttons the person can read are not explained'
    foreach ($windows in 'zh-CN', 'fr-FR') { foreach ($buttons in 'YesNo', 'RetryCancel') { Assert-Equal "Go?`n`n$(Say "setup.buttons.$buttons")" (Format-Asked 'Go?' $buttons $windows) "$buttons in the language of a $windows Windows" } }
    foreach ($language in $Languages) {
        Set-Language $language
        Assert-Equal 'True True' "$((Say 'setup.buttons.YesNo').Length -gt 5) $((Say 'setup.step.ask').Contains('Windows'))" "and whoever tells them of the window in $language says so"
    }
    Set-Language 'zh-Hant'
    Assert-Equal 'True False' "$((Format-Asked 'Go?' 'YesNo' 'zh-CN').Contains((Say 'setup.buttons.YesNo'))) $((Format-Asked 'Go?' 'YesNo' 'zh-TW').Contains((Say 'setup.buttons.YesNo')))" 'the two ways to write Chinese are two languages'
    Set-Language 'en'

    [void][IO.Directory]::CreateDirectory("$Home1\asked\_setup"); $script:Shown = @()
    function Show-Question([string]$Text) { $script:Shown += $Text; $script:Yes }
    $Yes = $false
    Assert-Equal 'not_wanted' (Get-TroubleOf { Confirm-Person "$Home1\asked" 'setup.ask' '2.1 GB' }) 'nothing begins when the person says no'
    $Yes = $true
    foreach ($time in 1, 2) { Assert-Equal 'none' (Get-TroubleOf { Confirm-Person "$Home1\asked" 'setup.ask' '2.1 GB' }) 'or before they said yes' }
    Assert-Equal "2 True True" "$($Shown.Count) $($Shown[1].Contains("$Home1\asked")) $($Shown[1].Contains('2.1 GB'))" 'and once they did, the same folder is not asked for again'
    Assert-Equal 'True 1' "$((Get-Told { Write-Progress-Of $going 0 }).Contains('Nothing was begun')) $Ending" 'an installation nobody began'
    [void][IO.Directory]::CreateDirectory("$going\_setup"); [IO.File]::WriteAllText("$going\_setup\install.log", ''); $Ending = 0
    $held = [IO.File]::Open("$going\_setup\lock", 'OpenOrCreate', 'Write', 'None')
    [IO.File]::WriteAllText($file, "{`"step`":`"fetch`",`"began`":$([DateTimeOffset]::Now.ToUnixTimeSeconds() - 100),`"share`":0.25,`"amount`":`"Got 0.5 GB of 2.1 GB.`",`"left`":300}")
    [IO.File]::SetLastWriteTime($file, [DateTime]::Now.AddHours(-1))
    $told = Get-Told { Write-Progress-Of $going 0 }; $fits = $told -match '^Downloading ComfyUI: 25%\. Got 0\.5 GB of 2\.1 GB\. It is (\d\d:\d\d) now, and the desk opens at about (\d\d:\d\d)\.'
    Assert-Equal 'True True' "$fits $((([DateTime]$Matches[2] - [DateTime]$Matches[1]).TotalMinutes + 1440) % 1440 -in 9, 10)" 'one that runs says the step, how much, what time it is and when the desk opens'
    $quick = [pscustomobject]@{ step = 'unpack'; began = [DateTimeOffset]::Now.ToUnixTimeSeconds() - 14; share = 0.9; amount = ''; left = 2 }
    $fits = (Format-Progress $quick) -match 'It is (\d\d:\d\d) now, and the desk opens at about (\d\d:\d\d)\.'
    Assert-Equal 'True True' "$fits $((([DateTime]$Matches[2] - [DateTime]$Matches[1]).TotalMinutes + 1440) % 1440 -le 2)" 'a quick computer is not given minutes that a slow one needs'
    Assert-Equal 'True' ($told.Contains('end your turn')) 'and nobody sits there without a word'
    Assert-Equal 'True' ((Get-Told { Write-Progress-Of $going 0 }).Contains('drawings about 19 minutes, photographs about 61 minutes')) 'and how long the model takes at this speed'
    $young = [pscustomobject]@{ step = 'fetch'; began = [DateTimeOffset]::Now.ToUnixTimeSeconds() - 30; share = 0.01; amount = 'Got 35 MB of 2.1 GB.'; left = 2000 }
    Assert-Equal "Downloading ComfyUI: 1%. Got 35 MB of 2.1 GB. $(Say 'setup.time')" (Format-Progress $young) 'and the first slow seconds promise nothing'
    $held.Dispose()
    Assert-Equal 'True 1' "$((Get-Told { Write-Progress-Of $going 0 }).Contains((Get-NewLine $going))) $Ending" 'one that was ended from outside gives the line that goes on'
    [IO.File]::WriteAllText($file, '{"step":"end","trouble":{"say":"The drive is full.","link":""}}'); $Ending = 0
    Assert-Equal 'True 1' "$((Get-Told { Write-Progress-Of $going 0 }).Contains('The drive is full.')) $Ending" 'one that stopped says why'
    [IO.File]::WriteAllText($file, '{"step":"end","trouble":null,"done":{"then":"Ready.","python":"D:\\it\\python.exe","pack":"D:\\it\\pack","address":"http://here","opened":"No browser."}}'); $Ending = 0
    $told = Get-Told { Write-Progress-Of $going 0 }
    Assert-Equal 'True True True 0' "$($told.Contains('http://here')) $($told.Contains('No browser.')) $($told.Contains('D:\it\python.exe -s D:\it\pack\cli.py get_ready --model anima-turbo')) $Ending" 'one that is done gives the address, whether it opened, and the next line'

    $ours = Join-Path $Home1 'ours to go'; [void][IO.Directory]::CreateDirectory("$ours\_setup"); [IO.File]::WriteAllText("$ours\a.txt", '')
    $begun = ''; function Start-Apart([string]$Words) { $script:begun = $Words }
    Assert-Equal 'not_made_by_us ' "$(Get-TroubleOf { Start-Away $ours }) $begun" 'a folder this installer did not make is not taken away'
    [IO.File]::WriteAllText("$ours\_setup\install.log", '')
    $told = Get-Told { Start-Away "$ours\$($Engine.folder)" }
    Assert-Equal "True $(Say 'setup.away.asked')" "$($begun.Contains("-RemoveAll $(Get-Quoted $ours) -Background")) $told" 'one that it made is asked about in a window, whichever of its two folders was named'
    $held = [IO.File]::OpenRead("$ours\a.txt")
    Assert-Equal 'False' (Test-Free $ours 1) 'what a program holds open is noticed before anything goes'
    $held.Dispose()
    Assert-Equal 'True True' "$(Test-Free $ours 5) $(Test-Path "$ours\a.txt")" 'and the look itself changes nothing'

    $Pack = Join-Path $Home1 'installed'; [void][IO.Directory]::CreateDirectory($Pack); $asked = $said = $gone = ''; $yes = $false; $at = Get-Location
    function Find-Python { 'python' }
    function Close-OurPrograms { }
    function Show-Question([string]$Words) { $script:asked = $Words; $script:yes }
    function Show-Told([string]$Words) { $script:said = $Words }
    function Send-ToBin([string[]]$Paths) { $script:gone = "$Paths"; $true }
    function Invoke-Pack([string]$Python, [string]$From, [string]$Operation) {
        if (-not (Test-Path -LiteralPath $From)) { throw "nothing is in $From" }
        if ($Operation -eq 'remove_underlight') { [IO.Directory]::Move($From, "$From.disabled"); return [pscustomobject]@{ result = [pscustomobject]@{ moved_to = "$From.disabled" } } }
        $still = ''; if (Test-Path -LiteralPath $Pack) { $still = $Pack }
        [pscustomobject]@{ result = [pscustomobject]@{ folder = $ours; size = '4.8 GB'; pictures = 0; trainings = $trained; stays = @('my taxes.txt'); pack = $still; goes = @("$ours\a.txt") } }
    }
    Remove-Everything $ours
    Assert-Equal "True True  " "$($asked.Contains('my taxes.txt')) $(Test-Path -LiteralPath $Pack) $gone $said" 'after a no nothing has changed, and the question named what is not from us'
    $without = $asked; $trained = 2; Remove-Everything $ours; $clause = Say 'setup.away.trainings' @{ count = 2 }
    Assert-Equal 'False True True' "$($without.Contains('raining')) $($clause.Contains('2')) $($asked.Contains($clause))" 'and trainings only where there are any'
    $yes = $true; Remove-Everything $ours; Set-Location $at
    Assert-Equal "$ours\a.txt True" "$gone $($said.StartsWith((Say 'setup.away.done' @{ folder = $ours })))" 'begun from the installed pack, which moves itself on the way, it still comes to the end'
    foreach ($part in 'report', 'computer', 'background', 'away') { . (Join-Path $PSScriptRoot "$part.ps1") }

    function Show-Told([string]$Text, [string]$Buttons, [string]$Sign, [string]$Enter = 'Button1') { $script:shown = "$Buttons $Enter" }
    [void](Show-Question 'Go?'); $plain = $shown; [void](Show-Question 'Go?' -Careful)
    Assert-Equal 'YesNo Button1, YesNo Button2' "$plain, $shown" 'Enter is no where a yes takes something away'
    function Find-Python { 'python' }
    function Invoke-Pack { [pscustomobject]@{ result = [pscustomobject]@{ folder = $ours; size = '4.8 GB' } } }
    $shown = ''; $at = Get-Location; Remove-Everything $ours; Set-Location $at
    Assert-Equal 'YesNo Button2' $shown 'and the window that takes everything away asks like that'
    foreach ($part in 'computer', 'background') { . (Join-Path $PSScriptRoot "$part.ps1") }

    $hold = Join-Path $Home1 'hold'; [IO.File]::WriteAllText($hold, '')
    $caller = New-Object Diagnostics.ProcessStartInfo 'powershell.exe', "-NoProfile -ExecutionPolicy Bypass -Command `". '$PSScriptRoot\background.ps1'; Start-Apart '-NoProfile -Command while (Test-Path ''$hold'') { Start-Sleep 1 }'`""
    $caller.UseShellExecute = $false; $caller.CreateNoWindow = $true; $caller.RedirectStandardOutput = $true; $caller.RedirectStandardError = $true
    $caller = [Diagnostics.Process]::Start($caller)
    Assert-Equal 'True' ([Threading.Tasks.Task]::WaitAll(@($caller.StandardOutput.ReadToEndAsync(), $caller.StandardError.ReadToEndAsync()), 40000)) 'what goes on in the background holds nothing of its caller'
    [IO.File]::Delete($hold)

    $began = [DateTime]::Now; $script:Lately = @()
    Assert-Equal -1 (Get-SecondsLeft $began 1500e6 2000e6) 'no time is told before it can be known'
    [void](Get-SecondsLeft $began.AddSeconds(5) 1501e6 2000e6)
    Assert-Equal 490 (Get-SecondsLeft $began.AddSeconds(10) 1510e6 2000e6) 'what was here before is not taken for speed'
    foreach ($s in 11..60) { $left = Get-SecondsLeft $began.AddSeconds($s) (1510e6 + ($s - 10) * 5e6) 2000e6 }
    Assert-Equal 48 $left 'a slow start is forgotten'
    $script:Lately = @()
    foreach ($s in 0..20) { $left = Get-SecondsLeft $began.AddSeconds($s) ($s * 60e3) 2060e6 }
    Assert-Equal 'About 10 hours left' (Format-Left $left) 'a slow line is told how long it really takes'
    Assert-Equal 'About 2 hours left|About 119 minutes left|Less than a minute left|' "$(Format-Left 7200)|$(Format-Left 7100)|$(Format-Left 59)|$(Format-Left -1)" 'in words that fit the length'
    $script:Lately = @()
    [void](Get-SecondsLeft $began 0 2000e6); [void](Get-SecondsLeft $began.AddSeconds(20) 0 2000e6); [void](Get-SecondsLeft $began.AddSeconds(20.1) 1e6 2000e6)
    Assert-Equal 190 (Get-SecondsLeft $began.AddSeconds(30) 100e6 2000e6) 'nor is the wait for the first byte'

    $bytes = New-Object byte[] 3000000; (New-Object Random 5).NextBytes($bytes)
    $given = Join-Path $Home1 'given.bin'; [IO.File]::WriteAllBytes($given, $bytes)
    $wanted = @{ file = 'got.bin'; url = 'https://example.org/got.bin'; bytes = $bytes.Length; sha256 = (Get-Hash $given) }
    Assert-Equal 'True' (Test-Whole $given $wanted) 'the right file is known by its hash'

    # Every way to misbehave is a path of its own.
    $door = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback), 0
    $door.Start()
    $here = "http://127.0.0.1:$($door.LocalEndpoint.Port)"
    $asked = [Collections.ArrayList]::Synchronized((New-Object Collections.ArrayList))
    $over = New-Object Threading.ManualResetEvent $false; $callers = [Collections.ArrayList]::Synchronized((New-Object Collections.ArrayList))
    $servers = foreach ($n in 1..8) {
        $server = [PowerShell]::Create()
        [void]$server.AddScript({
            param($door, $bytes, $asked, $over, $callers)
            while ($true) {
                try { $client = $door.AcceptTcpClient() } catch { return }
                [void]$callers.Add($client); $stream = $client.GetStream(); $reader = New-Object IO.StreamReader $stream
                try {
                    $from = 0; $way = ''; $lines = ''
                    while ($line = $reader.ReadLine()) { $lines += "$line|"; if ($line -match '^GET /(\w+)') { $way = $Matches[1] }; if ($line -match 'Range: bytes=(\d+)-') { $from = [int]$Matches[1] } }
                    [void]$asked.Add("$way $from")
                    if ($way -eq 'headers') { [void]$asked.Add($lines) }
                    $body = $bytes
                    if ($way -eq 'last_byte') { $body = [byte[]]$bytes.Clone(); $body[-1] = $body[-1] -bxor 1 }
                    if ($way -in 'whole', 'restarts') { $from = 0 }
                    $head = "HTTP/1.1 200 OK`r`nContent-Length: $($body.Length)`r`nConnection: close`r`n`r`n"
                    if ($from) { $head = "HTTP/1.1 206 Partial Content`r`nContent-Range: bytes $from-$($body.Length - 1)/$($body.Length)`r`nContent-Length: $($body.Length - $from)`r`nConnection: close`r`n`r`n" }
                    if ($way -eq 'gone') { $head = "HTTP/1.1 404 Not Found`r`nContent-Length: 0`r`nConnection: close`r`n`r`n"; $body = New-Object byte[] 0; $from = 0 }
                    if ($way -eq 'page') { $head = "HTTP/1.1 200 OK`r`nConnection: close`r`n`r`n"; $body = [Text.Encoding]::ASCII.GetBytes('<script>location.reload()</script>'); $from = 0 }
                    if ($way -eq 'quota') { $head = "HTTP/1.1 200 OK`r`nConnection: close`r`n`r`n"; $body = [Text.Encoding]::ASCII.GetBytes('{"error": "come back tomorrow"}'); $from = 0 }
                    $raw = [Text.Encoding]::ASCII.GetBytes($head); $stream.Write($raw, 0, $raw.Length)
                    if ($way -eq 'silent') { [void]$over.WaitOne(20000) }
                    elseif ($way -eq 'hushes') { $stream.Write($body, $from, 300000); [void]$over.WaitOne(20000) }
                    elseif ($way -eq 'crawls') { for ($at = $from; $at -lt $body.Length; $at += 2000) { $stream.Write($body, $at, [math]::Min(2000, $body.Length - $at)); [Threading.Thread]::Sleep(50) } }
                    elseif ($way -eq 'thirds') { $stream.Write($body, $from, [math]::Min(1000000, $body.Length - $from)) }
                    elseif ($way -eq 'restarts') { $stream.Write($body, 0, 2900000) }
                    elseif ($way -eq 'resets') { $stream.Write($body, $from, 1000000); $client.Client.LingerState = New-Object Net.Sockets.LingerOption $true, 0; $client.Client.Close() }
                    elseif ($way -eq 'steady') { for ($at = $from; $at -lt $body.Length; $at += 100000) { for ($n = 0; $at -ge 1500000 -and $asked.Count -lt 2 -and $n -lt 400; $n++) { [Threading.Thread]::Sleep(50) }; $stream.Write($body, $at, [math]::Min(100000, $body.Length - $at)); [Threading.Thread]::Sleep(50) } }
                    else { $stream.Write($body, $from, $body.Length - $from) }
                    $stream.Flush()
                } catch { } finally { $client.Close() }
            }
        }).AddArgument($door).AddArgument($bytes).AddArgument($asked).AddArgument($over).AddArgument($callers)
        [void]$server.BeginInvoke(); $server
    }
    function Get-From([string[]]$Ways, $Wanted = $wanted) {
        $script:KnownPlaces = @{}; $asked.Clear(); $script:Notes = @()
        $got = Join-Path $Home1 $Wanted.file
        if (Test-Path $got) { [IO.File]::Delete($got) }
        Get-TroubleOf { Get-Wanted $Wanted ($Ways | ForEach-Object { "$(if ($_ -eq 'good') { $here.Replace('127.0.0.1', 'localhost') } else { $here })/$_/got.bin" }) $Home1 }
    }
    function Set-Note([string]$Text) { $script:Notes += $Text }
    $got = Join-Path $Home1 'got.bin'; $script:Log = Join-Path $Home1 'lines.log'
    $Near.pauses = @(0); $Near.listen = 60; $Near.hush = 60; $Near.trial = 3; $Near.worth = 0.1; $Near.decent = 1000000; $Near.enough = 1000000

    Assert-Equal 'none' (Get-From 'thirds') 'a connection that breaks off twice'
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'the file is whole'
    Assert-Equal 'thirds 0, thirds 1000000, thirds 2000000' ($asked -join ', ') 'each try goes on where the last one ended'

    $Near.listen = 0.5
    Assert-Equal 'none' (Get-From 'crawls', 'good') 'a slow place'
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'its bytes and those of the next one fit together'
    $rests = @(@($asked) -like 'good*' | ForEach-Object { [int]($_ -replace '\D') })
    Assert-Equal 'True' ($rests.Count -gt 0 -and $rests -notcontains 0) 'only the rest came from the other'
    Assert-Equal 1 $script:Notes.Count 'and one line says so'
    Assert-Equal 'none' (Get-From 'silent', 'crawls', 'good') 'a place that says nothing'
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'the file is whole again'
    $Near.listen = 60; $Near.hush = 4
    Assert-Equal 'none' (Get-From 'hushes', 'good') 'a place that falls silent in the middle'
    Assert-Equal 'hushes 0, good 300000' ($asked -join ', ') 'is left while its line is still open'
    $Near.hush = 60

    $Near.listen = 0.3; $Near.trial = 0.5; $Near.decent = 1e9
    Assert-Equal 'none' (Get-From 'steady', 'silent') 'a slow place while no other says a word'
    Assert-Equal 'steady 0, silent *' (($asked -join ', ') -replace '\d+$', '*') 'goes on'
    $Near.listen = 60; $Near.trial = 3; $Near.decent = 1000000
    foreach ($n in 1..5) { Assert-Equal 'none' (Get-From 'resets', 'good') 'a connection that is torn off' }
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'costs nobody the file'
    Assert-Equal 'download_failed' (Get-From 'restarts') 'a place that always begins again and never comes to the end'
    Assert-Equal "$($Near.tries) 2900000" "$($asked.Count) $((Get-Item "$got.part").Length)" 'is an end, and what arrived is kept'
    [IO.File]::Delete("$got.part")

    Assert-Equal 'none' (Get-From 'page', 'gone', 'good') 'a page and a dead end'
    Assert-Equal 'page 0, gone 0, good 0' ($asked -join ', ') 'are asked once each'
    Assert-Equal 'none' (Get-From 'quota', 'good') 'a few words instead of the file'
    Assert-Equal 'quota 0, good 0' ($asked -join ', ') 'never become its beginning'
    Assert-Equal 'none' (Get-From 'last_byte', 'good') 'one wrong byte at the end'
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'is not kept'
    Assert-Equal (Say 'setup.once_more') $script:Notes[0] 'and why it begins again is said'
    $asked.Clear(); [IO.File]::Delete($got)
    [void](Get-Wanted $wanted "$here/last_byte/got.bin", "$($here.Replace('127.0.0.1', 'localhost'))/good/got.bin" $Home1)
    Assert-Equal 'good 0' ($asked -join ', ') 'and who gave it is left alone the next time'
    [IO.File]::WriteAllBytes("$got.part", (New-Object byte[] 1000))
    Assert-Equal 'none' (Get-From 'last_byte', 'good') 'wrong bytes from an earlier time and from a place'
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'are not kept either'
    [IO.File]::WriteAllBytes("$got.part", (New-Object byte[] 1000)); $Near.listen = 0.5
    Assert-Equal 'none' (Get-From 'crawls', 'good') 'wrong bytes nobody can be blamed for'
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'are thrown away'
    Assert-Equal 'good 0' $asked[-1] 'and the whole comes from the fastest'
    $Near.listen = 60
    [IO.File]::WriteAllBytes("$got.part", $bytes[0..999999])
    Assert-Equal 'none' (Get-From 'whole') 'a place that sends the whole again'
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'gives the right file'

    $held = [IO.File]::Open("$got.part", 'OpenOrCreate', 'Write', 'None')
    Assert-Equal 'file_held' (Get-From 'good') 'a part that another program has open is told'
    $held.Dispose()
    Assert-Equal 'none' (Get-From 'good') 'and loaded when it is free'

    [IO.File]::WriteAllText($got, 'half of it')
    Assert-Equal 'none' (Get-TroubleOf { Get-Wanted $wanted "$here/good/got.bin" $Home1 }) 'a wrong file that has its name already'
    Assert-Equal $wanted.sha256 (Get-Hash $got) 'makes room'
    [IO.File]::WriteAllText($got, 'half of it'); $held = [IO.File]::OpenRead($got); $script:State.trouble = $null
    try { [void](Get-Wanted $wanted "$here/good/got.bin" $Home1) } catch { }
    Assert-Equal (Say 'setup.trouble.file_held' @{ file = 'got.bin'; folder = $Home1 }) $script:State.trouble.say 'and is named itself when another program has it open'
    $held.Dispose(); [IO.File]::Delete($got); [IO.File]::Delete("$got.part")

    $saving = ${function:Save-Blocks}
    function Save-Blocks { throw (New-Object IO.IOException 'There is not enough space on the disk.', -2147024784) }
    $Log = Join-Path $Home1 'no such folder\install.log'; $script:State.trouble = $null
    try { [void](Get-Wanted $wanted "$here/good/got.bin" $Home1) } catch { }
    Assert-Equal 'drive_full' $script:State.trouble.code 'a full drive is told, also when the log finds no room on it either'
    $Log = ''; Set-Item function:Save-Blocks $saving

    Assert-Equal 'download_damaged' (Get-From 'last_byte', 'last_byte') 'a file that is not the pinned one'
    Assert-Equal 'False False' "$(Test-Path $got) $(Test-Path "$got.part")" 'is not kept'
    $Near.crawl_for = 1; $Near.crawl = 1000000
    Assert-Equal 'download_failed' (Get-From 'crawls', 'gone') 'a place that only crawls is an end, not a wait for ever'
    Assert-Equal 'True' ((Get-Item "$got.part").Length -gt 0) 'and what arrived is kept'
    $script:State.trouble = $null
    try { Stop-With 'download_failed' @{ file = 'got.bin'; folder = 'C:\there'; address = 'https://example.org/got.bin' } } catch { }
    foreach ($part in 'got.bin', 'C:\there', 'https://example.org/got.bin') { Assert-Equal 'True' ($script:State.trouble.say.Contains($part)) "the sentence names $part" }
    $script:State.trouble = $null
    [IO.File]::Delete("$got.part")
    [void](Get-From 'headers')
    Assert-Equal 'User-Agent: Mozilla/5.0 (file downloader), Connection: Close' (("$($asked[1])".Split('|') -notmatch '^(GET /headers/got.bin HTTP/1.1|Host: .*|)$') -join ', ') 'nobody is told who asks'

    Assert-Equal 'https://a, https://b, https://c' ((Get-Places ([pscustomobject]@{ url = 'https://b'; also = @('https://c', 'https://a') }) 'https://a') -join ', ') 'an address that was given comes first'
    Assert-Equal 'https://b' ((Get-Places ([pscustomobject]@{ url = 'https://b' })) -join ', ') 'one place is enough'
    $Beside = Join-Path $Home1 'beside'; [void][IO.Directory]::CreateDirectory($Beside)
    [IO.File]::WriteAllBytes("$Beside\wrong.bin", (New-Object byte[] $bytes.Length)); [IO.File]::WriteAllBytes("$Beside\got [1] (1).bin", $bytes)
    $held = [IO.File]::Open("$Beside\arriving.xltd", 'Create', 'Write', 'Read'); $held.SetLength($bytes.Length)
    Assert-Equal "$Beside\got [1] (1).bin" (Find-Loaded $wanted '') 'a file the person loaded is known under any name, and one that another program still writes is passed over'
    $held.Dispose()

    foreach ($zip in @{ pack = 'zips\github\agent-genops-main\underlight'; install = 'zips\github\agent-genops-main\underlight\setup\windows'; lies = 'zips\github', 'zips\github\agent-genops-main', 'zips\github\agent-genops-main\underlight\setup\windows' }, @{ pack = 'zips\other\Sketchiii\underlight-sketchiii'; install = 'zips\other\Sketchiii'; lies = 'zips\other', 'zips\other\Sketchiii' }) {
        $its = Join-Path $Home1 $zip.pack; $scripts = "$its\setup\windows"; [void][IO.Directory]::CreateDirectory($scripts)
        foreach ($place in $scripts, "$Home1\$($zip.install)") { [IO.File]::WriteAllText("$place\Install.bat", '') }
        $Beside = Get-InstallFolder $scripts $its; $Nearby = @(Get-Nearby $scripts $its)
        Assert-Equal "$Home1\$($zip.install)" $Beside "whoever has to bring a file is sent to Install in $($zip.install)"
        foreach ($place in $zip.lies) {
            $lies = "$Home1\$place\loaded.7z"; [IO.File]::WriteAllBytes($lies, $bytes)
            Assert-Equal $lies (Find-Loaded $wanted '') "a file that lies in $place is taken"
            [IO.File]::WriteAllBytes($lies, (New-Object byte[] $bytes.Length))
            Assert-Equal '' (Find-Loaded $wanted '') 'and only the right one'
            [IO.File]::Delete($lies)
        }
    }
    $Beside = Join-Path $Home1 'beside'; $Nearby = @()

    $ran = @(); [void][IO.Directory]::CreateDirectory((Join-Path $Home1 $Engine.folder))
    function Invoke-Watched([string]$Program) { $script:ran += $Program; [int]($Program -like '*tar.exe') }
    $Engine.unpacker = [pscustomobject]@{ file = '7zr.exe'; url = "$here/gone/got.bin"; bytes = $wanted.bytes; sha256 = $wanted.sha256 }; $Engine.files = 0
    Assert-Equal 'none' (Get-TroubleOf { Expand-Archive7z "$Home1\x.7z" $Home1 $Engine }) 'an unpacker the person laid beside Install'
    Assert-Equal "$Beside\got [1] (1).bin" $ran[-1] 'is used'

} finally {
    # PowerShell does not end before its servers do, and one that writes to a caller who no longer listens never does.
    if ($door) { $door.Stop(); [void]$over.Set(); foreach ($client in @($callers)) { $client.Close() } }
    [IO.Directory]::Delete($Home1, $true)
}
exit $Failed
