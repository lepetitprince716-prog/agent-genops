# Everything the installer made goes into the recycle bin, after the person said yes in a window.

$Bin = @'
using System;
using System.Runtime.InteropServices;
public static class UnderlightBin {
  [ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IShellItem { }
  [ComImport, Guid("947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IFileOperation {
    void Advise(IntPtr sink, out uint cookie); void Unadvise(uint cookie); void SetOperationFlags(uint flags); void SetProgressMessage([MarshalAs(UnmanagedType.LPWStr)] string message);
    void SetProgressDialog(IntPtr dialog); void SetProperties(IntPtr array); void SetOwnerWindow(IntPtr owner); void ApplyPropertiesToItem(IntPtr item); void ApplyPropertiesToItems(IntPtr items);
    void RenameItem(IntPtr item, IntPtr name, IntPtr sink); void RenameItems(IntPtr items, IntPtr name); void MoveItem(IntPtr item, IntPtr to, IntPtr name, IntPtr sink); void MoveItems(IntPtr items, IntPtr to);
    void CopyItem(IntPtr item, IntPtr to, IntPtr name, IntPtr sink); void CopyItems(IntPtr items, IntPtr to); void DeleteItem(IShellItem item, IntPtr sink); void DeleteItems(IntPtr items);
    void NewItem(IntPtr to, uint attributes, IntPtr name, IntPtr template, IntPtr sink); [PreserveSig] int PerformOperations(); [return: MarshalAs(UnmanagedType.Bool)] bool GetAnyOperationsAborted();
  }
  [ComImport, Guid("3ad05575-8857-4850-9277-11b85bdb8e09")] class FileOperation { }
  [DllImport("shell32", CharSet = CharSet.Unicode, PreserveSig = false)] static extern void SHCreateItemFromParsingName(string path, IntPtr context, ref Guid kind, [MarshalAs(UnmanagedType.Interface)] out IShellItem item);

  // Nobody is asked again, but Windows still warns before something goes for good because the recycle bin cannot hold it.
  const uint NoConfirmation = 0x10, WarnBeforeGone = 0x4000, Recycle = 0x80000;

  public static bool Take(string[] paths, IntPtr owner) {
    var act = (IFileOperation)new FileOperation();
    act.SetOperationFlags(NoConfirmation | WarnBeforeGone | Recycle);
    if (owner != IntPtr.Zero) act.SetOwnerWindow(owner);
    var kind = typeof(IShellItem).GUID;
    foreach (var path in paths) { IShellItem item; SHCreateItemFromParsingName(path, IntPtr.Zero, ref kind, out item); act.DeleteItem(item, IntPtr.Zero); }
    return act.PerformOperations() == 0 && !act.GetAnyOperationsAborted();
  }
}
'@

function Send-ToBin([string[]]$Paths) {
    if (-not ('UnderlightBin' -as [type])) { Add-Type -TypeDefinition $Bin }
    $front = New-Front
    try { [UnderlightBin]::Take($Paths, $front.Handle) } finally { $front.Dispose() }
}

function Get-ProgramsIn([string]$Root) {
    @(Get-CimInstance Win32_Process | Where-Object { "$($_.ExecutablePath)".StartsWith("$Root\", 'OrdinalIgnoreCase') })
}

# ComfyUI is asked to go. Our own small helpers, which the AI programs hold open, keep nothing and are ended.
function Close-OurPrograms([string]$Root, [string]$Python, [string]$Pack) {
    if ($Pack) { try { [void](Invoke-Pack $Python $Pack 'close_comfyui') } catch { $script:State.trouble = $null } }
    foreach ($second in 1..20) {
        $left = Get-ProgramsIn $Root
        if (-not $left) { return }
        foreach ($one in $left) { if ($one.CommandLine -match 'cli\.py"?\s+mcp') { Stop-Process -Id $one.ProcessId -Force -ErrorAction SilentlyContinue } }
        Start-Sleep 1
    }
}

# Whoever has something open in there keeps Windows from renaming the folder.
function Test-Free([string]$Root, [int]$Seconds = 20) {
    $aside = "$Root.going"
    foreach ($try in 1..$Seconds) { try { [IO.Directory]::Move($Root, $aside); break } catch { Start-Sleep 1 } }
    if (-not (Test-Path -LiteralPath $aside)) { return $false }
    foreach ($try in 1..120) { try { [IO.Directory]::Move($aside, $Root); return $true } catch { Start-Sleep 1 } }
    $false
}

function Start-Away([string]$Folder) {
    $root = [IO.Path]::GetFullPath($Folder).TrimEnd('\')
    if ((Split-Path $root -Leaf) -eq $Engine.folder) { $root = Split-Path $root }
    if (-not (Test-Ours $root)) { Stop-With 'not_made_by_us' @{ folder = $root } }
    Start-Apart "-NoProfile -ExecutionPolicy Bypass -File $(Get-Quoted (Join-Path $PSScriptRoot 'underlight.ps1')) -RemoveAll $(Get-Quoted $root) -Background -Language $script:Language"
    Write-Host (Say 'setup.away.asked')
}

function Remove-Everything([string]$Folder) {
    $only = New-Object Threading.Mutex $false, 'Local\UnderlightAway'
    if (-not $only.WaitOne(0)) { return }
    [IO.Directory]::SetCurrentDirectory([IO.Path]::GetTempPath()); Set-Location ([IO.Path]::GetTempPath())
    try {
        $python = Find-Python (Join-Path $Folder $Engine.folder)
        if (-not $python) { Stop-With 'no_python' @{ folder = $Folder } }
        $found = (Invoke-Pack $python $Pack 'what_goes' @{ folder = $Folder }).result
        $words = @(Say 'setup.away.ask' @{ folder = $found.folder; size = $found.size })
        if ($found.trainings) { $words += Say 'setup.away.trainings' @{ count = $found.trainings } }
        if ($found.pictures) { $words += Say 'setup.away.pictures' @{ count = $found.pictures } }
        if ($found.stays) { $words += Say 'setup.away.stays' @{ names = (Format-Few $found.stays) } }
        if (-not (Show-Question ($words -join "`n`n") -Careful)) { return }
        $to = ''; if ($found.pictures) { $to = (Invoke-Pack $python $Pack 'save_the_pictures' @{ folder = $Folder }).result.to }
        Close-OurPrograms $found.folder $python $found.pack
        while (-not (Test-Free $found.folder)) { if (-not (Show-Told (Say 'setup.away.open' @{ folder = $found.folder }) 'RetryCancel' 'Warning')) { return } }
        if ($found.pack) {
            $moved = (Invoke-Pack $python $found.pack 'remove_underlight').result.moved_to
            # An AI starts this from the installed pack, and that has just moved itself.
            $here = $Pack; if (-not (Test-Path -LiteralPath $here)) { $here = $moved }
            $found = (Invoke-Pack $python $here 'what_goes' @{ folder = $Folder }).result
        }
        if (Send-ToBin $found.goes) { $end = 'setup.away.done' } else { $end = 'setup.away.broke' }
        $words = @(Say $end @{ folder = $found.folder })
        if ($to) { $words += Say 'setup.away.saved' @{ to = $to } }
        [void](Show-Told ($words -join "`n`n") 'OK' 'Information')
    } catch {
        $said = "$($script:State.trouble.say)"; if (-not $said) { $said = Say 'setup.trouble.unknown' @{ detail = $_.Exception.Message } }
        [void](Show-Told $said 'OK' 'Warning')
    } finally { $only.ReleaseMutex() }
}

function Format-Few([string[]]$Names) {
    $few = @($Names | Select-Object -First 8)
    if ($Names.Count -gt 8) { $few += '...' }
    $few -join "`n"
}
