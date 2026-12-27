"""What a page tells its reader to do can be done: its links lead somewhere, its files and folders are there, its commands know their words, and the page in another language says the same."""
import re
import sys
from collections.abc import Iterator
from functools import cache
from pathlib import Path

from source import ROOT, files, name

sys.path.insert(0, str(ROOT / "tools"))

FENCE = re.compile(r"^([ \t]*)(```+|~~~+)([\w-]*)[^\n]*\n(.*?)^[ \t]*\2[ \t]*$", re.M | re.S)
SHELLS = {"sh", "bash", "shell", "console", "powershell", "ps1", "zsh", "bat", "cmd", ""}
SPAN = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
FLAG = re.compile(r"(?<![\w-])(--[a-z][\w-]+)")
PLACE = re.compile(r"[<>*{}$|…]|\.\.\.|^~|^/|:|\s|^http|YOUR|YYYY")
MADE = {"node_modules", ".venv", "venv", "target", "dist", "build", "out", "output", "outputs", "runs", "custom_nodes", "models", "input", "user", "temp", ".state"}
KNOWN = {"cwc": ("lab/cwc/src/cwc", "underlight/canvas/cwc"), "underlight": ("underlight",), "gpt_curator": ("lab/gpt-curator/gpt_curator",), "gpt-curator": ("lab/gpt-curator/gpt_curator",)}


@cache
def said_in(folder: str) -> str:
    """Every word a program knows: its own source, and what lies beside it."""
    return "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in files(folder if folder.endswith((".py", ".sh", ".ps1", ".mjs", ".bat")) else f"{folder}/*.py"))


def homes(page: Path) -> list[Path]:
    """Where a reader of the page may stand: beside it, in any folder above, or in the skill it belongs to."""
    return [page.parent, *(up for up in page.parents if up == ROOT or up.is_relative_to(ROOT))]


def program(line: str, stands: list[Path]) -> tuple[str, str]:
    """The source of the program of a command, or why there is none."""
    words = line.split()
    for at, word in enumerate(words):
        if word in {"-m"} and at and words[at - 1].startswith(("python", "py", "uv")) and at + 1 < len(words):
            module = words[at + 1].split(".")[0]
            own = words[at + 1].replace(".", "/")
            if (ROOT / own).with_suffix(".py").is_file():
                return f"{own}.py", ""
            return (KNOWN[module][-1] if module == "underlight" else KNOWN[module][0], "") if module in KNOWN else ("", "")
        if re.search(r"\.(py|sh|ps1|mjs)$", word) and not PLACE.search(word):
            path = next((up / word for up in stands if (up / word).is_file()), None)
            if path:
                return name(path.resolve()), ""
            ours = "/" in word and any((up / word.split("/")[0]).is_dir() for up in stands) or bool(files(f"*/{Path(word).name}"))
            return "", f"`{word}` is not there" if ours and stands else ""
    return (KNOWN[words[0]][0], "") if words and words[0] in KNOWN else ("", "")


@cache
def operations() -> dict[str, set[str]]:
    """Every operation of the desk with its arguments, out of the page that served.py writes."""
    text = (ROOT / "tools/guards/types/served.d.ts").read_text(encoding="utf-8").partition("interface InATerminal")[2]
    return {found[1]: {*re.findall(r"(\w+)\??:", found[2])} for found in re.finditer(r"^    (\w+): \{(.*?)\}$", text, re.M)}


def asked_of_the_desk(command: str) -> Iterator[str]:
    words = re.sub(r"[\"'][^\"']*[\"']", "x", command).split()
    at = next((at for at, word in enumerate(words) if word.endswith("cli.py") or word == "underlight" and at and words[at - 1] == "-m"), len(words)) + 1
    if at >= len(words) or not re.fullmatch(r"[a-z_]+", words[at]) or words[at] in {"mcp", "help", "serve"}:
        return
    if words[at] not in operations():
        yield f"the desk has no operation `{words[at]}`"
        return
    for flag in FLAG.findall(" ".join(words[at + 1:]).split("|")[0]):
        if flag[2:].replace("-", "_") not in operations()[words[at]] | {"help", "json", "language", "lang"}:
            yield f"`{words[at]}` takes no `{flag}`"


def commands(text: str) -> Iterator[tuple[int, str]]:
    for block in FENCE.finditer(text):
        if block[3].lower() in SHELLS:
            line = text.count("\n", 0, block.start()) + 2
            joined = re.sub(r"[ \t]*[\\`][ \t]*\n[ \t]*", lambda _: " \0", block[4])
            for row in joined.split("\n"):
                yield line, re.sub(r"^\s*(?:\$|>|PS>)\s+", "", row.split(" #")[0]).replace("\0", "").strip()
                line += 1 + row.count("\0")
    bare = FENCE.sub(lambda found: re.sub(r"[^\n]", "", found[0]), text)
    for span in SPAN.finditer(bare):
        if " " in span[1]:
            yield bare.count("\n", 0, span.start()) + 1, span[1]


def shape(text: str) -> dict[str, list[str] | int]:
    """What stays the same in every language: the commands, the headings by their depth, the rows of the tables and the points of the lists."""
    code = [re.sub(r"\s+#.*$", "", line).strip() for block in FENCE.finditer(text) if block[3].lower() in SHELLS - {""} for line in block[4].split("\n")]
    bare = FENCE.sub("", text)
    return {
        "commands": [line for line in code if line and not line.startswith("#")],
        "headings": [found[0].strip() for found in re.finditer(r"^#{1,6} ", bare, re.M)],
        "rows of tables": len(re.findall(r"^\s*\|", bare, re.M)),
        "points of lists": len(re.findall(r"^\s*(?:[-*]|\d+\.) ", bare, re.M)),
    }


def twins() -> Iterator[tuple[Path, Path]]:
    for page in files("*.md"):
        first = page.with_name(re.sub(r"\.(zh-CN|zh-TW|ja|ko)\.md$", ".md", page.name)) if "zh" not in page.parent.name else page.parent.parent / "en" / page.name
        if first != page and first.is_file():
            yield first, page


def found(root: Path) -> list[tuple[str, int, str]]:
    from release_check import check_relative_links

    wrong = []
    for told in check_relative_links(root, [name(page) for page in files("*.md")]):
        page, _, said = told.partition(": ")
        wrong.append((page, 1, said))
    for page in files("*.md"):
        text, stands = page.read_text(encoding="utf-8"), homes(page)
        for line, command in commands(text):
            if (step := re.match(r"cd ([\w./-]+)(?: && (.*))?$", command)) and not PLACE.search(step[1]):
                inside = [up / step[1] for up in stands if (up / step[1]).is_dir()]
                away = not inside
                if not inside and step[1].split("/")[0] not in MADE and any((up / step[1].split("/")[0]).exists() for up in stands):
                    wrong.append((name(page), line, f"there is no folder `{step[1]}` to go into"))
                stands = [] if away else [*inside, *stands]  # Into a folder that only the reader has.
                command = step[2] or ""
            source, why = program(command, stands)
            if why and stands and re.search(r"(?:^|\s)(?:python3?|py|bash|sh|node|uv run)\s", command):
                wrong.append((name(page), line, why))
            if source == "underlight/cli.py" or source == "underlight":
                wrong += [(name(page), line, told) for told in asked_of_the_desk(command)]
            elif source and not (" --test " in command and command.startswith("node ")):
                wrong += [(name(page), line, f"`{flag}` is no word of {source}") for flag in FLAG.findall(command.split(" | ")[0].split("&&")[0]) if flag not in said_in(source) and flag.replace("--no-", "--") not in said_in(source)]
        bare = FENCE.sub(lambda block: re.sub(r"[^\n]", "", block[0]), text)
        for span in SPAN.finditer(bare):
            word = span[1].rstrip("/")
            if re.match(r"\s+(?:in|of)\s+https?://", bare[span.end():]):
                continue
            if "/" in word and re.search(r"\.(py|js|mjs|json|css|md|yml|toml|sh|ps1|html)$", word) and not PLACE.search(word) and word.split("/")[0] not in MADE:
                if not any((up / word).exists() for up in stands) and any((up / word.split("/")[0]).is_dir() for up in stands):
                    wrong.append((name(page), bare.count("\n", 0, span.start()) + 1, f"`{span[1]}` is not there"))
    for first, page in twins():
        ours, theirs = shape(first.read_text(encoding="utf-8")), shape(page.read_text(encoding="utf-8"))
        wrong += [(name(page), 1, f"its {what} differ from {name(first)}: {difference(ours[what], theirs[what])}") for what in ours if ours[what] != theirs[what]]
    for page in files("*.md"):
        first, both, second = page.read_text(encoding="utf-8").partition("\n## 中文\n")
        if both:
            ours, theirs = shape(first), shape(second)
            wrong += [(name(page), 1, f"its two languages differ in their {what}: {difference(ours[what], theirs[what])}") for what in ("commands", "rows of tables", "points of lists") if theirs[what] and ours[what] != theirs[what]]
    return wrong


def difference(ours: list[str] | int, theirs: list[str] | int) -> str:
    if isinstance(ours, int) or isinstance(theirs, int):
        return f"{theirs} instead of {ours}"
    odd = next(((one, other) for one, other in zip([*ours, ""], [*theirs, ""]) if one != other), ("", ""))
    return f"{len(theirs)} instead of {len(ours)}, first `{odd[1][:80]}` instead of `{odd[0][:80]}`"
