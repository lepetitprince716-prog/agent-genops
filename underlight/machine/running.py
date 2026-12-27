from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .host import Host, Process
from .paths import allowed, is_file, key


@dataclass(frozen=True)
class Running:
    port: int
    code: Path | None
    env: Path
    base: Path | None
    yaml_files: tuple[Path, ...]


def _option(argv: tuple[str, ...], name: str) -> list[str]:
    values: list[str] = []
    for i, arg in enumerate(argv):
        if arg.startswith(name + "="):
            values.append(arg.split("=", 1)[1])
        elif arg == name:
            for following in argv[i + 1 :]:
                if following.startswith("--"):
                    break
                values.append(following)
    return values


def env_root(executable: Path) -> Path:
    folder = executable.parent
    return folder.parent if folder.name.lower() in ("scripts", "bin") else folder


def _server(host: Host, process: Process) -> Running | None:
    script = next((a for a in process.argv[1:] if a.replace("\\", "/").rsplit("/", 1)[-1].lower() == "main.py"), None)
    if script is None or not process.name.lower().startswith("python"):
        return None
    executable = Path(process.exe)
    launcher = Path(process.argv[0])
    # a venv python may hand over to its base interpreter; the command line still names the venv
    env = env_root(executable)
    if launcher.is_absolute() and is_file(env_root(launcher) / "pyvenv.cfg"):
        env = env_root(launcher)
    cwd: str | None = None

    def absolute(text: str) -> Path | None:
        nonlocal cwd
        if os.path.isabs(text):
            return Path(os.path.normpath(text))
        cwd = cwd or host.working_dir(process.pid)
        return Path(os.path.normpath(os.path.join(cwd, text))) if cwd else None

    code = None
    found = absolute(script)
    if found is not None:
        code = found.parent
    else:
        # portable and desktop layouts start "ComfyUI\main.py" from the folder above the environment
        for parent in list(env.parents)[:2]:
            relative = Path(script.replace("\\", "/"))
            if is_file(parent / relative):
                code = Path(os.path.normpath(parent / relative)).parent
                break
    if code is not None and not (allowed(code) and is_file(code / "folder_paths.py")):
        return None
    if code is None and "comfy" not in f"{script} {process.exe}".lower():
        return None
    ports = _option(process.argv, "--port")
    base = _option(process.argv, "--base-directory")
    yaml_files = [absolute(v) for v in _option(process.argv, "--extra-model-paths-config")]
    return Running(
        port=int(ports[-1]) if ports and ports[-1].isdigit() else 8188,
        code=code,
        env=env,
        base=absolute(base[-1]) if base else None,
        yaml_files=tuple(p for p in yaml_files if p),
    )


def servers(host: Host) -> tuple[list[Running], int]:
    processes, blind = host.processes()
    found: dict[tuple[str, int], Running] = {}
    for process in processes:
        try:
            server = _server(host, process)
        except (OSError, ValueError):
            continue
        if server is None:
            continue
        ident = (key(server.code) if server.code else "", server.port)
        if ident not in found or is_file(server.env / "pyvenv.cfg"):
            found[ident] = server
    return list(found.values()), blind
