[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

function Get-Hash([string]$Path, [switch]$Tell) {
    $sha = New-Object Security.Cryptography.SHA256CryptoServiceProvider
    $file = [IO.File]::OpenRead($Path)
    try {
        $piece = New-Object byte[] 8388608
        while (($count = $file.Read($piece, 0, $piece.Length)) -gt 0) {
            [void]$sha.TransformBlock($piece, 0, $count, $null, 0)
            if ($Tell) { Set-Share $file.Position $file.Length }
        }
        [void]$sha.TransformFinalBlock($piece, 0, 0)
        ([BitConverter]::ToString($sha.Hash) -replace '-').ToLower()
    } finally { $file.Dispose(); $sha.Dispose() }
}

function Test-Whole([string]$Path, $Wanted, [switch]$Tell) {
    (Test-Path -LiteralPath $Path) -and (Get-Item -LiteralPath $Path).Length -eq $Wanted.bytes -and (Get-Hash $Path -Tell:$Tell) -eq $Wanted.sha256
}

# One file from the nearest place that has it, by the rules of hub/nearest.py and with its numbers.
$Near = Read-Json (Join-Path $PSScriptRoot '..\..\hub\nearest.json')
# PowerShell reads 1.5 as a Decimal, which cannot be multiplied with the endless time of a silent place.
$Near.better = [double]$Near.better
$Lied = -2
$KnownPlaces = @{}
[Net.ServicePointManager]::DefaultConnectionLimit = 32

function Get-Places($Wanted, [string]$First) {
    @($First) + @($Wanted.url) + @($Wanted.also) | Where-Object { $_ } | Select-Object -Unique
}

function Open-Line([string]$Url, [long]$From, [bool]$Direct) {
    $now = [DateTime]::Now
    $line = @{ url = $Url; host = ([Uri]$Url).Authority; from = $From; at = $From; got = [long]0; heard = $now; came = New-Object Collections.ArrayList; blocks = New-Object Collections.Queue; waits = [long]0; early = 0; filled = 0; stream = $null; answer = $null; piece = New-Object byte[] 1048576; end = ''; useless = $false; task = $null }
    try {
        # Windows' own settings, a proxy among them, count here. curl.exe would not know them.
        $line.ask = [Net.HttpWebRequest][Net.WebRequest]::Create($Url)
        $line.ask.UserAgent = 'Mozilla/5.0 (file downloader)'; $line.ask.KeepAlive = $false; $line.ask.MaximumAutomaticRedirections = 10
        if ($Direct) { $line.ask.Proxy = $null } elseif ($line.ask.Proxy) { $line.ask.Proxy.Credentials = [Net.CredentialCache]::DefaultCredentials }
        if ($From) { $line.ask.AddRange($From) }
        $line.task = $line.ask.GetResponseAsync()
    } catch { $line.end = $_.Exception.GetBaseException().Message }
    $line
}

# How a host did lately: 1 well, -1 badly, $Lied when it gave wrong bytes.
function Set-Known([string]$At, [int]$Good) {
    if ($Good -lt 0) { $Good = [math]::Min($Good, [int]$KnownPlaces[$At]) }
    $KnownPlaces[$At] = $Good
}

function Test-Lied([string]$Url) { [int]$KnownPlaces[([Uri]$Url).Authority] -eq $Lied }

function Close-Line($Line) {
    if ($Line.ask) { try { $Line.ask.Abort() } catch { } }
    if ($Line.answer) { try { $Line.answer.Close() } catch { } }
}

function Get-WhyUseless($Line, [long]$Bytes) {
    $answer = $Line.answer
    $told = $answer.ContentLength
    if ([int]$answer.StatusCode -eq 206) {
        $range = "$($answer.Headers['Content-Range'])"
        if ($range -notmatch "^bytes $($Line.from)-\d+/(\d+)$") { return 'goes on at another place than asked' }
        $told = [long]$Matches[1]
    } else { $Line.from = $Line.at = [long]0 }
    if ($told -ge 0 -and $told -ne $Bytes) { return "offers $told bytes instead of $Bytes" }
    if ("$($answer.ContentType)" -match '^text/html') { return 'answers with a web page' }
    # An answer that does not say its length may be a few words instead of the file. They are held back until there are more.
    if ($told -lt 0 -and -not $Line.from) { $Line.early = [math]::Min(16384, $Bytes) }
}

# Takes in what has arrived, without waiting.
function Step-Line($Line, [long]$Bytes) {
    while (-not $Line.end -and $Line.waits -lt $Near.enough) {
        if (-not $Line.task.IsCompleted) {
            if (([DateTime]::Now - $Line.heard).TotalSeconds -gt $Near.silence) { $Line.end = 'silent' }
            return
        }
        if ($Line.task.IsFaulted -or $Line.task.IsCanceled) {
            $why = $Line.task.Exception.GetBaseException()
            $Line.end = $why.Message
            $code = 0
            if ($why -is [Net.WebException] -and $why.Response) { $code = [int]$why.Response.StatusCode; $why.Response.Close() }
            $Line.useless = $code -ge 300 -and $code -lt 500 -and $code -notin 407, 408, 425, 429
            return
        }
        $Line.heard = [DateTime]::Now
        if (-not $Line.answer) {
            $Line.answer = $Line.task.Result
            $why = Get-WhyUseless $Line $Bytes
            if ($why) { $Line.end = $why; $Line.useless = $true; return }
            try { $Line.stream = $Line.answer.GetResponseStream() } catch { $Line.end = $_.Exception.GetBaseException().Message; return }
        } else {
            if ($Line.task.Result -le 0) { $Line.end = "the connection ended at $($Line.from + $Line.got) of $Bytes bytes"; return }
            $Line.filled += $Line.task.Result
            if (-not $Line.from -and -not $Line.got -and [Text.Encoding]::GetEncoding(28591).GetString($Line.piece, 0, [math]::Min($Line.filled, 99)) -match '^[\xEF\xBB\xBF\s]*<') { $Line.end = 'answers with a web page'; $Line.useless = $true; return }
            if ($Line.filled -lt $Line.early) { Read-On $Line; continue }
            $count = [math]::Min([long]$Line.filled, $Bytes - $Line.from - $Line.got)
            $Line.early = 0; $Line.filled = 0
            if (-not $Line.got) { [void]$Line.came.Add(@{ at = $Line.heard; got = [long]0 }) }
            $Line.got += $count; $Line.waits += $count
            [void]$Line.came.Add(@{ at = $Line.heard; got = $Line.got })
            $Line.blocks.Enqueue(@{ bytes = $Line.piece; count = [int]$count })
            if ($Line.from + $Line.got -ge $Bytes) { $Line.end = 'over'; return }
            $Line.piece = New-Object byte[] 1048576
        }
        Read-On $Line
    }
}

# A connection that was torn off already says so here and not in the task.
function Read-On($Line) {
    try { $Line.task = $Line.stream.ReadAsync($Line.piece, $Line.filled, $Line.piece.Length - $Line.filled) } catch { $Line.end = $_.Exception.GetBaseException().Message }
}

# Over the last three seconds.
function Get-Speed($Line) {
    if (-not $Line.came.Count) { return 0 }
    $now = [DateTime]::Now
    while ($Line.came.Count -gt 1 -and ($now - $Line.came[1].at).TotalSeconds -ge 3) { $Line.came.RemoveAt(0) }
    ($Line.got - $Line.came[0].got) / [math]::Max(0.5, [math]::Min(3, ($now - $Line.came[0].at).TotalSeconds))
}

function Get-LineLeft($Line, [long]$Bytes) {
    $left = $Bytes - $Line.from - $Line.got
    if ($left -le 0) { return 0 }
    $speed = Get-Speed $Line
    if ($speed) { $left / $speed } else { [double]::PositiveInfinity }
}

function Get-Others($Load) {
    $busy = @($Load.rivals | ForEach-Object { $_.url }); if ($Load.line) { $busy += $Load.line.url }
    @($Load.places | Where-Object { $_ -notin $busy -and -not $Load.out[$_] -and [int]$Load.failed[$_] -lt $Near.tries })
}

# When no place may go on with the bytes of another, each begins at nothing.
function Get-Start($Load, [string]$Url) { if (-not $Load.apart -or "$($Load.givers)" -eq $Url) { $Load.done } else { 0 } }

function Use-Line($Load, $Line) {
    $now = [DateTime]::Now
    $Load.line = $Line; $Load.watch = $now.AddSeconds($Near.listen); $Load.mark = @{ at = $now; got = $Line.got }
    if ($Load.apart -and "$($Load.givers)" -ne $Line.url) { $Load.file.SetLength(0); $Load.done = [long]0; $Load.givers = @() }
    elseif ($Load.last -and $Load.last -ne $Line.host) { Write-Log "the rest comes from $($Line.host)"; Set-Note (Say 'setup.nearer' @{ place = $Line.host }) }
    $Load.last = $Line.host; $Load.had = $Load.done
}

function Stop-Trial($Load) {
    foreach ($rival in $Load.rivals) { Close-Line $rival }
    $Load.rivals = @()
    $next = [DateTime]::Now.AddSeconds($Load.again)
    if ($next -gt $Load.watch) { $Load.watch = $next }
    $Load.again *= 2
}

function Switch-Line($Load, $Best) {
    if ($Load.line) { Set-Known $Load.line.host -1; Close-Line $Load.line }
    $Load.rivals = @($Load.rivals | Where-Object { $_ -ne $Best })
    Use-Line $Load $Best
    Stop-Trial $Load
}

function Add-Failure($Load, $Line) {
    Write-Log "$($Line.host) stopped at $($Load.done) bytes: $($Line.end)"
    Close-Line $Line
    Set-Known $Line.host -1
    if ($Line.useless) { $Load.out[$Line.url] = $true }
    # Only what the file gained counts: a place may begin at nothing every time.
    elseif ($Line -eq $Load.line -and $Load.done - $Load.had -gt $Near.enough) { $Load.failed[$Line.url] = 1 }
    else { $Load.failed[$Line.url] = [int]$Load.failed[$Line.url] + 1 }
}

function Find-Line($Load, [long]$Bytes) {
    $ready = @($Load.rivals | Where-Object { $_.got } | Sort-Object { Get-LineLeft $_ $Bytes })
    if ($ready) { Switch-Line $Load $ready[0]; return $true }
    if ($Load.rivals) { Start-Sleep -Milliseconds 50; return $true }
    $next = @(Get-Others $Load | Sort-Object { Test-Lied $_ }, { $Load.apart -and $Load.done -and "$($Load.givers)" -ne $_ }, { [int]$Load.failed[$_] }, { [array]::IndexOf($Load.places, $_) })
    if (-not $next) { return $false }
    $failed = [int]$Load.failed[$next[0]]
    if ($failed) { Start-Sleep -Seconds $Near.pauses[[math]::Min($failed, $Near.pauses.Count) - 1] }
    # A second try goes without the proxy that Windows knows: it may be the one that is dead.
    Use-Line $Load (Open-Line $next[0] (Get-Start $Load $next[0]) ($failed % 2 -eq 1))
    $true
}

function Save-Blocks($Load, $File) {
    $line = $Load.line
    while ($line.blocks.Count) {
        $block = $line.blocks.Dequeue()
        $line.waits -= $block.count
        $past = [int][math]::Min($block.count, [math]::Max(0, $Load.done - $line.at))
        $line.at += $block.count
        if ($past -ge $block.count) { continue }
        $File.Position = $Load.done
        $File.Write($block.bytes, $past, $block.count - $past)
        $Load.done += $block.count - $past
        if ($line.url -notin $Load.givers) { $Load.givers += $line.url }
    }
}

# While the line is slow, all others are heard for a moment, and the rest comes from the one that would be done first.
function Compare-Lines($Load, [long]$Bytes) {
    $now = [DateTime]::Now; $line = $Load.line
    if (-not $Load.rivals) {
        if ($now -lt $Load.watch -and ($now - $line.heard).TotalSeconds -lt $Near.hush) { return }
        $speed = Get-Speed $line
        $others = @(Get-Others $Load | Where-Object { -not (Test-Lied $_) })
        if ($others -and $speed -lt $Near.decent -and $Bytes - $Load.done -gt $Near.worth * $speed) {
            $Load.rivals = @(foreach ($url in $others) { Open-Line $url (Get-Start $Load $url) $false })
            $Load.until = $now.AddSeconds($Near.trial)
        } else { $Load.watch = $now.AddSeconds(1) }
        return
    }
    if ($Load.rivals -and $now -lt $Load.until -and -not @($Load.rivals | Where-Object { $_.got -ge $Near.enough -or $_.end -eq 'over' })) { return }
    $best = @($Load.rivals | Sort-Object { Get-LineLeft $_ $Bytes })[0]
    if ($best -and (Get-LineLeft $best $Bytes) * $Near.better -lt (Get-LineLeft $line $Bytes)) { Switch-Line $Load $best } else { Stop-Trial $Load }
}

function Test-Crawl($Load, [long]$Bytes) {
    $seconds = ([DateTime]::Now - $Load.mark.at).TotalSeconds
    if ($seconds -lt $Near.crawl_for) { return }
    $came = $Load.line.got - $Load.mark.got
    $Load.mark = @{ at = [DateTime]::Now; got = $Load.line.got }
    if ($came -lt $seconds * [math]::Max($Near.crawl, ($Bytes - $Load.done) / $Near.longest)) { $Load.line.end = 'too slow' }
}

# Fills the part. The answer says whose bytes are in it, and whether it is full.
function Receive-File([string[]]$Places, [string]$Part, [long]$Bytes, [bool]$Apart) {
    $file = [IO.File]::Open($Part, 'OpenOrCreate', 'Write', 'Read')
    $load = @{ places = $Places; apart = $Apart; file = $file; had = [long]0; done = [long]0; older = $false; givers = @(); out = @{}; failed = @{}; line = $null; rivals = @(); last = ''; watch = [DateTime]::Now; until = [DateTime]::Now; again = $Near.again; mark = $null; full = $false }
    try {
        if ($file.Length -gt $Bytes) { $file.SetLength(0) }
        $load.done = $file.Length; $load.older = $file.Length -gt 0
        while ($load.done -lt $Bytes) {
            Set-Share $load.done $Bytes
            foreach ($rival in $load.rivals) { Step-Line $rival $Bytes }
            foreach ($rival in @($load.rivals | Where-Object { $_.end -and -not $_.got })) { Add-Failure $load $rival; $load.rivals = @($load.rivals | Where-Object { $_ -ne $rival }) }
            if (-not $load.line) { if (-not (Find-Line $load $Bytes)) { return $load }; continue }
            $line = $load.line
            if ($line.task -and -not $line.end) { try { [void]$line.task.Wait($(if ($load.rivals) { 20 } else { 250 })) } catch { } }
            Step-Line $line $Bytes
            Save-Blocks $load $file
            if ($load.done -ge $Bytes) { break }
            Test-Crawl $load $Bytes
            if ($line.end) { Add-Failure $load $line; $load.line = $null } else { Compare-Lines $load $Bytes }
        }
        Set-Share $load.done $Bytes
        $load.full = $true
        $load
    } finally {
        foreach ($line in @($load.rivals) + @($load.line)) { if ($line) { Close-Line $line } }
        $file.Dispose()
    }
}

# A scanner may hold a new file for a moment.
function Move-Part([string]$Part, [string]$Whole) {
    foreach ($pause in 0.2, 0.5, 1, 2, 4, 0) {
        # What has the name already was not the right file.
        try { [IO.File]::Delete($Whole); [IO.File]::Move($Part, $Whole); return } catch { $why = "$_"; Start-Sleep -Milliseconds (1000 * $pause) }
    }
    Write-Log $why
    $held = $Part; if (Test-Path -LiteralPath $Whole) { $held = $Whole }
    Stop-With 'file_held' @{ file = (Split-Path $held -Leaf); folder = (Split-Path $held) }
}

function Get-Wanted($Wanted, [string[]]$Places, [string]$Folder) {
    $whole = Join-Path $Folder $Wanted.file
    $part = "$whole.part"
    if (Test-Whole $whole $Wanted) { return $whole }
    Start-Step 'fetch'
    $left = @($Places | Sort-Object { -[int]$KnownPlaces[([Uri]$_).Authority] * 100 + [array]::IndexOf($Places, $_) })
    $apart = $false; $damaged = $false
    while ($left) {
        try { $load = Receive-File $left $part $Wanted.bytes $apart } catch {
            $why = $_.Exception.GetBaseException()
            Write-Log $why.Message
            if ($why.HResult -in -2147024784, -2147024857) {
                $here = 0; if (Test-Path -LiteralPath $part) { $here = (Get-Item -LiteralPath $part).Length }
                Stop-With 'drive_full' @{ needs = (Format-Size ([math]::Max($Wanted.bytes - $here, $script:Engine.free_gb * 1e9 - $here - (Get-FreeBytes $Folder)))) }
            }
            if ($why.HResult -in -2147024864, -2147024891) { Stop-With 'file_held' @{ file = "$($Wanted.file).part"; folder = $Folder } }
            throw
        }
        if (-not $load.full) { break }
        Start-Step 'check'
        if (Test-Whole $part $Wanted -Tell) { if ($load.givers) { $KnownPlaces[([Uri]$load.givers[-1]).Authority] = 1 }; Move-Part $part $whole; return $whole }
        Write-Log "not the right file, thrown away; it came from $($load.givers -join ', ')"
        [IO.File]::Delete($part)
        $damaged = $true
        $left = @($left | Where-Object { -not $load.out[$_] })
        if (-not $load.older -and $load.givers.Count -eq 1) {
            Set-Known ([Uri]$load.givers[0]).Authority $Lied
            $left = @($left | Where-Object { $_ -ne $load.givers[0] })
        } elseif ($load.givers) {
            # Nobody knows whose bytes were wrong. From here on one place gives the whole file, first one that gave none of them.
            $apart = $true
            foreach ($url in $load.givers) { Set-Known ([Uri]$url).Authority -1 }
            $left = @($left | Sort-Object { $_ -in $load.givers }, { [array]::IndexOf($left, $_) })
        }
        Start-Step 'fetch'
        Set-Note (Say 'setup.once_more')
    }
    $code = 'download_failed'; if ($damaged) { $code = 'download_damaged' }
    Stop-With $code @{ file = $Wanted.file; folder = $script:Beside; address = $Wanted.url } $Wanted.url
}

# One zip has Install.bat above the pack, the one of GitHub only among these scripts.
function Get-InstallFolder([string]$Scripts, [string]$Its) {
    $above = Split-Path $Its
    if (Test-Path -LiteralPath (Join-Path $above 'Install.bat')) { $above } else { $Scripts }
}

# Beside Install.bat, or beside the folder that came out of the zip. "Extract all" puts one more around it.
function Get-Nearby([string]$Scripts, [string]$Its) {
    $Scripts
    foreach ($up in 1..3) { $Its = Split-Path $Its; if (-not $Its) { return }; $Its }
}

# A browser may have named it "... (1).7z". Its size and its fingerprint say what it is.
function Find-Loaded($Wanted, [string]$Given) {
    $downloads = [Environment]::ExpandEnvironmentVariables("$((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders' -ErrorAction SilentlyContinue).'{374DE290-123F-4565-9164-39C4925E467B}')")
    if (-not $downloads) { $downloads = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'Downloads' }
    $found = @(if ($Given -and $Given -notmatch '^https?:') { Get-Item -LiteralPath $Given -ErrorAction SilentlyContinue }) + @(foreach ($folder in @($script:Beside) + @($script:Nearby) + $downloads | Where-Object { $_ } | Select-Object -Unique) { Get-ChildItem -LiteralPath $folder -File -ErrorAction SilentlyContinue })
    foreach ($file in $found | Where-Object { $_.Length -eq $Wanted.bytes }) {
        try { if (Test-Whole $file.FullName $Wanted -Tell) { return $file.FullName } } catch { Write-Log "$($file.Name) was passed over: $($_.Exception.GetBaseException().Message)" }
    }
}
