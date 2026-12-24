# What an AI reads in its terminal. The person's sentences come from texts/, what only the AI needs is English.

$Kinds = @{ drawn = 'drawings'; photo = 'photographs' }

function Get-Quoted([string]$Path) { '"' + $Path.TrimEnd('\') + $(if ($Path -match '^[A-Za-z]:\\?$') { '\.' }) + '"' }

function Get-Line([string]$Words) {
    "powershell -NoProfile -ExecutionPolicy Bypass -File $(Get-Quoted (Join-Path $PSScriptRoot 'underlight.ps1')) $Words $script:HandedOn".TrimEnd() + " -Language $script:Language"
}

function Get-NewLine([string]$Folder) { Get-Line "-New $(Get-Quoted $Folder) -Start -Background" }

# PowerShell needs the & before quotation marks, and cmd cannot read it. Most folders need neither.
function Get-DeskLine($Done, [string]$Words) {
    $python = $Done.python; $cli = Join-Path $Done.pack 'cli.py'
    if ("$python$cli" -match '[^\w\\:.-]') { "& `"$python`" -s `"$cli`" $Words" } else { "$python -s $cli $Words" }
}

# Paths mean nothing to most people, so the question names none but the new one. The others wait below the lines.
function Write-Found($Found) {
    $ways = @()
    if ($Found.trouble) { Write-Host "$($Found.trouble.say) $($Found.trouble.link)" } else {
        $size = Say 'setup.new.size' @{ fetch = $Found.fetch; disk = $Found.disk; free = $Found.free }
        if ($Found.here) { $size = Say 'setup.new.going_on' @{ here = $Found.here; fetch = $Found.fetch } }
        $ways += @{ say = "$(Say 'setup.new'): $($Found.folder)`n   $size`n   $(Say 'setup.time')"; lines = @(Get-NewLine $Found.folder) }
    }
    foreach ($has in $true, $false) {
        $these = @($Found.comfyui | Where-Object { [bool]$_.has_underlight -eq $has })
        $what = 'setup.into', 'setup.into.what'; if ($has) { $what = 'setup.into.has', 'setup.into.again' }
        if ($these) { $ways += @{ say = "$(Say $what[0])`n   $(Say $what[1])$(if (-not $has) { ' ' + (Say 'setup.whose') })"; lines = @($these | ForEach-Object { Get-Line "-Into $(Get-Quoted $_.folder)" }) } }
    }
    $old = ''; if ($Found.old) { $old = "`n$(@($Found.old).Count) more ComfyUI here, too old for Underlight until updated to 0.46 or newer." }
    if (-not $ways) { if ($old) { Write-Host $old }; return }
    Write-Host "`nNothing is installed yet. ASK THE PERSON THIS, all of it with the sizes, and wait for the answer:`n`n$(Say 'setup.where')"
    foreach ($n in 0..($ways.Count - 1)) { Write-Host "$([char](65 + $n)). $($ways[$n].say)" }
    $all = @{}; foreach ($kind in 'drawn', 'photo') { $bytes = $Engine.first_models.$kind.bytes; $all[$kind] = Format-Size $bytes; $all["all_$kind"] = Format-Size ($bytes + $Engine.unpacked_bytes) }
    Write-Host (Say 'setup.kind' $all)
    if (-not $Found.trouble) { Write-Host "`nA is right for whoever does not know. If they name another folder, put that one into its line." }
    Write-Host "`nONLY AFTER THE ANSWER run its line:"
    foreach ($n in 0..($ways.Count - 1)) {
        $lines = $ways[$n].lines
        if ($lines.Count -gt 1) { Write-Host "$([char](65 + $n)). Only now ask which of these folders:" } else { Write-Host "$([char](65 + $n)). $lines"; continue }
        foreach ($line in $lines) { Write-Host "   $line" }
    }
    if ($old) { Write-Host $old }
}

function Write-Done($Done) {
    Write-Host "`n$($Done.then)"
    if (-not $Done.address) { return }
    Write-Host "$($Done.address)`n$($Done.opened)"
    Write-Host "`nNEXT, the model for what the person chose. They are asked again on that page:"
    foreach ($kind in 'drawn', 'photo') { Write-Host "$($Kinds[$kind]): $(Get-DeskLine $Done "get_ready --model $($Engine.first_models.$kind.id)")" }
}

function Write-Trouble($Trouble) {
    Write-Host "`n$($Trouble.say)"
    if ($Trouble.link) { Write-Host "$($Trouble.link_says): $($Trouble.link)" }
}
