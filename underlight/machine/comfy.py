from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import shortcuts
from .environment import comfyui_version, has_python, python_version, torch_version
from .host import Host
from .installed import Program
from .model import Comfy, ComfyInstall, ComfyKind, ModelTotals, Server, Unknown
from .modelfiles import Counter, distinct, extra_model_paths, summarised
from .paths import allowed, entries, is_dir, is_file, key, read_json
from .running import Running, servers

_RANK = ("folder", "git", "portable", "aki", "pinokio", "stability_matrix", "desktop_legacy", "desktop")
_PROMISING = re.compile(r"comfy|stable.?diffusion|秋叶|绘世|^sd|^ai|[-_ ]ai$", re.I)
_VERY_PROMISING = re.compile(r"comfy|秋叶|绘世", re.I)
_SKIP = {
    "windows", "programdata", "system volume information", "recovery", "perflogs", "users", "node_modules",
    "windows.old", "msocache", "config.msi", "appdata", "__pycache__", "models",
}


@dataclass
class _Candidate:
    folder: Path
    kind: ComfyKind
    code: Path | None = None
    envs: list[Path] = field(default_factory=list)
    yaml_files: list[Path] = field(default_factory=list)
    model_folders: list[Path] = field(default_factory=list)
    ports: set[int] = field(default_factory=set)
    found_by: list[str] = field(default_factory=list)


PORTABLE = "ComfyUI_windows_portable"  # as ComfyUI's own archive calls it; our start file lies beside it


def is_code(folder: Path) -> bool:
    return is_file(folder / "main.py") and is_file(folder / "folder_paths.py") and is_dir(folder / "comfy")


def _aki_marks(folder: Path) -> bool:
    if re.search(r"comfyui[-_ ]?aki|秋叶", folder.name, re.I):
        return True
    return any(
        e.name == ".launcher" or (e.name.lower().endswith(".exe") and "启动器" in e.name) for e in entries(folder)
    )


def classify(folder: Path) -> tuple[Path, Path, ComfyKind] | None:
    """(install folder, code folder, kind) if `folder` is a ComfyUI or holds one directly."""
    code = next((c for c in (folder, folder / "ComfyUI", folder / "app") if is_code(c)), None)
    if code is None:
        return None
    parent = code.parent
    if is_file(parent.parent / "_setup" / "unpacking"):  # our installer has not laid all its files there yet
        return None
    nested = code.name.lower() == "comfyui"
    if is_dir(parent / "python_embeded"):
        return parent, code, "aki" if _aki_marks(parent) else "portable"
    if nested and _aki_marks(parent):
        return parent, code, "aki"
    if is_file(parent / ".comfyui-desktop-2") or is_file(code / ".comfy_environment"):
        return parent, code, "desktop"
    if _aki_marks(code):
        return code, code, "aki"
    return code, code, "git" if is_dir(code / ".git") else "folder"


class _Search:
    def __init__(self, host: Host, programs: list[Program], deadline: float) -> None:
        self.host = host
        self.programs = programs
        self.deadline = deadline
        self.complete = True
        self.found: dict[str, _Candidate] = {}
        self.libraries: set[str] = set()
        self.pinokio_homes: set[str] = set()

    def late(self) -> bool:
        if time.monotonic() > self.deadline:
            self.complete = False
            return True
        return False

    def _by_code(self, code: Path) -> _Candidate | None:
        return next((c for c in self.found.values() if c.code and key(c.code) == key(code)), None)

    def add(self, folder: Path, kind: ComfyKind, how: str, code: Path | None = None) -> _Candidate:
        ident = key(folder)
        candidate = self.found.get(ident)
        if candidate is None:
            candidate = self.found[ident] = _Candidate(folder, kind, code)
        elif _RANK.index(kind) > _RANK.index(candidate.kind):
            candidate.kind = kind
        candidate.code = candidate.code or code
        if how not in candidate.found_by:
            candidate.found_by.append(how)
        return candidate

    def consider(self, folder: Path, how: str, kind: ComfyKind | None = None) -> _Candidate | None:
        if not allowed(folder):
            return None
        known = self.found.get(key(folder)) or self._by_code(folder)
        if known:
            return self.add(known.folder, kind or known.kind, how)
        match = classify(folder)
        if match is None:
            return None
        root, code, found_kind = match
        known = self._by_code(code)
        if known:
            return self.add(known.folder, kind or known.kind, how)
        return self.add(root, kind or found_kind, how, code)

    def desktop_legacy(self) -> None:
        folders = self.host.folders
        data = folders.appdata / "ComfyUI"
        config = read_json(data / "config.json")
        base = config.get("basePath") if isinstance(config, dict) else None
        apps = [folders.localappdata / "Programs" / n for n in ("ComfyUI", "@comfyorgcomfyui-electron")]
        apps += [p.folder for p in self.programs if p.folder and p.name.lower().startswith("comfyui")]
        code = next((a / "resources" / "ComfyUI" for a in apps if is_code(a / "resources" / "ComfyUI")), None)
        if base and is_dir(Path(base)):
            candidate = self.add(Path(base), "desktop_legacy", "desktop app settings", code)
        elif code:
            candidate = self.add(code.parent.parent, "desktop_legacy", "desktop app", code)
        else:
            return
        candidate.yaml_files.append(data / "extra_models_config.yaml")

    def desktop(self) -> None:
        folders = self.host.folders
        shared: list[Path] = []
        records: list = []
        for name in ("Comfy Desktop", "comfyui-desktop-2"):
            data = folders.appdata / name
            settings = read_json(data / "settings.json")
            if isinstance(settings, dict):
                shared += [Path(p) for p in settings.get("modelsDirs") or [] if isinstance(p, str)]
            listing = read_json(data / "installations.json")
            if isinstance(listing, dict):
                listing = listing.get("installations")
            records += listing if isinstance(listing, list) else []
        for record in records:
            if not isinstance(record, dict) or record.get("sourceId") in ("cloud", "remote"):
                continue
            path = record.get("installPath")
            if not path or not is_dir(Path(path)):
                continue
            adopted = record.get("adoptedBaseDir") if record.get("adopted") else None
            match = classify(Path(path))
            if match is None and not adopted:
                continue
            managed = record.get("sourceId") in ("standalone", "comfybuilder") or bool(adopted)
            kind: ComfyKind = "desktop" if managed or match is None else match[2]
            code = match[1] if match else None
            candidate = self.add(Path(path) if managed or match is None else match[0], kind, "desktop app list", code)
            if adopted:
                candidate.envs.append(Path(adopted) / ".venv")
                candidate.model_folders.append(Path(adopted) / "models")
            if record.get("useSharedModels", True):
                candidate.model_folders += shared
            candidate.model_folders += [Path(p) for p in record.get("modelDirs") or [] if isinstance(p, str)]
        for root in (folders.localappdata / "Comfy-Desktop" / "ComfyUI-Installs", folders.home / "ComfyUI-Installs"):
            for entry in entries(root):
                candidate = self.consider(Path(entry.path), "desktop app folder", "desktop")
                if candidate and not candidate.model_folders:
                    candidate.model_folders += shared

    def stability_matrix(self) -> None:
        appdata = self.host.folders.appdata / "StabilityMatrix"
        listed = read_json(appdata / "library.json")
        if isinstance(listed, dict) and listed.get("LibraryPath"):
            self.library(Path(listed["LibraryPath"]))
        self.library(appdata)
        for program in self.programs:
            if program.folder and re.search(r"stability ?matrix", program.name, re.I):
                self.library(program.folder / "Data")

    def library(self, root: Path) -> None:
        if key(root) in self.libraries:
            return
        settings = read_json(root / "settings.json")
        if not isinstance(settings, dict):
            return
        self.libraries.add(key(root))
        for package in settings.get("InstalledPackages") or []:
            if not isinstance(package, dict) or "comfy" not in str(package.get("PackageName", "")).lower():
                continue
            relative = package.get("LibraryPath")
            if relative:
                folder = root / str(relative).replace("\\", "/")
                candidate = self.consider(folder, "Stability Matrix list", "stability_matrix")
                if candidate:
                    candidate.model_folders.append(root / "Models")

    def pinokio(self) -> None:
        folders = self.host.folders
        for config in (folders.home / ".pinokio" / "config.json", folders.appdata / "Pinokio" / "config.json"):
            data = read_json(config)
            if isinstance(data, dict) and data.get("home"):
                self.pinokio_home(Path(data["home"]))
        self.pinokio_home(folders.home / "pinokio")

    def pinokio_home(self, home: Path) -> None:
        if key(home) in self.pinokio_homes or not is_dir(home / "api"):
            return
        self.pinokio_homes.add(key(home))
        for app in entries(home / "api"):
            if self.late():
                return
            root = Path(app.path)
            for inner in (root, root / "app", root / "app" / "ComfyUI", root / "ComfyUI"):
                candidate = self.consider(inner, "Pinokio apps", "pinokio")
                if candidate and candidate.code:
                    candidate.envs += [candidate.code / "env", candidate.code.parent / "env", root / "env"]
                    break

    def registry(self) -> None:
        for program in self.programs:
            if program.folder and re.search(r"comfy|绘世|秋叶", program.name, re.I):
                self.consider(program.folder, "installed programs")

    def shortcuts(self) -> None:
        folders = self.host.folders
        pending = [(f, 0) for f in (*folders.desktops, *folders.start_menus)]
        while pending:
            folder, depth = pending.pop()
            for entry in entries(folder):
                if self.late():
                    return
                path = Path(entry.path)
                if entry.name.lower().endswith(".lnk"):
                    for target in shortcuts.read(path):
                        where = Path(target)
                        if not where.is_absolute() or target.startswith("\\\\") or not allowed(where):
                            continue
                        for place in (where, where.parent, where.parent / PORTABLE) if where.suffix else (where,):
                            self.consider(place, "shortcut")
                elif depth < 2 and is_dir(path):
                    pending.append((path, depth + 1))

    def scan(self) -> None:
        """Two levels below drive roots and the usual user folders; up to four where names are telling."""
        folders = self.host.folders
        queue = [(drive, 0, 2) for drive in self.host.fixed_drives()]
        for place in (folders.home, *folders.desktops[:1], folders.documents, folders.downloads):
            queue.append((place, 0, 2))
        visited: set[str] = set()
        position = 0
        while position < len(queue):
            folder, depth, limit = queue[position]
            position += 1
            for entry in entries(folder)[:400]:
                if self.late():
                    return
                name = entry.name.lower()
                if name in _SKIP or name.startswith(("$", ".", "_trash")):
                    continue
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    if getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400:
                        continue
                except OSError:
                    continue
                path = Path(entry.path)
                if key(path) in visited:
                    continue
                visited.add(key(path))
                if is_file(path / "Data" / ".sm-portable"):
                    self.library(path / "Data")
                    continue
                if name == "pinokio":
                    self.pinokio_home(path)
                    continue
                found = self.consider(path, "drive search")
                if found and key(found.folder) == key(path):  # others may lie beside one that is a folder further in
                    continue
                reach = limit
                if _VERY_PROMISING.search(name):
                    reach = max(limit, min(depth + 3, 4))
                elif depth == 1 and _PROMISING.search(name):
                    reach = max(limit, 3)
                if depth + 1 < reach:
                    queue.append((path, depth + 1, reach))

    def process(self, running: list[Running]) -> list[tuple[Running, _Candidate | None]]:
        matched = []
        for server in running:
            candidate = self.found.get(key(server.base)) if server.base else None
            if candidate is None and server.code is not None:
                candidate = self.consider(server.code, "running server")
            if candidate:
                if "running server" not in candidate.found_by:
                    candidate.found_by.append("running server")
                candidate.ports.add(server.port)
                candidate.envs.insert(0, server.env)
                candidate.yaml_files += server.yaml_files
                if server.base is not None:
                    candidate.model_folders.append(server.base / "models")
            matched.append((server, candidate))
        return matched


def _describe(candidate: _Candidate, counter: Counter) -> tuple[ComfyInstall, dict[str, int]]:
    folder, code = candidate.folder, candidate.code
    envs = list(candidate.envs)
    roots = ((code,) if code else ()) + (folder,)
    if code == folder and folder.name.lower() == "comfyui":
        roots += (folder.parent,)
    for root in roots:
        envs += [root / name for name in (".venv", "venv", "python_embeded", "python", "env", "standalone-env")]
    env = next((e for e in envs if allowed(e) and has_python(e)), None)

    models = list(candidate.model_folders) + [folder / "models"]
    yaml_files = list(candidate.yaml_files)
    if code:
        models.append(code / "models")
        yaml_files.append(code / "extra_model_paths.yaml")
    for yaml_file in yaml_files:
        models += extra_model_paths(yaml_file)
    counted = distinct(models)
    totals, files = counter.totals(counted)

    no_python = Unknown("no Python folder found for this install")
    no_code = Unknown("the program files were not found")
    install = ComfyInstall(
        kind=candidate.kind,
        folder=str(folder),
        code_folder=str(code) if code else no_code,
        comfyui_version=comfyui_version(code) if code else no_code,
        python_version=python_version(env) if env else no_python,
        torch_version=torch_version(env) if env else no_python,
        model_folders=tuple(str(p) for p in summarised(counted)),
        models=totals,
        running_ports=tuple(sorted(candidate.ports)),
        found_by=tuple(candidate.found_by),
    )
    return install, files


def find_comfy(host: Host, programs: list[Program], deadline: float) -> Comfy:
    """Searches for about two thirds of the time it has, then counts model files."""
    now = time.monotonic()
    search = _Search(host, programs, now + (deadline - now) * 0.65)
    running: list[Running] = []
    blind, process_problem = 0, None
    try:
        running, blind = servers(host)
    except Exception as error:
        process_problem = Unknown(f"the process list could not be read ({type(error).__name__})")

    def attempt(step) -> None:
        try:
            step()
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            search.complete = False

    for step in (search.desktop_legacy, search.desktop, search.stability_matrix, search.pinokio, search.registry):
        attempt(step)
    matched = search.process(running)
    for step in (search.shortcuts, search.scan):
        attempt(step)

    counter = Counter(deadline)
    installs, everything = [], {}
    # running and app-managed installs are counted first in case time runs out
    for candidate in sorted(search.found.values(), key=lambda c: (not c.ports, -_RANK.index(c.kind), key(c.folder))):
        install, files = _describe(candidate, counter)
        installs.append(install)
        everything.update(files)

    def where(server: Running, found: _Candidate | None) -> str | Unknown:
        if found:
            return str(found.folder)
        return str(server.code) if server.code else Unknown("its folder could not be worked out")

    reported = tuple(Server(s.port, where(s, f)) for s, f in sorted(matched, key=lambda m: m[0].port))
    return Comfy(
        installs=tuple(sorted(installs, key=lambda i: (not i.running_ports, key(i.folder)))),
        servers=process_problem or reported,
        uninspected_processes=blind,
        unique_models=ModelTotals(len(everything), sum(everything.values()), all(i.models.complete for i in installs)),
        search_complete=search.complete,
    )
