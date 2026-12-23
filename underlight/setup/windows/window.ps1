# The window. It only shows and asks; the work is done by underlight.ps1 in a second process, the same way as from a terminal.
Add-Type -AssemblyName PresentationFramework, System.Windows.Forms

$Fonts = @{ 'en' = 'Segoe UI Variable Text, Segoe UI'; 'zh-Hans' = 'Segoe UI, Microsoft YaHei UI'; 'zh-Hant' = 'Segoe UI, Microsoft JhengHei UI'; 'ja' = 'Segoe UI, Yu Gothic UI'; 'ko' = 'Segoe UI, Malgun Gothic' }
$Tongues = [ordered]@{ 'en' = 'English'; 'zh-Hans' = "$([char]0x7B80)$([char]0x4F53)"; 'zh-Hant' = "$([char]0x7E41)$([char]0x9AD4)"; 'ja' = "$([char]0x65E5)$([char]0x672C)$([char]0x8A9E)"; 'ko' = "$([char]0xD55C)$([char]0xAD6D)$([char]0xC5B4)" }
$Window = [Windows.Markup.XamlReader]::Parse([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'window.xaml')))
foreach ($name in 'Tongues', 'Title', 'Main', 'Second', 'Aside', 'Choices', 'Rows', 'Words', 'Track', 'Bar', 'Text', 'More') { Set-Variable "The$name" $Window.FindName($name) }
$Window.Icon = [Windows.Media.Imaging.BitmapFrame]::Create([Uri](Join-Path $PSScriptRoot '..\underlight.ico'))

$ReportFile = Join-Path ([IO.Path]::GetTempPath()) "underlight-$PID.json"
$Seen = $null       # what underlight.ps1 -Check found
$Folder = ''        # where a new one goes
$Touched = $false   # the person chose the folder
$Pointed = ''       # a ComfyUI the person pointed at
$Chosen = 'new'
$Page = 'look'
$Now = $null
$Work = $null
$Step = ''
$StepBegan = [DateTime]::Now
$Asked = ''         # the words given to underlight.ps1 for the work that runs

function Start-Work([string]$Words) {
    if (Test-Path -LiteralPath $ReportFile) { [IO.File]::Delete($ReportFile) }
    $script:Asked = $Words
    $start = New-Object Diagnostics.ProcessStartInfo 'powershell.exe', "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $PSScriptRoot 'underlight.ps1')`" $Words $HandedOn -Language $script:Language -Report `"$ReportFile`""
    $start.UseShellExecute = $false; $start.CreateNoWindow = $true
    $script:Work = [Diagnostics.Process]::Start($start)
    $script:Step = ''
    $Clock.Start()
}

function Add-Row([string]$Value, [string]$Head, [string]$Under, [string]$Path = '', [bool]$Yellow = $false) {
    $row = New-Object Windows.Controls.RadioButton
    $row.Style = $Window.Resources['Choice']; $row.GroupName = 'where'; $row.Tag = $Value; $row.IsChecked = $Value -eq $script:Chosen
    $stack = New-Object Windows.Controls.StackPanel
    $lines = @(@{ Text = $Head; Size = 18; Colour = '#1F2D33' }, @{ Text = $Path; Size = 16; Colour = '#1F2D33'; Yellow = $Yellow }, @{ Text = $Under; Size = 15; Colour = '#4B5E65' })
    foreach ($line in $lines | Where-Object { $_.Text }) {
        $text = New-Object Windows.Controls.TextBlock
        $text.Text = $line.Text; $text.FontSize = $line.Size; $text.TextWrapping = 'Wrap'; $text.Foreground = $line.Colour; $text.Margin = '0,0,0,3'; $text.HorizontalAlignment = 'Left'
        if ($line.Yellow) { $text.Background = '#FFD84A'; $text.Foreground = '#3A2C00'; $text.Padding = '5,1' }
        [void]$stack.Children.Add($text)
    }
    $row.Content = $stack
    [Windows.Automation.AutomationProperties]::SetName($row, "$Head $Path $Under")
    $row.Add_Checked({ param($from) $script:Chosen = $from.Tag; Show-Page })
    [void]$TheRows.Children.Add($row)
}

function Test-HasUs([string]$Folder) {
    @('custom_nodes', 'ComfyUI\custom_nodes' | Where-Object { Test-Path -LiteralPath (Join-Path $Folder "$_\underlight-sketchiii") }).Count -gt 0
}

function Get-Chosen {
    if ($script:Chosen -eq $script:Pointed) { return @{ folder = $script:Pointed; has_underlight = (Test-HasUs $script:Pointed) } }
    $Seen.comfyui | Where-Object { $_.folder -eq $script:Chosen } | Select-Object -First 1
}

function Show-Choices {
    $TheRows.Children.Clear()
    $size = Say 'setup.new.size' @{ fetch = $Seen.fetch; disk = $Seen.disk; free = (Format-Size (Get-FreeBytes $script:Folder)) }
    if ($Seen.here -and $script:Folder -eq $Seen.folder) { $size = Say 'setup.new.going_on' @{ here = $Seen.here; fetch = $Seen.fetch } }
    if ($Seen.begun) { Add-Row 'new' (Say 'setup.new') $size $script:Folder $script:Touched }
    foreach ($one in $Seen.comfyui | Where-Object { $_.has_underlight }) { Add-Row $one.folder (Say 'setup.into.has') (Say 'setup.into.again') $one.folder }
    if (-not $Seen.begun) { Add-Row 'new' (Say 'setup.new') $size $script:Folder $script:Touched }
    foreach ($one in $Seen.comfyui | Where-Object { -not $_.has_underlight }) { Add-Row $one.folder (Say 'setup.into') (Say 'setup.into.what') $one.folder }
    if ($script:Pointed) {
        $head = 'setup.into'; $under = 'setup.into.what'
        if (Test-HasUs $script:Pointed) { $head = 'setup.into.has'; $under = 'setup.into.again' }
        Add-Row $script:Pointed (Say $head) (Say $under) $script:Pointed $true
    }
}

function Set-Button($Button, [string]$Words) {
    $Button.Content = $Words
    if ($Words) { $Button.Visibility = 'Visible' } else { $Button.Visibility = 'Collapsed' }
}

# Nobody can say how long these steps take. What moves is not taken for stuck.
function Show-Alive {
    $TheTrack.Visibility = 'Visible'
    $wide = $TheTrack.ActualWidth / 5
    $TheBar.Width = [math]::Max(8, $wide)
    $turn = ([DateTime]::Now.TimeOfDay.TotalSeconds % 4) / 2
    if ($turn -gt 1) { $turn = 2 - $turn }
    $TheBar.Margin = "$([int](($TheTrack.ActualWidth - $wide) * $turn)),0,0,0"
}

function Show-Page {
    $Window.FontFamily = $Fonts[$script:Language]
    $Window.Language = [Windows.Markup.XmlLanguage]::GetLanguage($script:Language)
    foreach ($tongue in $TheTongues.Children) { if ($tongue.Tag -eq $script:Language) { $tongue.Foreground = '#E6F0EE' } else { $tongue.Foreground = '#A9BFBF' } }
    $TheChoices.Visibility = 'Collapsed'; $TheWords.Visibility = 'Visible'; $TheTrack.Visibility = 'Collapsed'
    $TheMore.Text = ''; $TheText.Text = ''
    $main = ''; $second = ''; $aside = ''
    switch ($script:Page) {
        'look' { $TheTitle.Text = Say 'setup.step.look'; Show-Alive }
        'where' {
            $TheTitle.Text = Say 'setup.where'
            $TheChoices.Visibility = 'Visible'; $TheWords.Visibility = 'Collapsed'
            Show-Choices
            $main = Say 'setup.go'; $aside = Say 'setup.point'
            if ($script:Chosen -eq 'new') { $second = Say 'setup.other_folder' } elseif ((Get-Chosen).has_underlight) { $main = Say 'setup.renew'; $second = Say 'setup.take_out' }
        }
        'work' {
            $step = "$($script:Now.step)"
            if (-not $step) { $step = 'look' } elseif ($step -eq 'end') { $step = 'settle' }
            $TheTitle.Text = Say "setup.step.$step"
            if ($step -ne $script:Step) { $script:Step = $step; $script:StepBegan = [DateTime]::Now }
            if ($step -in 'fetch', 'check', 'unpack') {
                $TheTrack.Visibility = 'Visible'
                $TheBar.Margin = '0'
                $TheBar.Width = [math]::Max(8, $TheTrack.ActualWidth * [double]$script:Now.share)
                if ($script:Now.left -ge 60) { $TheText.Text = Say 'setup.minutes' @{ n = [math]::Ceiling($script:Now.left / 60) } } elseif ($script:Now.left -ge 0) { $TheText.Text = Say 'setup.soon' }
                $TheText.Text = "$($script:Now.amount)  $($TheText.Text)".Trim()
                $TheMore.Text = "$($script:Now.note)`n$(Say 'setup.pause')".Trim()
            }
            else { Show-Alive }
            if ($step -eq 'start') {
                $TheText.Text = Say 'setup.start.first'
                $minutes = [math]::Floor(([DateTime]::Now - $script:StepBegan).TotalMinutes)
                if ($minutes) { $TheMore.Text = Say 'setup.start.still' @{ n = $minutes } }
            }
        }
        'done' {
            $made = $script:Now.done
            if (-not $made.pack) { $TheTitle.Text = Say 'setup.removed'; $TheText.Text = $made.then; $main = Say 'setup.start.done' }
            elseif ($made.can_start) { $TheTitle.Text = Say 'setup.ready'; $TheText.Text = Say 'setup.ready.next'; $main = Say 'setup.open'; $second = Say 'setup.later' }
            else { $TheTitle.Text = Say 'setup.added'; $TheText.Text = $made.then; $main = Say 'setup.open'; $second = Say 'setup.later' }
        }
        'trouble' {
            $TheTitle.Text = Say 'setup.stopped'
            $TheText.Text = $script:Now.trouble.say
            $main = Say 'setup.again'; $second = $script:Now.trouble.link_says; $aside = Say 'setup.copy'
        }
    }
    Set-Button $TheMain $main; Set-Button $TheSecond $second; Set-Button $TheAside $aside
}

function Select-Folder([string]$Words, [string]$At) {
    while ($At -and -not (Test-Path -LiteralPath $At)) { $At = Split-Path $At }
    try { Select-InExplorer $Words $At } catch {
        $ask = New-Object Windows.Forms.FolderBrowserDialog
        $ask.Description = $Words; $ask.SelectedPath = $At
        if ($ask.ShowDialog() -eq 'OK') { $ask.SelectedPath }
    }
}

# The dialog people know from everywhere else, where an address can also be typed. .NET Framework has it, but only for files.
function Select-InExplorer([string]$Words, [string]$At) {
    $ask = New-Object Windows.Forms.OpenFileDialog
    $ask.Title = $Words; $ask.InitialDirectory = $At
    $inside = [Reflection.BindingFlags]'Instance, NonPublic'
    $forms = [Windows.Forms.FileDialog].Assembly
    $dialog = [Windows.Forms.OpenFileDialog].GetMethod('CreateVistaDialog', $inside).Invoke($ask, @())
    [void][Windows.Forms.FileDialog].GetMethod('OnBeforeVistaDialog', $inside).Invoke($ask, @($dialog))
    $kind = $forms.GetType('System.Windows.Forms.FileDialogNative+IFileDialog')
    $options = $forms.GetType('System.Windows.Forms.FileDialogNative+FOS')
    $now = [uint32][Windows.Forms.FileDialog].GetMethod('get_Options', $inside).Invoke($ask, @())
    $folders = 0x20; $onDisk = 0x40
    [void]$kind.GetMethod('SetOptions').Invoke($dialog, @([Enum]::ToObject($options, $now -bor $folders -bor $onDisk)))
    $owner = (New-Object Windows.Interop.WindowInteropHelper $Window).Handle
    if ($kind.GetMethod('Show').Invoke($dialog, @($owner)) -ne 0) { return }
    $item = @($null)
    [void]$kind.GetMethod('GetResult').Invoke($dialog, $item)
    $shell = $forms.GetType('System.Windows.Forms.FileDialogNative+IShellItem')
    $path = @([Enum]::ToObject($forms.GetType('System.Windows.Forms.FileDialogNative+SIGDN'), [uint32]2147844096L), $null)
    [void]$shell.GetMethod('GetDisplayName').Invoke($item[0], $path)
    $path[1]
}

function Get-Quoted([string]$Path) { '"' + $Path.TrimEnd('\') + $(if ($Path -match '^[A-Za-z]:\\?$') { '\.' }) + '"' }

$TheMain.Add_Click({
    switch ($script:Page) {
        'where' {
            $script:Page = 'work'; $script:Now = $null
            if ($script:Chosen -eq 'new') { Start-Work "-New $(Get-Quoted $script:Folder)" } else { Start-Work "-Into $(Get-Quoted $script:Chosen)" }
        }
        'done' {
            if (-not $script:Now.done.pack) { $Window.Close(); return }
            $script:Page = 'work'; Start-Work "$($script:Asked) -Start"
        }
        'trouble' { if ($script:Asked -eq '-Check' -or $script:Now.trouble.code -like 'folder_*') { $script:Page = 'where' } else { $script:Page = 'work'; $script:Now = $null; Start-Work $script:Asked } }
    }
    if ($script:Page -eq 'where' -and -not $Seen) { $script:Page = 'look'; Start-Work '-Check' }
    Show-Page
})

$TheSecond.Add_Click({
    switch ($script:Page) {
        'where' {
            if ($script:Chosen -eq 'new') {
                $picked = Select-Folder (Say 'setup.where') $script:Folder
                if ($picked) { $script:Folder = Resolve-Folder $picked; $script:Touched = $true }
            } else { $script:Page = 'work'; Start-Work "-Remove $(Get-Quoted $script:Chosen)" }
        }
        'done' { $Window.Close(); return }
        'trouble' { [void][Diagnostics.Process]::Start($script:Now.trouble.link) }
    }
    Show-Page
})

$TheAside.Add_Click({
    if ($script:Page -eq 'where') {
        $picked = Select-Folder (Say 'setup.point') ''
        if ($picked) {
            $inside = Join-Path $picked 'ComfyUI_windows_portable'
            if (Test-Path -LiteralPath $inside) { $picked = $inside }
            $script:Pointed = $picked; $script:Chosen = $picked
        }
        Show-Page
    } else {
        $words = "Underlight Sketchiii could not be installed. $($script:Now.trouble.code): $($script:Now.trouble.say)`r`nunderlight.ps1 $($script:Asked)`r`nINSTALL.md: $(Join-Path $script:Pack 'INSTALL.md')"
        [Windows.Clipboard]::SetText($words)
        $TheAside.Content = Say 'setup.copied'
    }
})

$Clock = New-Object Windows.Threading.DispatcherTimer
$Clock.Interval = [TimeSpan]::FromMilliseconds(120)
$Clock.Add_Tick({
    $ended = $Work.HasExited
    try { $script:Now = Read-Json $ReportFile } catch { }
    if ($ended) {
        $Clock.Stop()
        if (-not $script:Now -or $script:Now.step -ne 'end') { $script:Now = [pscustomobject]@{ step = 'end'; done = $null; trouble = [pscustomobject]@{ code = 'unknown'; say = (Say 'setup.trouble.unknown' @{ detail = "PowerShell $($Work.ExitCode)" }); link = ''; link_says = '' } } }
        if ($script:Now.trouble) { $script:Page = 'trouble' }
        elseif ($script:Page -eq 'look') {
            $script:Seen = $script:Now.done; $script:Folder = $Seen.folder
            $script:Page = 'where'
            # Who opens this again is here for the one they have, unless a download waits to go on. Of several nobody can say which.
            $has = @($Seen.comfyui | Where-Object { $_.has_underlight })
            if ($has.Count -eq 1 -and -not $Seen.begun) { $script:Chosen = $has[0].folder }
            if ($Seen.trouble -and -not $Seen.comfyui) { $script:Now.trouble = $Seen.trouble; $script:Page = 'trouble'; $script:Seen = $null }
        }
        elseif ($script:Now.done.address) { $Window.Close(); return }
        else { $script:Page = 'done' }
    }
    Show-Page
})

$Window.Add_Closed({
    $Clock.Stop()
    # The long steps can go on another time. Anything later finishes on its own, and ComfyUI stays open.
    if ($Work -and -not $Work.HasExited -and "$($script:Now.step)" -in '', 'look', 'fetch', 'check', 'unpack') { & (Join-Path ([Environment]::SystemDirectory) 'taskkill.exe') /F /T /PID $Work.Id 2>$null | Out-Null }
})

foreach ($tongue in $Tongues.Keys) {
    $button = New-Object Windows.Controls.Button
    $button.Style = $Window.Resources['Tongue']; $button.Content = $Tongues[$tongue]; $button.Tag = $tongue; $button.FontFamily = $Fonts[$tongue]
    $button.Add_Click({ param($from) Set-Language $from.Tag; Show-Page })
    [void]$TheTongues.Children.Add($button)
}

if (-not $Rehearsal) {
    $Host.UI.RawUI.WindowTitle = 'Underlight Sketchiii'
    # Install.bat starts PowerShell minimised, and Windows hands that on to the first window of a program.
    $Window.Add_Loaded({ $Window.WindowState = 'Normal'; [void]$Window.Activate() })
    Show-Page
    Start-Work '-Check'
    [void]$Window.ShowDialog()
    if (Test-Path -LiteralPath $ReportFile) { [IO.File]::Delete($ReportFile) }
}
