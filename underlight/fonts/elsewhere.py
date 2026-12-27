"""Finds a size, a face or a line height that is written anywhere but here: `python underlight/fonts/elsewhere.py [file ...]`."""
import re
import sys
from collections.abc import Iterator
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parent
APART = {
    "underlight/setup/windows/Read first.html": "read before anything is installed, alone in its folder",
    "underlight/canvas/cwc/tools/": "looks at ComfyUI from outside",
    "underlight/setup/first_look/": "a program for whoever builds the pack",
    "underlight/cards/tour/": "a program for whoever builds the pack",
    "underlight/desk/page/lettering/draw.js": "letters on a picture, which have faces of their own",
    "underlight/desk/page/lettering/type.js": "letters on a picture, which have faces of their own",
    "underlight/editor/ruler/": "a program for whoever builds the pack",
}
OURS = set(re.findall(r"--(?!body\b|ul-letters\b)[\w-]+(?=:)", (HERE / "roles.css").read_text(encoding="utf-8")))
"""The names of roles.css, without those from before."""
KEPT = {"inherit", "initial", "unset", "0", "0px"}
FACES = re.compile(r"Segoe|YaHei|JhengHei|Yu Gothic|Malgun|PingFang|Hiragino|Noto Sans|Georgia|Arial|Consolas|Cascadia|Menlo|Marker\b|\bDesk (?:Pen|Hand|Book|Figures|Digits)|\b(?:sans-serif|monospace|system-ui|ui-[\w-]+|cursive)\b")
STYLE = re.compile(r"(?<![\w-])(font|font-size|font-family|line-height)\s*:\s*([^;}`\"\n]+)")
SCRIPT = [
    re.compile(r"\b(fontSize|fontFamily|lineHeight)\b\s*[:=]\s*(?![=>])([^,;})\n]+)"),
    re.compile(r"\.(font)\s*=\s*(?!=)([^;\n]+)"),
    re.compile(r"\b(font-size|font-family)=[\"']([^\"']+)"),
]


def rows(text: str) -> str:
    """Without comments, every line where it was."""
    return re.sub(r"/\*.*?\*/|<!--.*?-->", lambda found: "\n" * found[0].count("\n"), text, flags=re.S)


def written_out(value: str) -> bool:
    """Whether a value of a style says more than a name of ours."""
    value = value.replace("!important", "").strip()
    names = re.findall(r"var\(\s*(--[\w-]+)", value)
    rest = re.sub(r"var\(\s*--[\w-]+\s*\)", "", value).strip()
    return not (value in KEPT or names and not rest and set(names) <= OURS)


def in_file(path: Path) -> Iterator[tuple[int, str]]:
    text = rows(path.read_text(encoding="utf-8"))
    given = re.compile(r"\b(?:fontOf|sizeOf)\(|getComputedStyle|\bcss\(stack|^['\"]?\s*(?:inherit|0|)['\"]?$" + (r"|^`\$\{\w+$" if "sizeOf(" in text else ""))
    for number, line in enumerate(text.splitlines(), 1):
        found = [match[0] for match in STYLE.finditer(line) if written_out(match[2])]
        if path.suffix in (".js", ".mjs", ".html"):
            found += [match[0] for shape in SCRIPT for match in shape.finditer(line) if not given.search(match[2].strip())]
        rest = line
        for one in found:
            rest = rest.replace(one, "")
        found += [match[0] for match in FACES.finditer(rest)]
        yield from ((number, one.strip()) for one in found)


def files() -> list[Path]:
    kinds = (".css", ".js", ".mjs", ".html")
    places = [path for folder in (PACK, PACK.parent / "addons") for path in sorted(folder.rglob("*")) if path.suffix in kinds and "node_modules" not in path.parts]
    return [path for path in places if not path.is_relative_to(HERE) and not name(path).startswith(tuple(APART))]


def name(path: Path) -> str:
    inside = path.relative_to(PACK) if path.is_relative_to(PACK) else None
    return f"underlight/{inside.as_posix()}" if inside else path.relative_to(PACK.parent).as_posix()


def still() -> list[str]:
    """The files that may do it for now. An empty row between two lets several people take theirs out at once."""
    return [line for line in (HERE / "still.txt").read_text(encoding="utf-8").splitlines() if line]


if __name__ == "__main__":
    asked = [Path(given).resolve() for given in sys.argv[1:]] or files()
    for file in asked:
        for number, what in in_file(file):
            print(f"{name(file)}:{number}: {what}")
