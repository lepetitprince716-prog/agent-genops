"""The double-click: opens the desk, starts ComfyUI first when it is closed, and offers the repair when that fails."""
import runpy
import sys
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("pack.py")))["opened"]()

from underlight.hub.client import Desk  # noqa: E402
from underlight.hub.texts import say  # noqa: E402
from underlight.setup.language import persons  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    language = persons()
    desk = Desk("page", language)
    print("\n  " + say(language, "setup.start.wait"), flush=True)
    name, given, waited = "open_desk", {}, 0
    while True:
        answer = desk.do(name, given)
        if answer["ok"]:
            result = answer["result"]
            if name == "open_desk" and "address" in result:
                return 0
            waited += name == "open_desk"
            for line in _lines(result):
                print("\n  " + line)
            if name == "open_desk":
                print("\n  " + say(language, "setup.start.longer"), flush=True)
            name, given = "open_desk", {}
            continue
        trouble = answer["trouble"]
        print("\n  " + trouble["say"])
        repair = next(iter(trouble["repairs"]), None)
        if repair is None:
            input("\n  " + say(language, "setup.start.close"))
            return 1
        input("\n  " + say(language, "setup.start.repair", what=repair["say"]))
        name, given = repair["do"], repair["with"]


def _lines(result: dict) -> list[str]:
    return [finding["say"] for finding in result.get("findings", []) if "say" in finding] + [result[key] for key in ("then", "say") if isinstance(result.get(key), str)]


sys.exit(main())
