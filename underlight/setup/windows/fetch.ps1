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
$KnownPlaces = @{}
[Net.ServicePointManager]::DefaultConnectionLimit = 32

function Get-Places($Wanted, [string]$First) {
    @($First) + @($Wanted.own) + @($Wanted.url) + @($Wanted.also) | Where-Object { $_ } | Select-Object -Unique
}

function Open-Line([string]$Url, [long]$From, [bool]$Direct) {
    $now = [DateTime]::Now
    $line = @{ url = $Url; host = ([Uri]$Url).Authority; from = $From; at = $From; got = [long]0; heard = $now; came = New-Object Collections.ArrayList; blocks = New-Object Collections.Queue; waits = [long]0; stream = $null; answer = $null; piece = New-Object byte[] 1048576; end = ''; useless = $false; task = $null }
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
            $Line.stream = $Line.answer.GetResponseStream()
        } else {
            $count = [math]::Min([long]$Line.task.Result, $Bytes - $Line.from - $Line.got)
            if ($count -le 0) { $Line.end = "the connection ended at $($Line.from + $Line.got) of $Bytes bytes"; return }
            if (-not $Line.from -and -not $Line.got -and $Line.piece[0] -eq 60) { $Line.end = 'answers with a web page'; $Line.useless = $true; return }
            if (-not $Line.got) { [void]$Line.came.Add(@{ at = $Line.heard; got = [long]0 }) }
            $Line.got += $count; $Line.waits += $count
            [void]$Line.came.Add(@{ at = $Line.heard; got = $Line.got })
            $Line.blocks.Enqueue(@{ bytes = $Line.piece; count = [int]$count })
            if ($Line.from + $Line.got -ge $Bytes) { $Line.end = 'over'; return }
            $Line.piece = New-Object byte[] 1048576
        }
        $Line.task = $Line.stream.ReadAsync($Line.piece, 0, $Line.piece.Length)
    }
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

function Use-Line($Load, $Line) {
    $now = [DateTime]::Now
    $Load.line = $Line; $Load.watch = $now.AddSeconds($Near.listen); $Load.mark = @{ at = $now; got = $Line.got }
    if ($Load.last -and $Load.last -ne $Line.host) { Write-Log "the rest comes from $($Line.host)"; Set-Note (Say 'setup.nearer' @{ place = $Line.host }) }
    $Load.last = $Line.host
}

function Stop-Trial($Load) {
    foreach ($rival in $Load.rivals) { Close-Line $rival }
    $Load.rivals = @()
    $next = [DateTime]::Now.AddSeconds($Load.again)
    if ($next -gt $Load.watch) { $Load.watch = $next }
    $Load.again *= 2
}

function Switch-Line($Load, $Best) {
    if ($Load.line) { $KnownPlaces[$Load.line.host] = -1; Close-Line $Load.line }
    $KnownPlaces[$Best.host] = 1
    $Load.rivals = @($Load.rivals | Where-Object { $_ -ne $Best })
    Use-Line $Load $Best
    Stop-Trial $Load
}

function Add-Failure($Load, $Line) {
    Write-Log "$($Line.host) stopped at $($Load.done) bytes: $($Line.end)"
    Close-Line $Line
    $KnownPlaces[$Line.host] = -1
    if ($Line.useless) { $Load.out[$Line.url] = $true }
    elseif ($Line.got -gt 8388608) { $Load.failed[$Line.url] = 1 }
    else { $Load.failed[$Line.url] = [int]$Load.failed[$Line.url] + 1 }
}

function Find-Line($Load, [long]$Bytes) {
    $ready = @($Load.rivals | Where-Object { $_.got } | Sort-Object { Get-LineLeft $_ $Bytes })
    if ($ready) { Switch-Line $Load $ready[0]; return $true }
    if ($Load.rivals) { Start-Sleep -Milliseconds 50; return $true }
    $next = @(Get-Others $Load | Sort-Object { [int]$Load.failed[$_] * 100 + [array]::IndexOf($Load.places, $_) })
    if (-not $next) { return $false }
    $failed = [int]$Load.failed[$next[0]]
    if ($failed) { Start-Sleep -Seconds $Near.pauses[[math]::Min($failed, $Near.pauses.Count) - 1] }
    # A second try goes without the proxy that Windows knows: it may be the one that is dead.
    Use-Line $Load (Open-Line $next[0] $Load.done ($failed % 2 -eq 1))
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
        $others = @(Get-Others $Load)
        if ($others -and $speed -lt $Near.decent -and $Bytes - $Load.done -gt $Near.worth * $speed) {
            $Load.rivals = @(foreach ($url in $others) { Open-Line $url $Load.done $false })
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
function Receive-File([string[]]$Places, [string]$Part, [long]$Bytes) {
    $file = [IO.File]::Open($Part, 'OpenOrCreate', 'Write', 'Read')
    $load = @{ places = $Places; done = [long]0; older = $false; givers = @(); out = @{}; failed = @{}; line = $null; rivals = @(); last = ''; watch = [DateTime]::Now; until = [DateTime]::Now; again = $Near.again; mark = $null; full = $false }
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
        if ($load.line) { $KnownPlaces[$load.line.host] = 1 }
        $load.full = $true
        $load
    } finally {
        foreach ($line in @($load.rivals) + @($load.line)) { if ($line) { Close-Line $line } }
        $file.Dispose()
    }
}

# A scanner may hold a new file for a moment.
function Move-Part([string]$Part, [string]$Whole) {
    foreach ($pause in 0.2, 0.5, 1, 2, 4) { try { [IO.File]::Move($Part, $Whole); return } catch { Start-Sleep -Milliseconds (1000 * $pause) } }
    try { [IO.File]::Move($Part, $Whole) } catch { Write-Log "$_"; Stop-With 'file_held' @{ file = (Split-Path $Part -Leaf); folder = (Split-Path $Part) } }
}

function Get-Wanted($Wanted, [string[]]$Places, [string]$Folder) {
    $whole = Join-Path $Folder $Wanted.file
    $part = "$whole.part"
    if (Test-Whole $whole $Wanted) { return $whole }
    $left = @($Places | Sort-Object { -[int]$KnownPlaces[([Uri]$_).Authority] * 100 + [array]::IndexOf($Places, $_) })
    $alone = $false; $damaged = $false
    while ($left) {
        $asked = $left; if ($alone) { $asked = $left[0] }
        try { $load = Receive-File $asked $part $Wanted.bytes } catch {
            $why = $_.Exception.GetBaseException()
            Write-Log $why.Message
            if ($why.HResult -in -2147024784, -2147024857) { Stop-With 'folder_full' @{ free = (Format-Size (Get-FreeBytes $Folder)); needs = "$($script:Engine.free_gb) GB" } }
            if ($why.HResult -in -2147024864, -2147024891) { Stop-With 'file_held' @{ file = "$($Wanted.file).part"; folder = $Folder } }
            throw
        }
        if (-not $load.full) {
            if (-not $alone) { break }
            $left = @($left | Select-Object -Skip 1)
            if ($left) { [IO.File]::Delete($part) }
            continue
        }
        Start-Step 'check'
        if (Test-Whole $part $Wanted -Tell) { Move-Part $part $whole; return $whole }
        Write-Log "not the right file, thrown away; it came from $($load.givers -join ', ')"
        [IO.File]::Delete($part)
        $damaged = $true
        if ($alone -or (-not $load.older -and $load.givers.Count -eq 1)) { $left = @($left | Where-Object { $_ -ne $load.givers[-1] }) }
        else {
            # Nobody knows whose bytes were wrong. From here on one place gives the whole file.
            $alone = $true
            $left = @($left | Where-Object { -not $load.out[$_] } | Sort-Object { $_ -ne $load.givers[-1] })
        }
        Start-Step 'fetch'
    }
    $code = 'download_failed'; if ($damaged) { $code = 'download_damaged' }
    Stop-With $code @{ file = $Wanted.file; folder = $script:Beside; address = $Wanted.url } $Wanted.url
}

# A browser may have named it "... (1).7z". Its size and its fingerprint say what it is.
function Find-Loaded($Wanted, [string]$Given) {
    $downloads = [Environment]::ExpandEnvironmentVariables("$((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders' -ErrorAction SilentlyContinue).'{374DE290-123F-4565-9164-39C4925E467B}')")
    if (-not $downloads) { $downloads = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'Downloads' }
    $found = @(if ($Given -and $Given -notmatch '^https?:') { Get-Item -LiteralPath $Given -ErrorAction SilentlyContinue }) + @(foreach ($folder in $script:Beside, $downloads) { Get-ChildItem -LiteralPath $folder -File -ErrorAction SilentlyContinue })
    foreach ($file in $found | Where-Object { $_.Length -eq $Wanted.bytes }) { if (Test-Whole $file.FullName $Wanted -Tell) { return $file.FullName } }
}
