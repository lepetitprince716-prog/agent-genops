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

function Receive-Rest([string]$Url, [string]$Part, [long]$Bytes, [bool]$Direct) {
    # Windows' own settings, a proxy among them, count here. curl.exe would not know them.
    $file = [IO.File]::Open($Part, 'OpenOrCreate', 'Write', 'Read')
    $answer = $null
    try {
        if ($file.Length -gt $Bytes) { $file.SetLength(0) }
        if ($file.Length -eq $Bytes) { return }
        $ask = [Net.HttpWebRequest][Net.WebRequest]::Create($Url)
        $ask.Timeout = 30000; $ask.ReadWriteTimeout = 30000; $ask.UserAgent = 'Underlight-Setup'; $ask.KeepAlive = $false
        if ($Direct) { $ask.Proxy = $null } elseif ($ask.Proxy) { $ask.Proxy.Credentials = [Net.CredentialCache]::DefaultCredentials }
        if ($file.Length) { $ask.AddRange([long]$file.Length) }
        $answer = $ask.GetResponse()
        if ([int]$answer.StatusCode -ne 206) { $file.SetLength(0) }
        if ($answer.ContentLength -ge 0 -and $file.Length + $answer.ContentLength -ne $Bytes) { throw 'this is not the file we asked for' }
        $file.Position = $file.Length
        $from = $answer.GetResponseStream()
        $piece = New-Object byte[] 1048576
        while (($count = $from.Read($piece, 0, $piece.Length)) -gt 0) {
            $file.Write($piece, 0, $count)
            Set-Share $file.Length $Bytes
        }
        if ($file.Length -lt $Bytes) { throw "the connection ended at $($file.Length) of $Bytes bytes" }
    } finally { $file.Dispose(); if ($answer) { $answer.Close() } }
}

function Get-Wanted($Wanted, [string]$From, [string]$Folder) {
    $whole = Join-Path $Folder $Wanted.file
    $part = "$whole.part"
    if (Test-Whole $whole $Wanted) { return $whole }
    $damaged = 0; $still = 0; $direct = $false
    if (Test-Path -LiteralPath $part) { $script:StepFrom = (Get-Item -LiteralPath $part).Length }
    while ($true) {
        $before = 0
        if (Test-Path -LiteralPath $part) { $before = (Get-Item -LiteralPath $part).Length }
        try {
            Receive-Rest $From $part $Wanted.bytes $direct
            Start-Step 'check'
            if (Test-Whole $part $Wanted -Tell) { [IO.File]::Move($part, $whole); return $whole }
            Write-Log 'the file arrived damaged, starting over'
            [IO.File]::Delete($part)
            $damaged++
            if ($damaged -gt 1) { Stop-With 'download_damaged' @{ file = $Wanted.file } $Wanted.url }
            Start-Step 'fetch'
        } catch {
            if ($script:State.trouble) { throw }
            $detail = $_.Exception.GetBaseException().Message
            $now = 0
            if (Test-Path -LiteralPath $part) { $now = (Get-Item -LiteralPath $part).Length }
            Write-Log "stopped at $now bytes: $detail"
            if ([Runtime.InteropServices.Marshal]::GetHRForException($_.Exception.GetBaseException()) -eq -2147024784) { Stop-With 'folder_full' @{ free = '0 MB'; needs = "$($script:Engine.free_gb) GB" } }
            if ($now -gt $before) { $still = 0 } else { $still++; $direct = -not $direct }
            if ($still -ge 7) { Stop-With 'download_failed' @{ file = $Wanted.file; folder = $script:Beside } $Wanted.url }
            Start-Sleep -Seconds ([math]::Min([math]::Pow(2, $still), 20))
        }
    }
}
