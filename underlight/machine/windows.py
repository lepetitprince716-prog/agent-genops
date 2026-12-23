from __future__ import annotations

import ctypes
import os
import re
import sys
import winreg
from ctypes import wintypes
from pathlib import Path

from .host import Adapter, Folders, Host, MemoryNumbers, Process, moved_to

_HIVES = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}


class _GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def parse(cls, text: str) -> "_GUID":
        h = text.replace("-", "")
        return cls(int(h[:8], 16), int(h[8:12], 16), int(h[12:16], 16), (ctypes.c_ubyte * 8)(*bytes.fromhex(h[16:])))


def _dll(name: str) -> ctypes.WinDLL:
    return ctypes.WinDLL(name, use_last_error=True)


def _known_folder(guid: str) -> Path:
    shell32, ole32 = _dll("shell32"), _dll("ole32")
    shell32.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE, ctypes.c_void_p]
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    out = ctypes.c_void_p()
    ident = _GUID.parse(guid)
    # KF_FLAG_DONT_VERIFY: do not touch a redirected folder that may be offline
    result = shell32.SHGetKnownFolderPath(ctypes.byref(ident), 0x4000, None, ctypes.byref(out))
    if result != 0:
        raise OSError(f"SHGetKnownFolderPath failed: {result & 0xFFFFFFFF:#x}")
    try:
        return Path(ctypes.wstring_at(out))
    finally:
        ole32.CoTaskMemFree(out)


class WindowsHost(Host):
    def __init__(self) -> None:
        kernel32 = _dll("kernel32")
        buffer = ctypes.create_unicode_buffer(260)
        kernel32.GetSystemDirectoryW(buffer, 260)
        system32 = Path(buffer.value)
        # AI programs look for their settings below USERPROFILE, which can differ from the folder that Windows has on record.
        home = moved_to("USERPROFILE") or _known_folder("5E6C858F-0E22-4760-9AFE-EA3317B67173")

        def folder(guid: str, fallback: Path) -> Path:
            try:
                return _known_folder(guid)
            except OSError:
                return fallback

        roaming = folder("3EB685DB-65F9-4CF6-A03A-E3EF65729F3D", home / "AppData" / "Roaming")
        local = folder("F1B32785-6FBA-4FCF-9D55-7B8E7F157091", home / "AppData" / "Local")
        drive = Path(system32.anchor)
        self.folders = Folders(
            home=home,
            appdata=roaming,
            localappdata=local,
            program_files=(drive / "Program Files", drive / "Program Files (x86)"),
            desktops=(
                folder("B4BFCC3A-DB2C-424C-B029-7FE99A87C641", home / "Desktop"),
                folder("C4AA340D-F20F-4863-AFEF-F87EF2E6BA25", drive / "Users" / "Public" / "Desktop"),
            ),
            documents=folder("FDD39AD0-238F-46AF-ADB4-6C85480369C7", home / "Documents"),
            downloads=folder("374DE290-123F-4565-9164-39C4925E467B", home / "Downloads"),
            start_menus=(
                folder("A77F5D77-2E2B-44C3-A6A2-ABA601054A51", roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs"),
                folder("0139D44E-6AFE-49F2-8690-3DAFCAE6FFB8", drive / "ProgramData" / "Microsoft" / "Windows" / "Start Menu" / "Programs"),
            ),
            system32=system32,
            claude_config=moved_to("CLAUDE_CONFIG_DIR"),
            codex_home=moved_to("CODEX_HOME"),
        )

    def reg_values(self, hive: str, key: str) -> dict[str, object] | None:
        try:
            handle = winreg.OpenKey(_HIVES[hive], key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        except FileNotFoundError:
            return None
        with handle:
            values = {}
            for i in range(winreg.QueryInfoKey(handle)[1]):
                name, value, _ = winreg.EnumValue(handle, i)
                values[name] = value
            return values

    def reg_subkeys(self, hive: str, key: str) -> list[str]:
        try:
            handle = winreg.OpenKey(_HIVES[hive], key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        except FileNotFoundError:
            return []
        with handle:
            return [winreg.EnumKey(handle, i) for i in range(winreg.QueryInfoKey(handle)[0])]

    def fixed_drives(self) -> list[Path]:
        kernel32 = _dll("kernel32")
        mask = kernel32.GetLogicalDrives()
        roots = [f"{chr(65 + i)}:\\" for i in range(26) if mask >> i & 1]
        return [Path(r) for r in roots if kernel32.GetDriveTypeW(r) == 3]

    def rotational(self, drive: Path) -> bool | None:
        kernel32 = _dll("kernel32")
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        # access 0 is enough for a property query and needs no administrator rights
        handle = kernel32.CreateFileW(f"\\\\.\\{drive.drive}", 0, 3, None, 3, 0, None)
        if handle in (None, wintypes.HANDLE(-1).value):
            return None
        try:
            query = (wintypes.DWORD * 3)(7, 0, 0)  # StorageDeviceSeekPenaltyProperty
            answer = (ctypes.c_ubyte * 12)()
            got = wintypes.DWORD()
            ok = kernel32.DeviceIoControl(handle, 0x2D1400, query, ctypes.sizeof(query), answer, 12, ctypes.byref(got), None)
            return bool(answer[8]) if ok and got.value >= 9 else None
        finally:
            kernel32.CloseHandle(handle)

    def memory(self) -> MemoryNumbers:
        class Status(ctypes.Structure):
            _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
                (n, ctypes.c_ulonglong)
                for n in ("total", "avail", "total_page", "avail_page", "total_virtual", "avail_virtual", "extended")
            ]

        status = Status(length=ctypes.sizeof(Status))
        if not _dll("kernel32").GlobalMemoryStatusEx(ctypes.byref(status)):
            raise ctypes.WinError(ctypes.get_last_error())
        return MemoryNumbers(status.total, status.avail, status.total_page, status.avail_page)

    def identity(self) -> tuple[str, str]:
        size = wintypes.DWORD(260)
        user = ctypes.create_unicode_buffer(size.value)
        _dll("advapi32").GetUserNameW(user, ctypes.byref(size))
        size = wintypes.DWORD(260)
        computer = ctypes.create_unicode_buffer(size.value)
        _dll("kernel32").GetComputerNameExW(1, computer, ctypes.byref(size))  # DNS host name
        return user.value, computer.value

    def release(self) -> tuple[str, str]:
        version = sys.getwindowsversion()
        return str(version.major), f"{version.major}.{version.minor}.{version.build}"

    def adapters(self) -> list[Adapter]:
        present = _present_display_devices(self)
        try:
            memory = _dxgi_memory()
        except OSError:
            memory = {}
        return [
            Adapter(vendor, device, name, memory.get((vendor, device)), driver)
            for vendor, device, name, driver in present
        ]

    def processes(self) -> tuple[list[Process], int]:
        kernel32 = _dll("kernel32")

        class Entry(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                ("exe", ctypes.c_wchar * 260),
            ]

        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)
        if snapshot == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        wanted = []
        try:
            entry = Entry(size=ctypes.sizeof(Entry))
            more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                if entry.exe.lower().startswith(("python", "comfyui")):
                    wanted.append((entry.pid, entry.exe))
                more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snapshot)
        found, blind = [], 0
        for pid, name in wanted:
            details = _inspect(pid)
            if details is None:
                blind += 1
            else:
                found.append(Process(pid, name, *details))
        return found, blind

    def working_dir(self, pid: int) -> str | None:
        return _working_dir(pid)


class _UnicodeString(ctypes.Structure):
    _fields_ = [("length", wintypes.USHORT), ("maximum", wintypes.USHORT), ("buffer", ctypes.c_void_p)]


def _open(pid: int, access: int):
    kernel32 = _dll("kernel32")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    return kernel32, kernel32.OpenProcess(access, False, pid)


def _query(handle, kind: int, buffer, size: int) -> int:
    ntdll = _dll("ntdll")
    ntdll.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p]
    return ntdll.NtQueryInformationProcess(handle, kind, buffer, size, None)


def _inspect(pid: int) -> tuple[str, tuple[str, ...]] | None:
    kernel32, handle = _open(pid, 0x1000)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        size = wintypes.DWORD(1024)
        image = ctypes.create_unicode_buffer(size.value)
        kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.c_void_p]
        kernel32.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(size))
        raw = ctypes.create_string_buffer(70000)
        if _query(handle, 60, raw, len(raw)) != 0:  # ProcessCommandLineInformation
            return None
        text = _UnicodeString.from_buffer(raw)
        line = ctypes.wstring_at(text.buffer, text.length // 2)
        return image.value, _split(line)
    finally:
        kernel32.CloseHandle(handle)


def _split(line: str) -> tuple[str, ...]:
    shell32, kernel32 = _dll("shell32"), _dll("kernel32")
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    count = ctypes.c_int()
    parts = shell32.CommandLineToArgvW(line, ctypes.byref(count))
    if not parts:
        return ()
    try:
        return tuple(parts[i] for i in range(count.value))
    finally:
        kernel32.LocalFree(parts)


def _working_dir(pid: int) -> str | None:
    """Reads the current directory from the process block of a 64-bit process of the same user."""
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        return None
    kernel32, handle = _open(pid, 0x0400 | 0x0010)
    if not handle:
        return None
    try:
        kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]

        def read(address: int, target) -> bool:
            return bool(kernel32.ReadProcessMemory(handle, address, ctypes.byref(target), ctypes.sizeof(target), None))

        basic = (ctypes.c_void_p * 6)()
        if _query(handle, 0, basic, ctypes.sizeof(basic)) != 0 or not basic[1]:
            return None
        parameters = ctypes.c_void_p()
        directory = _UnicodeString()
        if not read(basic[1] + 0x20, parameters) or not read(parameters.value + 0x38, directory):
            return None
        text = (ctypes.c_wchar * (directory.length // 2))()
        return "".join(text) if read(directory.buffer, text) else None
    finally:
        kernel32.CloseHandle(handle)


class _DevInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("class_guid", _GUID), ("instance", wintypes.DWORD), ("reserved", ctypes.c_size_t)]


def _present_display_devices(host: Host) -> list[tuple[int, int, str, str | None]]:
    """PCI display devices that are plugged in now, with or without a driver."""
    setup = _dll("setupapi")
    setup.SetupDiGetClassDevsW.restype = wintypes.HANDLE
    setup.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    setup.SetupDiEnumDeviceInfo.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p]
    setup.SetupDiGetDeviceRegistryPropertyW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    setup.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
    devices = setup.SetupDiGetClassDevsW(None, "PCI", None, 0x02 | 0x04)  # DIGCF_PRESENT | DIGCF_ALLCLASSES
    if devices == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    found = []
    try:
        info = _DevInfo(size=ctypes.sizeof(_DevInfo))
        index = 0

        def prop(number: int) -> str:
            buffer = ctypes.create_unicode_buffer(4096)
            ok = setup.SetupDiGetDeviceRegistryPropertyW(devices, ctypes.byref(info), number, None, buffer, 8000, None)
            if not ok:
                return ""
            return "\n".join(part for part in buffer[:4000].split("\0") if part)

        while setup.SetupDiEnumDeviceInfo(devices, index, ctypes.byref(info)):
            index += 1
            identifiers = prop(1) + "\n" + prop(2)  # hardware and compatible ids
            match = re.search(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})", identifiers, re.I)
            if not match or not re.search(r"CC_03", identifiers, re.I):
                continue
            name = (prop(12) or prop(0) or "display device").split("\n")[0]
            key = prop(9)
            values = host.reg_values("HKLM", rf"SYSTEM\CurrentControlSet\Control\Class\{key}") if key else None
            driver = str(values["DriverVersion"]) if values and "DriverVersion" in values else None
            found.append((int(match[1], 16), int(match[2], 16), name, driver))
    finally:
        setup.SetupDiDestroyDeviceInfoList(devices)
    return found


def _dxgi_memory() -> dict[tuple[int, int], int]:
    """Dedicated video memory per (vendor, device) from DXGI."""

    class Desc(ctypes.Structure):
        _fields_ = [
            ("description", ctypes.c_wchar * 128), ("vendor", wintypes.UINT), ("device", wintypes.UINT),
            ("subsystem", wintypes.UINT), ("revision", wintypes.UINT), ("dedicated", ctypes.c_size_t),
            ("system", ctypes.c_size_t), ("shared", ctypes.c_size_t), ("luid", ctypes.c_longlong), ("flags", wintypes.UINT),
        ]

    def method(obj: ctypes.c_void_p, slot: int, *argtypes):
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[slot])

    factory = ctypes.c_void_p()
    iid = _GUID.parse("770aae78-f26f-4dba-a829-253c83d1b387")  # IDXGIFactory1
    if _dll("dxgi").CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) != 0:
        raise OSError("CreateDXGIFactory1 failed")
    sizes: dict[tuple[int, int], int] = {}
    try:
        for index in range(16):
            adapter = ctypes.c_void_p()
            enum = method(factory, 12, wintypes.UINT, ctypes.c_void_p)
            if enum(factory, index, ctypes.byref(adapter)) != 0:
                break
            desc = Desc()
            if method(adapter, 10, ctypes.c_void_p)(adapter, ctypes.byref(desc)) == 0:
                sizes[(desc.vendor, desc.device)] = desc.dedicated // (1024 * 1024)
            method(adapter, 2)(adapter)
    finally:
        method(factory, 2)(factory)
    return sizes
