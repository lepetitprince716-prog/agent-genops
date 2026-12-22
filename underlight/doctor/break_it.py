"""Break a bench on purpose, to see the doctor at work.

    python underlight/doctor/break_it.py                 what can be broken
    python underlight/doctor/break_it.py model_cut_short break it, say how to see it repaired, put it right with Enter
"""
import importlib.util
import sys
from pathlib import Path
from urllib.parse import urlsplit

PACK = Path(__file__).resolve().parents[1]


def main(words: list[str]) -> int:
    spec = importlib.util.spec_from_file_location("underlight", PACK / "__init__.py", submodule_search_locations=[str(PACK)])
    package = sys.modules["underlight"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    from underlight.doctor.faults import broken, faults

    if not words or words[0] not in faults:
        print("\n".join(f"{one.name:22} {one.about}" for one in faults.values()))
        return 0 if not words else 2
    with broken(words[0], _bench()) as one:
        say(one)
        input("\nPress Enter to put the bench right again. ")
    print("The bench is as it was." + (" Start ComfyUI again." if one.restart else ""))
    return 0


def say(one) -> None:
    python = Path(sys.executable)
    cli = f'"{python}" "{PACK / "cli.py"}"'
    print(f"\nBroken: {one.about}\n")
    if one.restart:
        print("Close ComfyUI and start it again; it shows from the next start on.\n")
    if one.code == "port_taken":
        print("Close ComfyUI first.\n")
    print("On the page   choose More, then This computer")
    print('In the chat   "Something is wrong with ComfyUI. Can you look?"')
    print(f"From outside  {cli} check_computer")
    print(f"              {cli} repair --id <the id it names>")


def _bench():
    from underlight.doctor.faults import Bench
    from underlight.hub import Call, places

    last = places.last_start()
    if last is None or "--base-directory" not in last.arguments or urlsplit(last.url).port in (None, 8188):
        raise SystemExit("This only breaks a bench: a ComfyUI started with --base-directory on a port other than 8188. Start one with this pack first.")
    base = Path(last.arguments[last.arguments.index("--base-directory") + 1])
    return Bench(Call("en", "shell", last.places, None), base / "custom_nodes")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
