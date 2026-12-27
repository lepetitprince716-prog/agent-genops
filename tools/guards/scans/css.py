"""The style sheets of the page and the editor: every name they use is given, every class they dress exists, and a class has one owner."""
import re
from collections import defaultdict
from collections.abc import Iterator
from functools import cache
from pathlib import Path

from source import files, name

COMMENT = re.compile(r"/\*.*?\*/", re.S)
STRING = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'|url\([^)]*\)")
CLASS = re.compile(r"\.(-?[a-zA-Z_][\w-]*)")
STATES = {"is", "on", "open", "off", "picked", "chosen", "said"}


def rules(text: str) -> Iterator[tuple[int, str, str, int]]:
    """Line, whole selector, the declarations and how deep it is nested."""
    blank = lambda found: re.sub(r"[^\n]", " ", found[0])  # noqa: E731
    text = STRING.sub(blank, COMMENT.sub(blank, text))
    stack: list[tuple[str, int, list[str]]] = []
    start = 0
    for at, letter in enumerate(text):
        if letter == "{":
            head = text[start:at].strip()
            stack.append((head, text.count("\n", 0, at) + 1, []))
            start = at + 1
        elif letter in ";}":
            if stack:
                stack[-1][2].append(text[start:at])
            start = at + 1
            if letter == "}" and stack:
                head, line, own = stack.pop()
                yield line, " ".join([*(up for up, _, _ in stack), head]), ";".join(own), len(stack)


@cache
def sheets() -> list[Path]:
    return files("underlight/**/*.css", "underlight/*.css")


@cache
def scripts() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in files("underlight/**/*.js", "underlight/**/*.html", "underlight/**/*.py", "underlight/**/*.mjs") if "canvas/cwc" not in name(path))


def found(root: Path) -> list[tuple[str, int, str]]:
    wrong: list[tuple[str, int, str]] = []
    written = scripts()
    words = {*re.findall(r"[\w-]+", written)}
    every = {path: path.read_text(encoding="utf-8") for path in sheets()}
    whole = "\n".join(every.values())
    given = {*re.findall(r"(--[\w-]+)\s*:", COMMENT.sub("", whole)), *re.findall(r"(--[\w-]+)", written), *re.findall(r"@property\s+(--[\w-]+)", whole)}
    used = {*re.findall(r"var\(\s*(--[\w-]+)", whole + written), *re.findall(r"['\"`](--[\w-]+)", written)}
    owners: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)
    for path, text in every.items():
        file, foreign = name(path), area(path) == "editor"  # There ComfyUI's own names are dressed too, and editor/test_look.py asks for ours.
        clean = COMMENT.sub(lambda found: re.sub(r"[^\n]", " ", found[0]), text)
        for match in re.finditer(r"var\(\s*(--[\w-]+)\s*\)", clean):
            if match[1] not in given and not ("--${" in written and match[1][2:] in words) and not foreign:
                wrong.append((file, clean.count("\n", 0, match.start()) + 1, f"{match[1]} is used and nobody gives it"))
        for line, selector, own, depth in rules(text):
            if selector.startswith(("@font-face", "@property")) or "@keyframes" in selector:
                continue
            for prop in re.findall(r"(?:^|;)\s*(--[\w-]+)\s*:", own):
                if prop not in used and not foreign:
                    wrong.append((file, line, f"{prop} is given and nobody uses it"))
            for one in {*CLASS.findall(selector)}:
                if one not in words and not foreign and not any(re.search(rf"[`'\" ]{re.escape(one[:cut + 1])}\$\{{", written) for cut, letter in enumerate(one) if letter == "-") and not any(f"}}{one[cut:]}" in written for cut, letter in enumerate(one) if letter == "-"):
                    wrong.append((file, line, f".{one} is dressed and nothing wears it"))
            names = [re.sub(r"\s*!important", "", prop).strip().split(":")[0].strip() for prop in own.split(";") if ":" in prop]
            values = [prop.split(":", 1)[1].strip() for prop in own.split(";") if ":" in prop]
            for prop in {one for one in names if names.count(one) > 1}:
                said = [value for one, value in zip(names, values) if one == prop]
                if len({*said}) < len(said):
                    wrong.append((file, line, f"{prop} is said twice with the same value"))
            for part in selector.split(","):
                if (bare := re.fullmatch(r"(?:@layer [\w.]+ )?\.([a-zA-Z][\w-]*)(?::[\w():-]+)?", part.strip())) and depth <= 1 and bare[1] not in STATES:
                    owners[(area(path), bare[1])].setdefault(file, line)
    for (_, one), where in owners.items():
        if len(where) > 1:
            first, *others = sorted(where)
            wrong += [(file, where[file], f".{one} has another owner in {first}: name the box around it, or give it a name of its own") for file in others]
    return wrong


def area(path: Path) -> str:
    """The page and the editor are two documents. A sheet that a tool lays into its own shadow is a world of its own."""
    return "editor" if "editor" in path.parts else "page"
