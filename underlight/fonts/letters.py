"""Which letters each cut file holds, which ones our texts want, and `faces.css`, which is made from the first."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parent
LANGUAGES = {"zh-Hans": "SC", "zh-Hant": "TC", "ja": "JP", "ko": "KR"}
OWN_NAME = {"zh-Hans": "简体中文", "zh-Hant": "繁體中文", "ja": "日本語", "ko": "한국어"}
"""How each language is called in the menu, whatever the page speaks."""
# What is set in the heavy step: titles, names of envelopes, cards and rulers, and whatever the main button of a sheet may say.
HEAVY = re.compile(
    r"(.*\.title(\..*)?|desk\.envelope\..*|desk\.own\.name|desk\.light|card\.\w+\.(card\.\w+|part\.\w+|name|result|anything|begins|first|next|again|pick|number|dial\..*)"
    r"|cards\.(dial|preset|setting)\..*|desk\.(draw\w*|again|redraw\w*|stop|copy|change_it|tell|save|never_mind|yes|no|first\.(start|fetch|look_again)|blank\.pick|ai\.(connect\w*|copy|finish)|use_\w+|task\.download|mine\.\w+|title\.\w+)"
    r"|(clip|solid|stage|lamp|colours|lettering|apart|beyond|cast|finish|grade|moved|strokes|wall|workshop|saving|circle|light|poster|drawings)\.\w+|editor\.(draw\w*|again|stop|idea|title\w*|go\w*|get\w*)|editor\.sheet\..*|sheets?\..*"
    r"|drawers\.\w+|drawers\.group\.\w+|knobs\.(use|draw\w*|try_five|now)|training\.(title|knob|idea|step|do|begin|start|next|page|table)[\w.]*|training\.\w+)"
)
UP, DOWN = 112, 38
"""One box for every face, in hundredths of its size, so that a word stands in the middle of its line in every language."""
TEXT, STRONG, ANY = "100 550", "551 900", "100 900"
BESIDE = "U+20-7E,U+A0,U+B0,U+C0-17F,U+D7,U+2009,U+202F,U+2190-2194,U+2212"
"""Latin beside Han and kana. Quotation marks, dashes and dots of a Chinese or Japanese line are its own."""
DIGITS = "U+2B,U+2D-2E,U+30-39,U+D7,U+2212"


def first(language: str) -> list[tuple[str, str]]:
    """The page beside the installer, which takes the faces from the folder next to it."""
    page = PACK / "setup" / "windows" / "Read first.html"
    said = re.search(rf'<article lang="{language}".*?</article>', page.read_text(encoding="utf-8"), re.S) if page.is_file() else None
    return [("setup.first.title" if tag.startswith("h") else "setup.first", text) for tag, text in re.findall(r"<(\w+)[^>]*>([^<]+)", said[0])] if said else []


def told(language: str) -> list[tuple[str, str]]:
    places = [*PACK.glob(f"**/texts/{language}.json"), *(PACK.parent / "addons").glob(f"*/words/{language}.json")]
    return [pair for path in places for pair in json.loads(path.read_text(encoding="utf-8")).items()] + first(language)


def letters(texts) -> set[str]:
    """Without what no face draws: spaces, signs that only join or part, pictures."""
    return {letter for text in texts for letter in text if 0x20 < ord(letter) < 0x1F000 and letter not in "\u200b\u2060\ufeff" and not 0xFE00 <= ord(letter) <= 0xFE0F}


def wanted(step: str, language: str) -> set[str]:
    texts = told(language)
    if step == "pen":
        return letters([*(text for _, text in texts), OWN_NAME.get(language, "")])
    longest = 60 if language in ("en", "ko") else 26
    return letters(text for key, text in texts if HEAVY.fullmatch(key) and len(text) < longest)


def held() -> dict[str, str]:
    """The letters of each file, as ranges."""
    return json.loads((HERE / "letters.json").read_text(encoding="utf-8"))


def spread(ranges: str) -> set[str]:
    """The letters behind `U+41-5A,U+61`."""
    ends = [part.removeprefix("U+").split("-") for part in ranges.split(",")]
    return {chr(code) for part in ends for code in range(int(part[0], 16), int(part[-1], 16) + 1)}


def ranges(codes) -> str:
    runs: list[list[int]] = []
    for code in sorted(codes):
        if runs and code == runs[-1][1] + 1:
            runs[-1][1] = code
        else:
            runs.append([code, code])
    return ",".join(f"U+{first:X}" if first == last else f"U+{first:X}-{last:X}" for first, last in runs)


def faces(files: dict[str, str]) -> str:
    def face(family: str, file: str, weight: str, scale: int = 100, reach: str = "") -> str:
        size = f"size-adjust: {scale}%; " if scale != 100 else ""
        only = f"; unicode-range: {reach}" if reach else ""
        return (
            f"@font-face {{ font-family: '{family}'; src: url(files/{file}.woff2) format('woff2'); font-weight: {weight}; font-display: block; "
            f"{size}ascent-override: {UP / scale * 100:.4g}%; descent-override: {DOWN / scale * 100:.4g}%; line-gap-override: 0%{only} }}"
        )

    made = ["/* made by cut.py from letters.json */"]
    for step, weight in (("pen", TEXT), ("heavy", STRONG)):
        made += [face("Desk Pen", f"{step}-latin", weight), face("Desk Pen Han", f"{step}-latin", weight, 104, BESIDE)]
        made += [face(f"Desk Pen {short}", f"{step}-{language}", weight) for language, short in LANGUAGES.items()]
    # A letter that no title had yet comes from the text step of the same pen.
    made += [face(f"Desk Pen {short} Text", f"pen-{language}", ANY) for language, short in LANGUAGES.items()]
    made += [face("Desk Book", "book", ANY), face("Desk Figures", "figures", ANY), face("Desk Digits", "figures", TEXT, reach=DIGITS), face("Desk Digits", "figures-heavy", STRONG, reach=DIGITS)]
    for language, short in LANGUAGES.items():
        pieces = [file for file in files if file.startswith(f"hand-{language}-")]
        made += [face(f"Desk Hand {short}", file, ANY, reach=files[file]) for file in sorted(pieces, key=_place)]
    return "\n".join(made) + "\n"


def _place(file: str) -> int:
    last = file.rpartition("-")[2]
    return int(last) if last.isdigit() else -1
