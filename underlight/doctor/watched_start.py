"""Runs ComfyUI's main.py and writes down which pack's code runs: `python watched_start.py <note> <main.py> [arguments]`."""
import json
import os
import runpy
import sys


def main() -> None:
    note, script = sys.argv[1:3]
    sys.argv = sys.argv[2:]
    sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    sheet = open(note, "a", encoding="utf-8")
    last = ""

    def write(**step) -> None:
        sheet.write(json.dumps(step) + "\n")
        sheet.flush()

    def pack_of(path: str) -> str:
        folder_paths = sys.modules.get("folder_paths")
        known = getattr(folder_paths, "folder_names_and_paths", {}).get("custom_nodes", ([],))[0]
        for folder in known:
            root = os.path.normcase(os.path.abspath(folder)) + os.sep
            if os.path.normcase(os.path.abspath(path)).startswith(root):
                return os.path.abspath(path)[len(root):].split(os.sep)[0]
        return ""

    class Loaded(dict):
        """Stands in for the list ComfyUI keeps of packs that are through."""

        def __setitem__(self, name, folder) -> None:
            nonlocal last
            super().__setitem__(name, folder)
            if pack_of(folder) == last:
                last = ""
                write(pack="")

    def hear(event: str, facts: tuple) -> None:
        nonlocal last
        if event == "exec" and (pack := pack_of(getattr(facts[0], "co_filename", ""))) and pack != last:
            last = pack
            write(pack=pack)
            nodes = sys.modules.get("nodes")
            if type(getattr(nodes, "LOADED_MODULE_DIRS", None)) is dict:
                nodes.LOADED_MODULE_DIRS = Loaded(nodes.LOADED_MODULE_DIRS)

    sys.addaudithook(hear)
    try:
        runpy.run_path(script, run_name="__main__")
    except BaseException as error:
        # The first frame is this file, and it lies in a pack itself.
        packs, trace = [], error.__traceback__.tb_next
        while trace:
            packs.append(pack_of(trace.tb_frame.f_code.co_filename))
            trace = trace.tb_next
        guilty = [pack for pack in packs if pack]
        if isinstance(error, SystemExit) and error.code in (0, None) and not guilty:
            write(starts=True)
        else:
            said = f"it closes ComfyUI with sys.exit({error.code!r})" if isinstance(error, SystemExit) else f"{type(error).__name__}: {error}"
            write(pack=guilty[-1] if guilty else "", said=said[:300])
        raise


main()
