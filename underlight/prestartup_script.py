"""ComfyUI runs this before it loads any node pack."""
import importlib.util
import os
import sys
from pathlib import Path


def _run(name: str, file: str, start: str) -> None:
    """Load one file by itself: the pack is no package yet. Whatever goes wrong here must not keep ComfyUI from starting. A piece of the pack may lack it."""
    if not Path(__file__).resolve().with_name(file.partition("/")[0]).is_dir():
        return
    try:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / file)
        module = sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        getattr(module, start)()
    except Exception as error:
        print(f"Underlight: {file} did not run: {error}")


_run("underlight_packs_at_start", "packs/at_start.py", "main")
# After the packs, whose folders it writes down. A second ComfyUI that only tries a pack must not write over the note of the real one.
if not os.environ.get("UNDERLIGHT_TRY"):
    _run("underlight_start_diary", "doctor/diary.py", "begin")
