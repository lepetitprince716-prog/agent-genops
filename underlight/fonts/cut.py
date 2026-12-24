"""Cut the faces of the desk again: `python underlight/fonts/cut.py <folder with the whole faces> [pen heavy hand book figures]`.

Needed when a text holds a letter that no text had before; `pen heavy` are enough then. Every file named in `SOURCES`
lies somewhere below the folder. What a file held once stays in it, because names come and go.

`cut.py again <file> <number>` packs one file another way and changes nothing in it.

Needs `fonttools` and `brotli`, which the pack itself does not.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from math import hypot
from pathlib import Path

import brotli
from fontTools import subset
from fontTools.cffLib.CFF2ToCFF import convertCFF2ToCFF
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

from letters import HERE, LANGUAGES, faces, held, ranges, spread, wanted

GOOGLE = "https://github.com/google/fonts/raw/ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9/ofl/"
SOURCES = {
    "NationalPark[wght].ttf": GOOGLE + "nationalpark/",
    "MarukoGothicCJKsc-Medium.ttf": "https://github.com/max32002/maruko-gothic (CJK SC)",
    "MarukoGothicCJKtc-Medium.ttf": "https://github.com/max32002/maruko-gothic (CJK TC)",
    "ZenMaruGothic-Medium.ttf": GOOGLE + "zenmarugothic/",
    "ResourceHanRoundedK-VF.otf": "https://github.com/CyanoHao/Resource-Han-Rounded/releases/tag/v1.910 (RHR-CFF2-OTF)",
    "LXGWWenKai-Medium.ttf": "https://github.com/lxgw/LxgwWenKai/releases/tag/v1.530",
    "LXGWWenKaiTC-Medium.ttf": "https://github.com/lxgw/LxgwWenkaiTC/releases/tag/v1.530",
    "LXGWWenKaiKR-Medium.ttf": "https://github.com/lxgw/LxgwWenkaiKR/releases/tag/v0.902",
    "KleeOne-SemiBold.ttf": GOOGLE + "kleeone/",
    "Literata.ttf": "https://github.com/googlefonts/literata, the variable file with opsz and wght",
    "IBMPlexSans[wdth,wght].ttf": GOOGLE + "ibmplexsans/",
}

ASCII = set(range(0x20, 0x7F))
LATIN = ASCII | set(range(0xC0, 0x180)) - {0x149, 0x17F} | {ord(sign) for sign in "\u00a0\u2009\u202f\u00a1\u00bf×−°·–—‘’“”…•←↑→↓↔"}
MARKS = {ord(sign) for sign in "，。、！？：；「」『』（）《》…—·・〜～〇％‘’“”"}
KANA = {*range(0x3041, 0x3097), *range(0x309B, 0x30A0), *range(0x30A1, 0x3100)}
WIDE = {*range(0x3001, 0x3003), *range(0x3005, 0x3018), *range(0xFF01, 0xFF5F)}
PIECE = 420
"""Letters in one file of the hand beyond the first, which holds those of our own texts."""


def in_code(codec: str, first: range, second) -> set[int]:
    found = set()
    for lead in first:
        for trail in second:
            try:
                found.add(ord(bytes((lead, trail)).decode(codec)))
            except (UnicodeDecodeError, TypeError):
                pass
    return found


HIGH = range(0xA1, 0xFF)
WRITTEN = {
    "zh-Hans": ("gb2312", [in_code("gb2312", range(0xB0, 0xD8), HIGH), in_code("gb2312", range(0xD8, 0xF8), HIGH)]),
    "zh-Hant": ("big5", [in_code("big5", range(0xA4, 0xC6), (*range(0x40, 0x7F), *HIGH)) | in_code("big5", range(0xC6, 0xC7), range(0x40, 0x7F))]),
    "ja": ("euc_jp", [in_code("euc_jp", range(0xB0, 0xD0), HIGH), in_code("euc_jp", range(0xD0, 0xF5), HIGH)]),
    "ko": ("euc_kr", [in_code("euc_kr", range(0xB0, 0xC9), HIGH) | {*range(0x3131, 0x318F)}]),
}
"""What people write with, the common half first."""


def grow(font: TTFont, by: float) -> None:
    """Every outline moved outwards by `by` thousandths, for a face with one weight. Widths stay."""
    glyphs, distance = font["glyf"], by * font["head"].unitsPerEm / 1000
    for name in font.getGlyphOrder():
        glyph = glyphs[name]
        if glyph.isComposite() or glyph.numberOfContours < 1:
            continue
        points = [tuple(point) for point in glyph.coordinates]
        moved, start, area, rings = list(points), 0, 0, []
        for end in glyph.endPtsOfContours:
            ring = list(range(start, end + 1))
            start = end + 1
            ring = [at for place, at in enumerate(ring) if points[at] != points[ring[place - 1]]] if len(ring) > 1 else ring
            area += sum(points[ring[place - 1]][0] * points[at][1] - points[at][0] * points[ring[place - 1]][1] for place, at in enumerate(ring))
            rings.append(ring)
        side = 1 if area < 0 else -1
        for ring in rings:
            if len(ring) < 3:
                continue
            for place, at in enumerate(ring):
                before, here, after = points[ring[place - 1]], points[at], points[ring[(place + 1) % len(ring)]]
                came, goes = hypot(here[0] - before[0], here[1] - before[1]), hypot(after[0] - here[0], after[1] - here[1])
                ax, ay, bx, by_ = (here[0] - before[0]) / came, (here[1] - before[1]) / came, (after[0] - here[0]) / goes, (after[1] - here[1]) / goes
                far = distance / max(1 + ax * bx + ay * by_, 0.5)
                moved[at] = (here[0] - side * (ay + by_) * far, here[1] + side * (ax + bx) * far)
        doubles: dict = {}
        for ring in rings:
            for at in ring:
                doubles.setdefault(points[at], moved[at])
        for at, point in enumerate(points):
            x, y = moved[at] if moved[at] != point else doubles.get(point, point)
            glyph.coordinates[at] = (round(x), round(y))
        glyph.recalcBounds(glyphs)
        font["hmtx"][name] = (font["hmtx"][name][0], glyph.xMin)


def set_marks(font: TTFont, marks: dict[str, tuple[int, int, int]]) -> None:
    """The marks of a Simplified sentence: left edge, how far up, gap behind, in thousandths. The gap behind a comma is half a letter."""
    names, glyphs, em = font.getBestCmap(), font["glyf"], font["head"].unitsPerEm / 1000
    for mark, (left, up, gap) in marks.items():
        if ord(mark) not in names:
            continue
        name = names[ord(mark)]
        glyph = glyphs[name]
        glyph.coordinates.translate((round(left * em) - glyph.xMin, round(up * em)))
        glyph.recalcBounds(glyphs)
        font["hmtx"][name] = (glyph.xMax + round(gap * em), glyph.xMin)


def join_arrows(font: TTFont) -> None:
    """The arrow with two heads, for a face that has only those with one."""
    names, glyphs = font.getBestCmap(), font["glyf"]
    if 0x2194 in names or not {0x2190, 0x2192} <= set(names):
        return
    pen = TTGlyphPen(None)
    for one in (0x2190, 0x2192):
        glyphs[names[one]].draw(pen, glyphs)
    glyphs["uni2194"] = both = pen.glyph()
    both.recalcBounds(glyphs)
    font["hmtx"]["uni2194"] = (font["hmtx"][names[0x2192]][0], both.xMin)
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap[0x2194] = "uni2194"


TWINS = {0xFF5E: 0x301C, 0xFF0D: 0x2212}
"""One sign with two numbers: a face that has only one of them draws it for both."""


def join_twins(font: TTFont, want: set[int]) -> None:
    names = font.getBestCmap()
    for sign, twin in TWINS.items():
        if sign in want and sign not in names and twin in names:
            for table in font["cmap"].tables:
                if table.isUnicode():
                    table.cmap[sign] = names[twin]


PEN_MARKS = {"，": (90, -370, 500), "。": (80, -350, 500), "、": (80, -350, 500), "：": (170, 0, 500), "；": (170, 0, 500), "！": (190, 0, 400), "？": (100, 0, 300)}
HAND_MARKS = {"，": (90, 0, 500), "。": (70, 0, 500), "、": (70, 0, 500), "：": (170, 0, 500), "；": (150, 0, 500)}
FEATURES = ["kern", "liga", "calt", "ccmp", "locl", "tnum", "lnum", "case", "mark", "mkmk"]


def cut(job, folder: Path = HERE / "files") -> tuple[str, set[int], str]:
    out, source, want, how = job
    options = subset.Options()
    options.layout_features = FEATURES + ([] if "marks" in how else ["halt", "chws"])
    options.notdef_outline = True
    korean = "ROND" in how.get("axes", {})
    options.hinting = korean  # taking the hints out of this CFF2 breaks the instancer
    options.drop_tables += ["vhea", "vmtx", "VORG", "BASE", "meta", "FFTM", "gasp", "cvt ", "fpgm", "prep", *(("GPOS", "VVAR") if korean else ("STAT",))]
    font = subset.load_font(str(source), options) if korean else TTFont(source)
    font.recalcTimestamp = False
    cutter = subset.Subsetter(options)
    cutter.populate(unicodes=want | {twin for sign, twin in TWINS.items() if sign in want})
    cutter.subset(font)
    join_twins(font, want)
    if "axes" in how:
        font = instancer.instantiateVariableFont(font, how["axes"])
    if "CFF2" in font:
        convertCFF2ToCFF(font)
    if 0x2194 in want and "glyf" in font:
        join_arrows(font)
    if "grow" in how:
        grow(font, how["grow"])
    if "marks" in how:
        set_marks(font, how["marks"])
    # A changed face may not carry a reserved name.
    name = "Desk " + out
    plain = "".join(filter(str.isalnum, name))
    font["name"].names = [record for record in font["name"].names if record.nameID in (0, 1, 2, 3, 4, 5, 6, 13, 14)]
    for record in font["name"].names:
        record.string = {1: name, 3: name, 4: name, 6: plain}.get(record.nameID, record.string)
    if "CFF " in font:
        inside = font["CFF "].cff
        inside.fontNames[0] = plain
        inside.topDictIndex[0].FullName = inside.topDictIndex[0].FamilyName = name
    if "DSIG" in font:
        del font["DSIG"]
    font.flavor = "woff2"
    target = folder / f"{out}.woff2"
    font.save(target.with_suffix(".new"))
    os.replace(target.with_suffix(".new"), target)
    held_now = set(font.getBestCmap())
    return out, held_now, "".join(map(chr, sorted(want - held_now)))


PEN = {
    "zh-Hans": ("MarukoGothicCJKsc-Medium.ttf", {"marks": PEN_MARKS}, {"marks": PEN_MARKS, "grow": 8.5}),
    "zh-Hant": ("MarukoGothicCJKtc-Medium.ttf", {}, {"grow": 8.5}),
    "ja": ("ZenMaruGothic-Medium.ttf", {}, {"grow": 9.5}),
    "ko": ("ResourceHanRoundedK-VF.otf", {"axes": {"wght": 460, "ROND": 100}}, {"axes": {"wght": 580, "ROND": 100}}),
}
"""The face of each language, how its text step is made and how its heavy one, weighed by eye beside each other."""
HAND = {
    "zh-Hans": ("LXGWWenKai-Medium.ttf", {"marks": HAND_MARKS}),
    "zh-Hant": ("LXGWWenKaiTC-Medium.ttf", {}),
    "ja": ("KleeOne-SemiBold.ttf", {"grow": 6.5}),
    "ko": ("LXGWWenKaiKR-Medium.ttf", {}),
}


def jobs(asked: list[str], before: dict[str, str]):
    for step, weight in (("pen", 500), ("heavy", 600)):
        if step in asked:
            yield f"{step}-latin", "NationalPark[wght].ttf", LATIN, {"axes": {"wght": weight}}
            for language, (source, *steps) in PEN.items():
                file = f"{step}-{language}"
                kept = {ord(letter) for letter in spread(before[file])} if file in before else set()
                yield file, source, {*map(ord, wanted(step, language)), *kept, *MARKS} - ASCII, steps[step == "heavy"]
    if "book" in asked:
        yield "book", "Literata.ttf", LATIN, {"axes": {"opsz": 14, "wght": 400}}
    if "figures" in asked:
        yield "figures", "IBMPlexSans[wdth,wght].ttf", ASCII | {0xA0, 0xD7, 0x2009, 0x202F, 0x2013, 0x2212}, {"axes": {"wght": 450, "wdth": 100}}
        yield "figures-heavy", "IBMPlexSans[wdth,wght].ttf", {*map(ord, "0123456789+-.×−")}, {"axes": {"wght": 600, "wdth": 100}}
    if "hand" in asked:
        for language, (source, how) in HAND.items():
            codec, halves = WRITTEN[language]
            kana = KANA if language == "ja" else set()
            everything = set().union(*halves) | kana
            yield f"hand-{language}-latin", source, LATIN - MARKS, {key: value for key, value in how.items() if key != "marks"}
            first = {*map(ord, wanted("pen", language))} & everything | WIDE | MARKS | kana | (everything if language == "ko" else set())
            yield f"hand-{language}-0", source, first - LATIN | MARKS, how
            number = 1
            for half in halves:
                rest = sorted(half - first, key=lambda code: chr(code).encode(codec, "replace"))
                pieces = max(1, round(len(rest) / PIECE)) if rest else 0
                for at in range(pieces):
                    yield f"hand-{language}-{number}", source, set(rest[len(rest) * at // pieces : len(rest) * (at + 1) // pieces]), how
                    number += 1


WAYS = list(product((22, 17, 16, 24, 23, 21, 20, 19, 18), (11, 10), (brotli.MODE_FONT, brotli.MODE_GENERIC, brotli.MODE_TEXT), range(16, 22)))


def again(data: bytes, number: int) -> bytes:
    """The same font, packed another way: a guard that reads raw bytes can find a word in them by chance."""
    size = int.from_bytes(data[20:24], "big")
    for at in range(len(data) - size, len(data) - size - 4, -1):
        try:
            inside = brotli.decompress(data[at : at + size])
            break
        except brotli.error:
            continue
    else:
        raise ValueError("this is no WOFF2 file")
    window, quality, mode, block = WAYS[number % len(WAYS)]
    packed = brotli.compress(inside, mode=mode, quality=quality, lgwin=window, lgblock=block)
    end = -(-(at + len(packed)) // 4) * 4
    return (data[:8] + end.to_bytes(4, "big") + data[12:20] + len(packed).to_bytes(4, "big") + data[24:at] + packed).ljust(end, b"\0")


def main() -> None:
    folder, *asked = sys.argv[1:] or sys.exit(__doc__)
    if folder == "again":
        Path(asked[0]).write_bytes(again(Path(asked[0]).read_bytes(), int(asked[1])))
        return
    there = {path.name: path for path in Path(folder).rglob("*.[ot]tf")}
    files = held() if (HERE / "letters.json").exists() else {}
    work = [(out, there.get(source) or sys.exit(f"{source} is not below {folder}. It comes from {SOURCES[source]}"), want, how) for out, source, want, how in jobs(asked or ["pen", "heavy", "hand", "book", "figures"], files)]
    with ProcessPoolExecutor(8) as pool:
        for out, codes, lacks in pool.map(cut, work):
            files[out] = ranges(codes)
            print(out, (HERE / "files" / f"{out}.woff2").stat().st_size, len(codes), f"lacks {lacks}" if lacks else "", flush=True)
    (HERE / "letters.json").write_text(json.dumps(files, indent=0) + "\n", encoding="utf-8", newline="\n")
    (HERE / "faces.css").write_text(faces(files), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
