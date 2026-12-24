# ASCII only: Windows PowerShell reads scripts in the system's old code page.
$Languages = 'en', 'zh-Hans', 'zh-Hant', 'ja', 'ko'

function Get-PersonsLanguage {
    $listed = (Get-ItemProperty 'HKCU:\Control Panel\International\User Profile' -ErrorAction SilentlyContinue).Languages
    $tag = "$(@($listed)[0])"
    if (-not $tag) { $tag = [Globalization.CultureInfo]::CurrentUICulture.Name }
    Get-NearestLanguage $tag
}

function Get-NearestLanguage([string]$Tag) {
    if ($tag -match '^zh') { if ($tag -match 'Hant|TW|HK|MO') { return 'zh-Hant' } else { return 'zh-Hans' } }
    $short = ($tag -split '[-_]')[0].ToLower()
    if ($Languages -contains $short) { $short } else { 'en' }
}

function Read-Json([string]$Path) {
    [IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8) | ConvertFrom-Json
}

function Set-Language([string]$Language) {
    $script:Language = $Language
    $script:Words = Read-Json (Join-Path $PSScriptRoot "..\texts\$Language.json")
}

function Say([string]$Key, [hashtable]$Facts = @{}) {
    $text = "$($script:Words.$Key)"
    foreach ($name in $Facts.Keys) { $text = $text.Replace("{$name}", "$($Facts[$name])") }
    $text
}

function Format-Size([double]$Bytes) {
    if ($Bytes -ge 1e9) { ($Bytes / 1e9).ToString('0.0', [Globalization.CultureInfo]::InvariantCulture) + ' GB' } else { [string][math]::Ceiling($Bytes / 1e6) + ' MB' }
}
