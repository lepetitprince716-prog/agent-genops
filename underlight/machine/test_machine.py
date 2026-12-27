from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight import machine
from underlight.machine import Unknown, clients, environment, look, survey, version_in
from underlight.machine.graphics import decode, graphics, number, torch_builds
from underlight.machine.host import Adapter, Folders, Host, MemoryNumbers, PosixHost, Process, Ran
from underlight.machine.modelfiles import extra_model_paths
from underlight.machine.privacy import Redactor
from underlight.machine.shortcuts import targets

USER = "Mika Painter画师"
COMPUTER = "STUDIO-BOX"
NVIDIA, AMD, INTEL = 0x10DE, 0x1002, 0x8086
RTX5080 = "0, GPU-a, NVIDIA GeForce RTX 5080, 16303, 2118, 13860, 630.20, 0\n"


class FakeHost(Host):
    platform = "win32"

    def __init__(self, root: Path) -> None:
        self.root = root
        home = root / "C" / "Users" / USER
        self.folders = Folders(
            home=home,
            appdata=home / "AppData" / "Roaming",
            localappdata=home / "AppData" / "Local",
            program_files=(root / "C" / "Program Files",),
            desktops=(home / "Desktop",),
            documents=home / "Documents",
            downloads=home / "Downloads",
            start_menus=(home / "AppData" / "Roaming" / "Start",),
            system32=root / "C" / "Windows" / "System32",
        )
        home.mkdir(parents=True)
        self.drive = root / "D"
        self.drive.mkdir()
        self.gpus = RTX5080
        self.caps = "0, 12.0\n"
        self.apps = ""
        self.smi: str | None = "nvidia-smi"
        self.smi_code = 0
        self.smi_raw: bytes | None = None
        self.smi_hangs = False
        self.cards = [Adapter(NVIDIA, 0x2C02, "NVIDIA GeForce RTX 5080", 16000, "32.0.16.3020")]
        self.registry: dict[tuple[str, str], dict] = {}
        self.running: list[Process] = []
        self.cwds: dict[int, str] = {}
        self.blind = 0
        self.broken: set[str] = set()
        self.slow: set[str] = set()
        self.goes_on = threading.Event()

    def _check(self, what: str) -> None:
        if what in self.slow:
            self.goes_on.wait(60)
        if what in self.broken:
            raise OSError(f"{what} is broken")

    def nvidia_smi(self):
        return self.smi

    def run(self, argv, timeout):
        if self.smi_hangs:
            raise subprocess.TimeoutExpired(argv, timeout)
        if self.smi_raw is not None:
            return Ran(self.smi_code, self.smi_raw)
        query = argv[1]
        text = self.apps if "compute-apps" in query else self.caps if "compute_cap" in query else self.gpus
        return Ran(self.smi_code, text.encode("utf-8"))

    def reg_values(self, hive, key):
        self._check("registry")
        return self.registry.get((hive, key))

    def reg_subkeys(self, hive, key):
        self._check("registry")
        prefix = key + "\\"
        return [k[len(prefix) :] for h, k in self.registry if h == hive and k.startswith(prefix)]

    def fixed_drives(self):
        self._check("drives")
        return [self.drive]

    def disk_usage(self, path):
        return 1000 * 1024**3, 12 * 1024**3

    def rotational(self, drive):
        self._check("rotational")
        return False

    def memory(self):
        self._check("memory")
        return MemoryNumbers(16 * 1024**3, 9 * 1024**3, 40 * 1024**3, 30 * 1024**3)

    def adapters(self):
        self._check("adapters")
        return self.cards

    def processes(self):
        self._check("processes")
        return self.running, self.blind

    def working_dir(self, pid):
        return self.cwds.get(pid)

    def identity(self):
        return USER, COMPUTER

    def release(self):
        return "10", "10.0.26100"


def write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def comfy_code(folder: Path, version: str = "0.49.0") -> Path:
    write(folder / "main.py")
    write(folder / "folder_paths.py")
    (folder / "comfy").mkdir(exist_ok=True)
    write(folder / "comfyui_version.py", f'__version__ = "{version}"\n')
    return folder


def venv(root: Path, python: str = "3.12.11", torch: str = "2.10.0+cu130") -> Path:
    write(root / "pyvenv.cfg", f"home = x\nversion_info = {python}\n")
    write(root / "Scripts" / "python.exe")
    write(root / "Lib" / "site-packages" / "torch" / "version.py", f"__version__ = '{torch}'\n")
    return root


def embedded(root: Path, dll: str = "python313.dll", torch: str = "2.11.0+cu128") -> Path:
    write(root / "python.exe")
    write(root / dll)
    write(root / "Lib" / "site-packages" / f"torch-{torch}.dist-info" / "METADATA")
    return root


def model(path: Path, size: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * size)
    return path


def lnk(target: str) -> bytes:
    header = bytearray(76)
    header[:4] = b"L\0\0\0"
    struct.pack_into("<I", header, 20, 0x02)
    base = target.encode("utf-16-le") + b"\0\0"
    info = bytearray(0x24)
    struct.pack_into("<III", info, 0, 0x24 + len(base), 0x24, 1)
    struct.pack_into("<I", info, 28, 0x24)
    return bytes(header + info) + base


class Case(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.host = FakeHost(self.root)

    def one_install(self, kind: str | None = None):
        result = look(host=self.host).comfyui
        installs = [i for i in result.installs if kind is None or i.kind == kind]
        self.assertEqual(len(installs), 1, [(i.kind, i.folder) for i in result.installs])
        return installs[0]

    def shown(self, path: Path) -> str:
        return Redactor([self.host.folders.home], USER, COMPUTER).text(str(path))


class Numbers(unittest.TestCase):
    def test_localised_and_missing(self):
        for text, value in [
            ("16303", 16303), ("16 303 MiB", 16303), ("16,303", 16303), ("16.303 MiB", 16303),
            ("16\u00a0303", 16303), ("12,5 %", 12.5), ("7.5", 7.5), ("0 %", 0),
        ]:
            self.assertEqual(number(text), value, text)
        for text in ("[N/A]", "N/A", "[Not Supported]", "ERR!", "[Insufficient Permissions]", ""):
            self.assertIsNone(number(text), text)

    def test_gbk_output(self):
        for encoding in ("utf-8", "gbk"):
            self.assertEqual(decode("无法与驱动通信".encode(encoding)), "无法与驱动通信")


class Cards(Case):
    def only(self):
        result = graphics(self.host)
        self.assertNotIsInstance(result, Unknown)
        return result

    def tags(self, card):
        return [b.tag for b in card.torch_builds]

    def test_rtx50(self):
        card = self.only().gpus[0]
        self.assertEqual((card.family, card.vram_total_mb, card.vram_free_mb), ("rtx50", 16303, 13860))
        self.assertEqual(self.tags(card), ["cu128", "cu130", "cu132"])
        self.assertTrue(all(b.driver_ok is True for b in card.torch_builds))
        self.assertFalse(card.busy.in_use)

    def test_old_driver_and_old_card(self):
        self.host.gpus = "0, GPU-a, NVIDIA GeForce RTX 4060, 8188, 500, 7600, 551.86, 3\n"
        self.host.caps = "0, 8.9\n"
        card = self.only().gpus[0]
        self.assertEqual({b.tag: b.driver_ok for b in card.torch_builds}, {
            "cu118": True, "cu126": True, "cu128": True, "cu130": False, "cu132": False,
        })
        self.host.gpus = "0, GPU-a, NVIDIA GeForce GTX 1060 6GB, 6144, 500, 5600, 581.00, 3\n"
        self.host.caps = "Field \"compute_cap\" is not a valid field to query.\n"
        card = self.only().gpus[0]
        self.assertEqual((card.family, self.tags(card)), ("gtx10", ["cu118", "cu126"]))

    def test_not_available_fields(self):
        self.host.gpus = "0, GPU-a, NVIDIA GeForce RTX 3060, [N/A], [N/A], [N/A], [N/A], [N/A]\n"
        card = self.only().gpus[0]
        for value in (card.vram_total_mb, card.vram_free_mb, card.driver_version, card.busy):
            self.assertIsInstance(value, Unknown)
        self.assertTrue(all(isinstance(b.driver_ok, Unknown) for b in card.torch_builds))

    def test_several_cards_and_who_is_using_them(self):
        self.host.gpus = (
            "0, GPU-a, NVIDIA GeForce RTX 3090, 24 576, 20 000, 4 576, 581.00, 98\n"
            "1, GPU-b, NVIDIA GeForce RTX 4070, 12282, 900, 11000, 581.00, 0\n"
        )
        self.host.caps = "0, 8.6\n1, 8.9\n"
        self.host.apps = (
            "GPU-a, 999999, C:\\somewhere\\python.exe\n"
            "GPU-b, 4, C:\\Windows\\explorer.exe\nGPU-b, 5, [Insufficient Permissions]\n"
        )
        first, second = self.only().gpus
        self.assertTrue(first.busy.in_use)
        self.assertIn("python is running on the card", first.busy.reasons)
        self.assertEqual(first.vram_total_mb, 24576)
        self.assertFalse(second.busy.in_use)

    def test_laptop_with_two(self):
        self.host.cards.append(Adapter(INTEL, 0x46A6, "Intel(R) Iris(R) Xe Graphics", 128, "31.0.101.4502"))
        cards = self.only().gpus
        self.assertEqual([c.vendor for c in cards], ["nvidia", "intel"])
        self.assertEqual([c.index for c in cards], [0, 1])
        self.assertIsInstance(cards[1].torch_builds, Unknown)

    def test_no_nvidia(self):
        self.host.cards = [Adapter(AMD, 1, "AMD Radeon RX 7800 XT", 16368, "32.0.21025.1024")]
        self.host.smi = None
        result = self.only()
        self.assertEqual([c.vendor for c in result.gpus], ["amd"])
        self.assertEqual(result.problems, ())

    def test_driver_missing(self):
        self.host.cards = [
            Adapter(NVIDIA, 0x2882, "3D Video Controller NVIDIA RTX 4060", None, None),
            Adapter(0x1414, 0x8C, "Microsoft Basic Render Driver", 0, None),
        ]
        self.host.smi = None
        result = self.only()
        self.assertEqual(len(result.gpus), 1)
        self.assertIn("driver is not installed", result.problems[0])
        self.assertIsInstance(result.gpus[0].vram_total_mb, Unknown)
        self.assertIsInstance(result.gpus[0].torch_builds, Unknown)

    def test_a_card_on_the_driver_that_comes_with_windows_is_there(self):
        self.host.cards = [
            Adapter(NVIDIA, 0x2882, "Microsoft Basic Display Adapter", None, "10.0.26100.1"),
            Adapter(INTEL, 0xA780, "Intel(R) UHD Graphics 770", 128, "31.0.101.5186"),
        ]
        self.host.smi = None
        result = self.only()
        self.assertEqual([c.vendor for c in result.gpus], ["nvidia", "intel"])
        self.assertIn("driver is not installed", result.problems[0])

    def test_tool_fails_in_chinese(self):
        self.host.smi_code = 9
        self.host.smi_raw = "NVIDIA-SMI 无法运行，因为无法与驱动程序通信。\r\n".encode("gbk")
        result = self.only()
        self.assertIn("exit code 9", result.problems[0])
        self.assertIn("无法与驱动程序通信", result.problems[0])
        self.assertIsInstance(result.gpus[0].vram_free_mb, Unknown)

    def test_tool_hangs(self):
        self.host.smi_hangs = True
        result = self.only()
        self.assertIn("did not answer", result.problems[0])
        self.assertEqual(result.gpus[0].name, "NVIDIA GeForce RTX 5080")

    def test_a_slow_tool_has_no_more_time_for_three_questions_than_for_one(self):
        now = [0.0]

        def run(argv, timeout):
            now[0] += min(1.25, timeout)
            if timeout < 1.25:
                raise subprocess.TimeoutExpired(argv, timeout)
            return FakeHost.run(self.host, argv, timeout)

        with mock.patch.object(self.host, "run", run), mock.patch("time.monotonic", lambda: now[0]):
            card = graphics(self.host, timeout=3.0).gpus[0]
        self.assertLessEqual(now[0], 3.0)
        self.assertEqual((card.vram_total_mb, card.compute_capability), (16303, "12.0"))

    def test_nothing_can_be_read(self):
        self.host.broken = {"adapters"}
        self.host.smi = None
        self.assertIsInstance(graphics(self.host), Unknown)

    def test_a_real_slow_command_is_killed(self):
        begun, really = [], subprocess.Popen
        with mock.patch.object(subprocess, "Popen", lambda *words, **more: begun.append(really(*words, **more)) or begun[-1]), self.assertRaises(subprocess.TimeoutExpired) as raised:
            Host.run(self.host, [sys.executable, "-c", "import time; time.sleep(60)"], 0.5)
        self.assertEqual(raised.exception.timeout, 0.5)
        self.assertNotEqual(begun[0].wait(20), 0, "it did not end by itself")

    def test_build_table_limits(self):
        tags = lambda cc: [b.tag for b in torch_builds(cc, "999", "win32")]
        self.assertNotIn("cu126", tags(12.0))
        self.assertNotIn("cu128", tags(6.1))
        self.assertIn("cu126", tags(8.9))


class Shortcuts(unittest.TestCase):
    def link(self, path: bytes, rest: bytes = b"") -> bytes:
        """As Windows writes it when its code page has every letter of the path."""
        header = bytearray(76)
        header[:4] = b"L\0\0\0"
        struct.pack_into("<I", header, 20, 0x02)
        info = struct.pack("<7I", 0x1C + len(path) + len(rest) + 2, 0x1C, 1, 0, 0x1C, 0, 0x1C + len(path) + 1)
        return bytes(header) + info + path + b"\0" + rest + b"\0"

    def test_a_target_is_read_in_the_code_page_of_this_computer(self):
        for page, path in ((936, "D:\\图片\\Underlight.bat"), (932, "D:\\絵\\Underlight.bat"), (949, "D:\\그림\\Underlight.bat"), (950, "D:\\畫圖\\Underlight.bat")):
            windows = SimpleNamespace(kernel32=SimpleNamespace(GetACP=lambda: page))
            with self.subTest(page), mock.patch("os.name", "nt"), mock.patch("ctypes.windll", windows, create=True):
                self.assertEqual(targets(self.link(path.encode(f"cp{page}"))), [path])

    def test_a_target_in_a_folder_that_is_shared_is_read_to_its_end(self):
        for share in (b"D:\\AI\\", b"D:\\AI"):
            self.assertEqual(targets(self.link(share, b"desk\\Underlight.bat")), ["D:\\AI\\desk\\Underlight.bat"])


class Versions(Case):
    def test_a_version_is_a_short_word_that_begins_with_a_digit(self):
        file = self.root / "version.py"
        for written, version in (
            (b'__version__ = "0.49.0"\n', "0.49.0"), (b"import x\n__version__: str = '2.14.0a0+git1f2e.nv26.1'\r\n", "2.14.0a0+git1f2e.nv26.1"), (b'\xff\xfe\n__version__ = "0.49.0"', "0.49.0"),
            (b"", ""), (b'__version__ = "0.49.0', ""), (b'__version__ = "0.49\nof today"', ""), (b'__version__ = "<b>1</b>"', ""), (b'__version__ = "newest"', ""), (b'__version__ = "' + b"9" * 5000 + b'"', ""),
        ):
            file.write_bytes(written)
            self.assertEqual(version_in(file), version, written[:40])
        self.assertEqual((version_in(self.root), version_in(self.root / "none.py")), ("", ""))

    def test_a_file_of_nothing_but_lines_is_read_at_once(self):
        write(self.root / "pyvenv.cfg", "\n" * 100_000 + "home = x")
        began = time.monotonic()
        self.assertIsInstance(environment.python_version(self.root), Unknown)
        self.assertLess(time.monotonic() - began, 2)


class Installs(Case):
    def test_portable(self):
        package = self.host.drive / "AI" / "ComfyUI_windows_portable"
        code = comfy_code(package / "ComfyUI")
        embedded(package / "python_embeded")
        model(code / "models" / "checkpoints" / "a.safetensors", 1000)
        model(code / "models" / "loras" / "b.gguf", 24)
        write(code / "models" / "checkpoints" / "readme.txt", "not a model")
        found = self.one_install()
        self.assertEqual((found.kind, found.folder), ("portable", self.shown(package)))
        self.assertEqual((found.comfyui_version, found.python_version, found.torch_version), ("0.49.0", "3.13", "2.11.0+cu128"))
        self.assertEqual((found.models.files, found.models.bytes, found.models.complete), (2, 1024, True))

    def test_one_whose_files_are_still_being_unpacked_is_none_yet(self):
        chosen = self.host.drive / "Drawing"
        comfy_code(chosen / "ComfyUI_windows_portable" / "ComfyUI")
        embedded(chosen / "ComfyUI_windows_portable" / "python_embeded")
        mark = write(chosen / "_setup" / "unpacking")
        self.assertEqual((), look(host=self.host).comfyui.installs)
        mark.unlink()
        self.assertEqual(self.one_install().folder, self.shown(chosen / "ComfyUI_windows_portable"))

    def test_one_right_in_a_folder_does_not_hide_the_others_beside_it(self):
        code = comfy_code(self.host.drive / "AI" / "ComfyUI")
        package = self.host.drive / "AI" / "ComfyUI_windows_portable"
        comfy_code(package / "ComfyUI")
        embedded(package / "python_embeded")
        self.assertEqual({i.folder for i in look(host=self.host).comfyui.installs}, {self.shown(code), self.shown(package)})

    def test_aki(self):
        package = self.host.drive / "ComfyUI-aki-v3"
        comfy_code(package / "ComfyUI", "0.30.2")
        embedded(package / "python")
        write(package / "绘世启动器.exe")
        found = self.one_install()
        self.assertEqual((found.kind, found.folder, found.comfyui_version), ("aki", self.shown(package), "0.30.2"))
        self.assertEqual(found.torch_version, "2.11.0+cu128")

    def test_git_clone_with_shared_models(self):
        code = comfy_code(self.host.drive / "code" / "ComfyUI")
        (code / ".git").mkdir()
        venv(code / ".venv")
        shared = self.host.drive / "shared"
        for name in ("checkpoints", "loras", "vae", "clip"):
            model(shared / name / f"{name}.safetensors", 10)
        model(shared / "not-listed" / "x.safetensors", 10)
        write(code / "extra_model_paths.yaml", (
            "# comment\ncomfyui:\n    base_path: %s\n    is_default: true\n    checkpoints: checkpoints/\n"
            "    loras: |\n        loras\n        vae\n    clip: clip  # trailing\n    custom_nodes: not-listed\n"
        ) % shared.as_posix())
        found = self.one_install()
        self.assertEqual((found.kind, found.python_version), ("git", "3.12.11"))
        self.assertEqual(found.models.files, 4)
        self.assertEqual(found.model_folders, (self.shown(shared),))
        self.assertEqual(len(extra_model_paths(code / "extra_model_paths.yaml")), 4)

    def test_stability_matrix(self):
        library = self.host.drive / "StabilityMatrix" / "Data"
        write(library / ".sm-portable")
        write(library / "settings.json", json.dumps({"InstalledPackages": [
            {"PackageName": "ComfyUI", "LibraryPath": "Packages\\ComfyUI"},
            {"PackageName": "forge", "LibraryPath": "Packages\\forge"},
        ]}))
        code = comfy_code(library / "Packages" / "ComfyUI")
        venv(code / "venv")
        model(library / "Models" / "StableDiffusion" / "m.ckpt", 7)
        found = self.one_install()
        self.assertEqual((found.kind, found.torch_version, found.models.bytes), ("stability_matrix", "2.10.0+cu130", 7))

    def test_pinokio(self):
        home = self.host.drive / "tools" / "pk-home"
        code = comfy_code(home / "api" / "comfy.git" / "app")
        venv(code / "env")
        write(self.host.folders.home / ".pinokio" / "config.json", json.dumps({"home": str(home)}))
        found = self.one_install()
        self.assertEqual((found.kind, found.python_version), ("pinokio", "3.12.11"))

    def test_old_desktop_app(self):
        data = self.host.drive / "painting" / "comfy-data"
        venv(data / ".venv")
        model(data / "models" / "vae" / "v.pt", 5)
        code = comfy_code(self.host.folders.localappdata / "Programs" / "ComfyUI" / "resources" / "ComfyUI", "0.19.5")
        config = self.host.folders.appdata / "ComfyUI"
        write(config / "config.json", json.dumps({"basePath": str(data), "installState": "installed"}))
        model(self.host.drive / "more" / "loras" / "l.safetensors", 3)
        write(config / "extra_models_config.yaml", f"extra:\n  base_path: {self.host.drive / 'more'}\n  loras: loras\n")
        found = self.one_install("desktop_legacy")
        self.assertEqual(found.folder, self.shown(data))
        self.assertEqual(found.code_folder, self.shown(code))
        self.assertEqual((found.comfyui_version, found.torch_version, found.models.files), ("0.19.5", "2.10.0+cu130", 2))

    def test_new_desktop_app(self):
        place = self.host.drive / "x" / "y" / "z" / "first"
        code = comfy_code(place / "ComfyUI")
        venv(code / ".venv")
        shared = self.host.drive / "Shared" / "models"
        model(shared / "checkpoints" / "s.safetensors", 11)
        data = self.host.folders.appdata / "Comfy Desktop"
        write(data / "installations.json", json.dumps([
            {"id": "1", "sourceId": "standalone", "installPath": str(place), "useSharedModels": True},
            {"id": "2", "sourceId": "cloud", "installPath": ""},
        ]))
        write(data / "settings.json", json.dumps({"modelsDirs": [str(shared)]}))
        found = self.one_install()
        self.assertEqual((found.kind, found.folder, found.models.bytes), ("desktop", self.shown(place), 11))
        self.assertEqual(found.found_by, ("desktop app list",))

    def test_shortcut_reaches_a_deep_folder(self):
        package = self.host.drive / "a" / "b" / "c" / "d" / "paint"
        comfy_code(package / "ComfyUI")
        embedded(package / "python_embeded")
        launcher = write(package / "run.bat")
        self.assertEqual(look(host=self.host).comfyui.installs, ())
        path = self.host.folders.desktops[0] / "画画.lnk"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(lnk(str(launcher)))
        self.assertEqual(targets(path.read_bytes()), [str(launcher)])
        self.assertEqual(self.one_install().found_by, ("shortcut",))

    def test_our_own_shortcut_leads_to_the_comfyui_beside_its_target(self):
        chosen = self.host.drive / "a" / "b" / "c" / "d" / "e" / "做图 desk"
        comfy_code(chosen / "ComfyUI_windows_portable" / "ComfyUI")
        embedded(chosen / "ComfyUI_windows_portable" / "python_embeded")
        start = write(chosen / "Underlight.bat")
        path = self.host.folders.desktops[0] / "Underlight Sketchiii.lnk"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(lnk(str(start)))
        self.assertEqual(self.one_install().folder, self.shown(chosen / "ComfyUI_windows_portable"))

    def test_running_portable_with_relative_script(self):
        package = self.host.drive / "a" / "b" / "c" / "d" / "p"
        comfy_code(package / "ComfyUI")
        python = embedded(package / "python_embeded") / "python.exe"
        argv = (str(python), "-s", "ComfyUI\\main.py", "--listen", "192.0.2.9", "--port", "8290")
        self.host.running = [Process(10, "python.exe", str(python), argv)]
        result = look(host=self.host)
        self.assertEqual([(s.port, s.folder) for s in result.comfyui.servers], [(8290, self.shown(package))])
        self.assertEqual(result.comfyui.installs[0].running_ports, (8290,))
        self.assertNotIn("192.0.2.9", result.to_json())

    def test_running_service_with_its_own_environment(self):
        code = comfy_code(self.host.drive / "svc" / "a" / "b" / "c" / "core")
        env = venv(self.host.drive / "svc" / "env-1")
        base = write(self.root / "uv" / "python.exe")
        outer = Process(20, "python.exe", str(env / "Scripts" / "python.exe"), (str(env / "Scripts" / "python.exe"), "main.py"))
        inner = Process(21, "python.exe", str(base), outer.argv)
        self.host.running = [outer, inner]
        self.host.cwds = {20: str(code), 21: str(code)}
        self.host.blind = 2
        result = look(host=self.host).comfyui
        self.assertEqual([s.port for s in result.servers], [8188])
        self.assertEqual((result.installs[0].torch_version, result.uninspected_processes), ("2.10.0+cu130", 2))

    def test_other_python_programs_are_not_servers(self):
        write(self.host.drive / "web" / "main.py")
        exe = str(self.root / "py" / "python.exe")
        self.host.running = [Process(1, "python.exe", exe, (exe, str(self.host.drive / "web" / "main.py")))]
        self.assertEqual(look(host=self.host).comfyui.servers, ())

    def test_off_limits_folders_are_never_entered(self):
        comfy_code(self.host.drive / "nsfw-stuff" / "ComfyUI")
        code = comfy_code(self.host.drive / "ComfyUI")
        model(code / "models" / "loras" / "NSFW" / "hidden.safetensors", 9)
        model(code / "models" / "loras" / "ok.safetensors", 4)
        found = self.one_install()
        self.assertEqual((found.models.files, found.models.bytes), (1, 4))

    def test_shared_files_counted_once_in_total(self):
        shared = self.host.drive / "shared"
        model(shared / "m.safetensors", 8)
        for name in ("ComfyUI-one", "ComfyUI-two"):
            code = comfy_code(self.host.drive / name)
            write(code / "extra_model_paths.yaml", f"s:\n  checkpoints: {shared}\n")
        result = look(host=self.host).comfyui
        self.assertEqual([i.models.files for i in result.installs], [1, 1])
        self.assertEqual((result.unique_models.files, result.unique_models.bytes), (1, 8))


class Clients(Case):
    def clients(self):
        return {c.id: c for c in look(host=self.host).ai_clients}

    def test_program_settings_or_nothing(self):
        home, local = self.host.folders.home, self.host.folders.localappdata
        write(home / ".codex" / "config.toml", "token = SECRET-VALUE")
        write(local / "Programs" / "cursor" / "Cursor.exe")
        write(home / ".cursor" / "mcp.json", "{ broken SECRET-VALUE")
        found = self.clients()
        self.assertEqual((found["codex"].found, found["cursor"].found, found["qoder"].found), ("settings_only", "program", "no"))
        self.assertEqual((found["cursor"].mcp_config.path, found["cursor"].mcp_config.exists), (self.shown(home / ".cursor" / "mcp.json"), True))
        self.assertFalse(found["cursor"].skills_folder.exists)
        self.assertNotIn("SECRET-VALUE", look(host=self.host).to_json())
        self.assertEqual(len(found), len(clients.TABLE["clients"]))

    def test_packaged_claude_desktop(self):
        package = self.host.folders.localappdata / "Packages" / "Claude_abc"
        package.mkdir(parents=True)
        found = self.clients()["claude_desktop"]
        self.assertEqual(found.found, "program")
        self.assertIn("Claude_abc", found.mcp_config.path)
        self.assertFalse(found.mcp_config.exists)

    def test_vscode_needs_copilot(self):
        install = self.host.drive / "Microsoft VS Code"
        write(install / "Code.exe")
        self.host.registry[("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\code")] = {
            "DisplayName": "Microsoft Visual Studio Code (User)", "InstallLocation": str(install)}
        self.assertNotEqual(self.clients()["vscode_copilot"].found, "program")
        (install / "0ab1" / "resources" / "app" / "extensions" / "copilot").mkdir(parents=True)
        self.assertEqual(self.clients()["vscode_copilot"].found, "program")


class Whole(Case):
    def test_memory_system_and_troubles(self):
        registry = self.host.registry
        registry[("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management")] = {
            "PagingFiles": ["?:\\pagefile.sys"], "ExistingPageFiles": ["\\??\\C:\\pagefile.sys"]}
        registry[("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")] = {
            "ProxyEnable": 1, "ProxyServer": "198.51.100.3:7890"}
        registry[("HKCU", r"Software\Microsoft\OneDrive\Accounts\Business1")] = {
            "UserFolder": str(self.host.drive / "cloud")}
        target = self.host.drive / "cloud" / "我的 画" / ("x" * 90)
        result = look(target, host=self.host)
        self.assertEqual((result.memory.ram_total_mb, result.memory.commit_limit_mb), (16384, 40960))
        self.assertEqual((result.memory.page_file.managed_by, result.memory.page_file.drives, result.memory.page_file.size_mb), ("system", ("C:",), 24576))
        self.assertEqual((result.system.release, result.system.proxy_set), ("11", True))
        kinds = {(t.kind, t.where) for t in result.troubles}
        for kind in ("non_ascii_path", "space_in_path", "onedrive", "long_path"):
            self.assertIn((kind, "target"), kinds)
        self.assertIn(("non_ascii_path", "user folder"), kinds)
        self.assertIn("low_disk", {t.kind for t in result.troubles})
        self.assertIn("proxy_set", {t.kind for t in result.troubles})
        self.assertNotIn("198.51.100.3", result.to_json())
        self.assertNotIn("7890", result.to_json())

    def test_no_false_alarms(self):
        result = look(min_free_gb=5, host=self.host)
        self.assertEqual({t.where for t in result.troubles}, {"user folder"})

    def test_each_probe_fails_alone(self):
        self.host.broken = {"memory", "drives", "processes", "registry"}
        result = look(host=self.host)
        self.assertIsInstance(result.memory, Unknown)
        self.assertIn("memory", result.memory.reason)
        self.assertIsInstance(result.disks, Unknown)
        self.assertIsInstance(result.comfyui.servers, Unknown)
        self.assertEqual(result.graphics.gpus[0].vram_total_mb, 16303)
        self.assertEqual(len(result.ai_clients), len(clients.TABLE["clients"]))
        json.loads(result.to_json())

    def test_one_drive_that_does_not_answer_its_type(self):
        self.host.broken = {"rotational"}
        disk = look(host=self.host).disks[0]
        self.assertIsInstance(disk.kind, Unknown)
        self.assertEqual(disk.free_gb, 12.0)

    def test_no_word_of_the_report_is_a_name_people_have_on_a_rented_computer(self):
        self.assertNotIn('"root"', look(host=self.host).to_json())

    def test_a_stuck_probe_does_not_hold_up_the_rest(self):
        self.host.slow = {"memory"}
        self.addCleanup(self.host.goes_on.set)
        through, troubles = threading.Event(), survey.troubles
        clock = mock.Mock(monotonic=lambda: time.monotonic() + 1000 * through.is_set())
        # The time is over as soon as the others have answered.
        with mock.patch.object(survey, "time", clock), mock.patch.object(survey, "troubles", lambda *given: (troubles(*given), through.set())[0]):
            result = look(host=self.host, seconds=30)
        self.assertIn("did not finish", result.memory.reason)
        self.assertNotIsInstance(result.graphics, Unknown)

    def test_privacy(self):
        home = self.host.folders.home
        code = comfy_code(home / "Documents" / "ComfyUI")
        write(code / "extra_model_paths.yaml", (
            f"a:\n  checkpoints: {self.host.drive / 'OneDrive - Acme Studio' / 'someone@example.com'}\n"
            f"  loras: {self.host.drive / COMPUTER / USER}\n"))
        for folder in (self.host.drive / "OneDrive - Acme Studio" / "someone@example.com", self.host.drive / COMPUTER / USER):
            model(folder / "m.pt", 1)
        result = look(home / "new one", host=self.host)
        text = result.to_json() + repr(result)
        for secret in (USER, "画师", "Mika", COMPUTER, "someone@example.com", "Acme"):
            self.assertNotIn(secret, text)
        folders = {Path(i.folder).as_posix() for i in result.comfyui.installs}
        self.assertEqual(folders, {"~/Documents/ComfyUI"})

    def test_who_set_the_page_file_is_told_also_to_a_person_called_user(self):
        self.host.identity = lambda: ("User", COMPUTER)
        self.host.registry[("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management")] = {
            "PagingFiles": ["C:\\pagefile.sys 4096 8192"]}
        self.assertEqual(look(host=self.host).memory.page_file.managed_by, "user")

    def test_redactor_leaves_versions_alone(self):
        redactor = Redactor([Path("C:/Users/you")], "you", "pc")
        self.assertEqual(redactor.text("32.0.16.3020"), "32.0.16.3020")
        self.assertEqual(redactor.text("young and yours"), "young and yours")
        self.assertEqual(redactor.text("C:\\Users\\you\\x"), "~\\x")
        self.assertEqual(redactor.text("D:/Users/example/x"), "D:/Users/<user>/x")


class Report(Case):
    def test_it_starts_as_its_help_says_also_with_the_python_of_the_portable(self):
        # That Python is isolated: it finds nothing in the folder it is started in.
        pack = Path(machine.__file__).resolve().parents[1]
        done = subprocess.run([sys.executable, "-I", "-B", "machine", "--help"], cwd=pack, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("usage: python machine ", done.stdout)


class LinuxMemory(unittest.TestCase):
    def test_what_was_promised_counts_only_where_linux_keeps_to_its_limit(self):
        info = "MemTotal: 100 kB\nMemFree: 10 kB\nMemAvailable: 40 kB\nSwapFree: 5 kB\nCommitLimit: 90 kB\nCommitted_AS: 70 kB\n"
        for rule, free in (("0", 45), ("1", 45), ("2", 20)):
            with mock.patch.object(Path, "read_text", autospec=True, side_effect=lambda path, *_, **__: info if path.name == "meminfo" else f"{rule}\n"):
                self.assertEqual(PosixHost().memory(), MemoryNumbers(100 * 1024, 40 * 1024, 90 * 1024, free * 1024), rule)


class ThisComputer(unittest.TestCase):
    def test_runs_in_time_and_names_nobody(self):
        until, really, began = {}, survey._Probe.result, time.monotonic()

        def waited(probe, deadline):
            until[probe.what] = deadline - max(began + 9, time.monotonic())
            return really(probe, deadline)

        with mock.patch.object(survey._Probe, "result", waited):
            result = look()
        self.assertIn("possible problems", until)
        self.assertLess(max(until.values()), 1, "nobody is waited for any longer than ten seconds, and the last one, who begins after the others, for a moment")
        self.assertIsInstance(result, machine.Machine)
        text = result.to_json().lower()
        json.loads(text)
        user, computer = machine.survey.this_host().identity()
        for name in (user, computer, str(Path.home()), str(Path.home()).replace("\\", "\\\\")):
            if len(name) >= 3:
                self.assertNotIn(name.lower(), text)


if __name__ == "__main__":
    unittest.main()
