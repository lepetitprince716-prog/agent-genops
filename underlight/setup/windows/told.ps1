# What an AI reads in its terminal. The person's sentences come from texts/, what only the AI needs is English.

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

function Write-Found($Found) {
    $ways = @(); $answer = '-PersonSaid "<their answer>"'
    if ($Found.trouble) { Write-Host "$($Found.trouble.say) $($Found.trouble.link)" } else {
        $size = Say 'setup.new.size' @{ fetch = $Found.fetch; disk = $Found.disk; free = $Found.free }
        if ($Found.here) { $size = Say 'setup.new.going_on' @{ here = $Found.here; fetch = $Found.fetch } }
        $ways += @{ say = "$(Say 'setup.new'): $($Found.folder)`n   $size`n   $(Say 'setup.time')"; line = "$(Get-NewLine $Found.folder) $answer" }
    }
    foreach ($one in $Found.comfyui) {
        $what = 'setup.into', 'setup.into.what'; if ($one.has_underlight) { $what = 'setup.into.has', 'setup.into.again' }
        $ways += @{ say = "$(Say $what[0]): $($one.folder)`n   $(Say $what[1])"; line = "$(Get-Line "-Into $(Get-Quoted $one.folder)") $answer" }
    }
    if ($Found.old) { Write-Host "Too old for Underlight until updated to 0.46 or newer: $($Found.old -join '; ')" }
    if (-not $ways) { return }
    Write-Host "`nNothing is installed yet. ASK THE PERSON THIS, all of it, and wait for the answer:`n`n$(Say 'setup.where')"
    foreach ($n in 0..($ways.Count - 1)) { Write-Host "$([char](65 + $n)). $($ways[$n].say)" }
    if ($Found.comfyui) { Write-Host (Say 'setup.whose') }
    Write-Host (Say 'setup.kind' @{ drawn = (Format-Size $Engine.first_models.drawn.bytes); photo = (Format-Size $Engine.first_models.photo.bytes) })
    Write-Host "`nONLY AFTER THE ANSWER run its line. If they name another folder, put that one in:"
    foreach ($n in 0..($ways.Count - 1)) { Write-Host "$([char](65 + $n)). $($ways[$n].line)" }
}

function Write-Done($Done) {
    Write-Host "`n$($Done.then)"
    if (-not $Done.address) { return }
    Write-Host "$($Done.address)`n$($Done.opened)"
    Write-Host "`nNEXT, the model for what the person chose. They are asked again on that page:"
    foreach ($kind in 'drawn', 'photo') { Write-Host "$(@{ drawn = 'drawings'; photo = 'photographs' }[$kind]): $(Get-DeskLine $Done "get_ready --model $($Engine.first_models.$kind.id)")" }
}

function Write-Trouble($Trouble) {
    Write-Host "`n$($Trouble.say)"
    if ($Trouble.link) { Write-Host "$($Trouble.link_says): $($Trouble.link)" }
}
