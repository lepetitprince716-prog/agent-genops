#!/usr/bin/env python3
"""Write the README pictures in this folder from the tool outputs in inputs/.

Standard library only; running it twice writes byte-identical files. capture.py refreshes inputs/.
"""
import re
import unicodedata
from html import escape
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
INPUTS = HERE / "inputs"

SANS = ("-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,'PingFang SC','Hiragino Sans GB',"
        "'Microsoft YaHei','Noto Sans CJK SC',sans-serif")
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

COPY = {
    "en": {
        "labels": ("You ask", "Script checks", "Agent follows"),
        "doctor_title": "A ComfyUI check, from request to next step",
        "doctor_ask": "My ComfyUI is at {url}.\nCheck that it can run this workflow.",
        "lint_title": "A prompt check, from request to next step",
        "lint_ask": "Check this prompt for Qwen-Image:\n{prompt}",
        "pick_title": "A model pick, from request to next step",
        "pick_ask": "I have an {vram} GB graphics card and {ram} GB of RAM.\nWhich model should I download for anime pictures?",
    },
    "zh": {
        "labels": ("你说", "脚本检查", "agent 照做"),
        "doctor_title": "一次 ComfyUI 检查：从提问到下一步",
        "doctor_ask": "我的 ComfyUI 开在 {url}，\n看看这个工作流能不能跑。",
        "lint_title": "一次提示词检查：从提问到下一步",
        "lint_ask": "帮我检查这段 Qwen-Image 提示词：\n{prompt}",
        "pick_title": "一次模型选型：从提问到下一步",
        "pick_ask": "我显卡 {vram}G、内存 {ram}G，\n想画二次元，下哪个模型好？",
    },
}

THEMES = {
    "light": {"panel": "#F6F8FA", "band": "#FFF4EC", "ink": "#1F2328", "muted": "#59636E",
              "accent": "#C2410C", "fail": "#CF222E"},
    "dark": {"panel": "#151B23", "band": "#231A14", "ink": "#E6EDF3", "muted": "#9198A1",
             "accent": "#FF8A3D", "fail": "#F85149"},
}

# Helvetica advance widths for ASCII 32..126 in 1/1000 em. Wrapping proportional text by them, with
# FIT on top, leaves room for the wider fallbacks some systems pick (Segoe UI, DejaVu Sans).
HELV = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
]
FIT = 1.12
MONO_EM = 0.605  # the widest common monospace advance (Menlo, DejaVu Sans Mono)
NO_LINE_START = "，。、；：！？）」』》】,.;:!?)"


class Entry(NamedTuple):
    status: str
    text: str
    indent: int = 0


class Spec(NamedTuple):
    key: str
    title: str
    request: str
    found: list
    follow: list


def fmt(n):
    s = f"{n:.2f}".rstrip("0").rstrip(".")
    return s or "0"


def is_wide(ch):
    return unicodedata.east_asian_width(ch) in ("W", "F")


def prop_width(text, size):
    em = 0.0
    for ch in text:
        o = 32 if ord(ch) == 0xA0 else ord(ch)
        if 32 <= o < 127:
            em += HELV[o - 32] / 1000
        else:
            em += 1.0 if is_wide(ch) else 0.6
    return em * size


def cells(text):
    return sum(2 if is_wide(ch) else 1 for ch in text)


def luminance(hex_color):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def check_contrast():
    for name, t in THEMES.items():
        for fg, bg in (("ink", "panel"), ("muted", "panel"), ("fail", "panel"), ("accent", "band"),
                       ("accent", "panel"), ("ink", "band"), ("muted", "band")):
            la, lb = sorted((luminance(t[fg]), luminance(t[bg])), reverse=True)
            ratio = (la + 0.05) / (lb + 0.05)
            assert ratio >= 4.5, f"{name}: {fg} on {bg} is {ratio:.2f}"


def hold_together(text):
    """Keep short bracketed groups such as (red scarf:1.3) and quantities such as 6.9 GB on one line."""
    text = re.sub(r"\(([^()]{1,28})\)", lambda m: m.group(0).replace(" ", "\u00a0"), text)
    return re.sub(r"(\d) (GB|MB|KB|TB)\b", "\\1\u00a0\\2", text)


def break_chunks(text):
    out = []
    for word in re.findall(r"[^ ]+ *| +", text):
        body = word.rstrip(" ")
        parts, cur = [], ""
        for i, ch in enumerate(body):
            cur += ch
            nxt = body[i + 1] if i + 1 < len(body) else ""
            if ch == "/" and len(body) > 36 and nxt.isalnum() and not cur.endswith("://"):
                parts.append(cur)
                cur = ""
            elif is_wide(ch) and nxt and nxt not in NO_LINE_START:
                parts.append(cur)
                cur = ""
        parts.append(cur + word[len(body):])
        out += [p for p in parts if p]
    merged = []
    for chunk in out:
        if merged and re.fullmatch(r"[A-Z] ?", chunk) and merged[-1].endswith(" "):
            merged[-1] += chunk
        else:
            merged.append(chunk)
    return merged


def split_long(chunks, width, limit):
    out = []
    for chunk in chunks:
        body = chunk.rstrip()
        while width(body) > limit:
            cut = len(body)
            while cut > 1 and width(body[:cut]) > limit:
                cut -= 1
            out.append(body[:cut])
            chunk = body = body[cut:]
        out.append(chunk)
    return out


def balance(text, width, limit):
    """Fewest lines first, then the most even line lengths, like CSS text-wrap: balance."""
    chunks = split_long(break_chunks(hold_together(text)), width, limit)
    body = [width(c.rstrip()) for c in chunks]
    gap = [width(c) - width(c.rstrip()) for c in chunks]

    def span(i, j):
        return sum(body[i:j]) + sum(gap[i:j - 1])

    n = len(chunks)
    best = {0: (0, 0.0, [])}
    for end in range(1, n + 1):
        cand = None
        for start in range(end):
            if start not in best or span(start, end) > limit:
                continue
            count, cost, _ = best[start]
            key = (count + 1, cost + (limit - span(start, end)) ** 2)
            if cand is None or key < cand[0]:
                cand = (key, start)
        if cand:
            best[end] = (cand[0][0], cand[0][1], best[cand[1]][2] + [(cand[1], end)])
    assert n in best, f"cannot fit {text!r}"
    return ["".join(chunks[a:b]).rstrip().replace("\u00a0", " ") for a, b in best[n][2]]


def read_lines(name):
    return (INPUTS / name).read_text(encoding="utf-8").splitlines()


def only(lines, prefix):
    hits = [ln for ln in lines if ln.startswith(prefix)]
    assert len(hits) == 1, f"expected one line starting {prefix!r}, found {len(hits)}"
    return hits[0]


def block(lines, prefix):
    """The line starting with prefix and the indented lines printed under it."""
    i = lines.index(only(lines, prefix))
    j = i + 1
    while j < len(lines) and lines[j].startswith("       "):
        j += 1
    return lines[i:j]


def first(lines, prefix):
    hits = [ln for ln in lines if ln.startswith(prefix)]
    assert hits, f"no line starting {prefix!r}"
    return hits[0]


def entry(line):
    m = re.match(r"^(OK|WARN|FAIL|NEXT:)\s+(.*)$", line)
    if m:
        return Entry(m.group(1), m.group(2))
    m = re.match(r"^( +)(\S.*)$", line)
    assert m, line
    return Entry("", m.group(2), len(m.group(1)) - 5)


def doctor_spec(copy):
    lines = read_lines("doctor.txt")
    url = re.search(r"--url (\S+)", lines[0]).group(1)
    return Spec("ask", copy["doctor_title"], copy["doctor_ask"].format(url=url),
                [entry(only(lines, "OK   every node type in the workflow is installed")), entry(only(lines, "FAIL "))],
                [entry(only(lines, "NEXT:"))])


def lint_spec(copy):
    lines = read_lines("lint.txt")
    prompt = re.search(r'"(.*)"', lines[0]).group(1)
    assert "family qwen-image" in "\n".join(lines)
    return Spec("ask-prompt-qa", copy["lint_title"], copy["lint_ask"].format(prompt=prompt),
                [entry(only(lines, "WARN this family reads sentences")), entry(only(lines, "FAIL weights"))],
                [entry(only(lines, "NEXT:"))])


def pick_spec(copy):
    lines = read_lines("pick-8-16.txt")
    vram, ram, want = re.search(r"--vram (\d+) --ram (\d+) --want (\w+)", lines[0]).groups()
    assert want == "anime", "the requests above ask for anime pictures"
    return Spec("ask-hardware", copy["pick_title"], copy["pick_ask"].format(vram=vram, ram=ram),
                [entry(line) for line in block(lines, f"OK   {want}:")],
                [entry(first(lines, "NEXT:"))])


def metrics(narrow, hero, lang):
    if narrow:
        # Chinese runs about 1 em a character, so a phone line holds fewer of them at the English size.
        big, small = (24, 18) if lang == "zh" else (27, 20)
        return dict(W=390, label_x=20, content_x=20, gutter=46, right=20, label_size=13,
                    label_h=17, label_gap=8, req_size=big if hero else small, req_lead=big + 8 if hero else small + 7,
                    mono=13.5, lead=19, entry_gap=7, pad_top=22, gap=24, band_pad=22)
    if hero:
        return dict(W=830, label_x=32, content_x=150, gutter=52, right=32, label_size=13,
                    req_size=30, req_lead=40, mono=13.5, lead=22, entry_gap=8, pad_top=40, gap=36,
                    band_pad=36)
    return dict(W=830, label_x=32, content_x=150, gutter=50, right=32, label_size=13,
                req_size=22, req_lead=30, mono=13, lead=21, entry_gap=6, pad_top=32, gap=28,
                band_pad=28)


def baseline(top, lead, size):
    return top + lead / 2 + 0.34 * size


def render(spec, lang, theme, narrow, hero):
    t = THEMES[theme]
    m = metrics(narrow, hero, lang)
    labels = COPY[lang]["labels"]
    W = m["W"]
    texts, sans_labels = [], []

    def label(s, x, y):
        sans_labels.append(f'<text x="{fmt(x)}" y="{fmt(y)}">{escape(s, quote=False)}</text>')

    def put(x, y, s, fill=None, weight=None, cls="m", size=None):
        a = f'<text class="{cls}" x="{fmt(x)}" y="{fmt(y)}"'
        if fill:
            a += f' fill="{fill}"'
        if weight:
            a += f' font-weight="{weight}"'
        if size:
            a += f' font-size="{fmt(size)}"'
        texts.append(a + f">{escape(s, quote=False)}</text>")

    y = m["pad_top"]

    def beat_start(label_text):
        # Labels sit above the beat on a phone and beside it on a wide screen.
        nonlocal y
        if narrow:
            label(label_text, m["label_x"], y + 13)
            y += m["label_h"] + m["label_gap"]
            return None
        return label_text

    pending = beat_start(labels[0])
    avail = W - m["content_x"] - m["right"]
    req_lines = []
    for para in spec.request.split("\n"):
        req_lines += balance(para, lambda s: prop_width(s, m["req_size"]) * FIT, avail)
    top = baseline(y, m["req_lead"], m["req_size"])
    if pending:
        label(pending, m["label_x"], top)
    for i, line in enumerate(req_lines):
        put(m["content_x"], top + i * m["req_lead"], line, fill=t["ink"], weight="500", cls="s",
            size=m["req_size"])
    y += len(req_lines) * m["req_lead"] + m["gap"]

    text_x = m["content_x"] + m["gutter"]
    limit = int((W - m["right"] - text_x) // (MONO_EM * m["mono"]))

    def mono_block(entries, text_fill):
        nonlocal y
        first_base = None
        for n, e in enumerate(entries):
            lines = balance(e.text, cells, limit - e.indent)
            base = baseline(y, m["lead"], m["mono"])
            if first_base is None:
                first_base = base
            if e.status:
                color = {"OK": t["muted"], "WARN": t["ink"], "FAIL": t["fail"], "NEXT:": t["accent"]}[e.status]
                put(m["content_x"], base, e.status, fill=color, weight="400" if e.status == "OK" else "700")
            for i, line in enumerate(lines):
                put(text_x + e.indent * m["mono"] * 0.6, base + i * m["lead"], line, fill=text_fill)
            y += len(lines) * m["lead"] + (m["entry_gap"] if n < len(entries) - 1 else 0)
        return first_base

    pending = beat_start(labels[1])
    top = mono_block(spec.found, t["ink"])
    if pending:
        label(pending, m["label_x"], top)
    y += m["gap"]

    band_top = y
    y += m["band_pad"]
    pending = beat_start(labels[2])
    top = mono_block(spec.follow, t["accent"])
    if pending:
        label(pending, m["label_x"], top)
    y += m["band_pad"]
    H = int(y + 0.999)

    r = 12
    desc = " ".join([spec.request.replace("\n", " ")] + [f"{e.status} {e.text}".strip()
                                                          for e in spec.found + spec.follow])
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'role="img" aria-labelledby="t d" xml:lang="{"zh-CN" if lang == "zh" else "en"}">',
        f'<title id="t">{escape(spec.title, quote=False)}</title>',
        f'<desc id="d">{escape(desc, quote=False)}</desc>',
        f"<style>.s{{font-family:{SANS}}}.m{{font-family:{MONO}}}</style>",
        f'<rect width="{W}" height="{H}" rx="{r}" fill="{t["panel"]}"/>',
        (f'<path d="M0 {band_top}H{W}V{H - r}A{r} {r} 0 0 1 {W - r} {H}H{r}A{r} {r} 0 0 1 0 {H - r}Z" '
         f'fill="{t["band"]}"/>'),
        f'<g class="s" font-size="{fmt(m["label_size"])}" font-weight="500" fill="{t["muted"]}">',
        *sans_labels,
        "</g>",
        f'<g font-size="{fmt(m["mono"])}">',
        *texts,
        "</g>",
        "</svg>",
    ]
    return "\n".join(out) + "\n"


def wordmark(theme):
    t = THEMES[theme]
    plain, accent = (INPUTS / "wordmark.txt").read_text(encoding="utf-8").strip().split("|")
    width = int(prop_width(plain + accent, 30) * FIT + 8)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="40" viewBox="0 0 {width} 40" '
        'role="img" aria-labelledby="t" xml:lang="en">\n'
        f'<title id="t">{escape(plain + accent, quote=False)}</title>\n'
        f'<text x="0" y="30" font-family="{SANS}" font-size="30" font-weight="700" fill="{t["ink"]}">'
        f'{escape(plain, quote=False)}<tspan fill="{t["accent"]}">{escape(accent, quote=False)}</tspan></text>\n'
        "</svg>\n"
    ), width


def main():
    check_contrast()
    jobs = []
    for lang, copy in COPY.items():
        for spec, hero in ((doctor_spec(copy), True), (lint_spec(copy), False), (pick_spec(copy), False)):
            for theme in THEMES:
                for narrow in (False, True):
                    name = spec.key + ("-zh" if lang == "zh" else "") + ("-narrow" if narrow else "") + f"-{theme}.svg"
                    jobs.append((name, render(spec, lang, theme, narrow, hero)))
    for theme in THEMES:
        svg, width = wordmark(theme)
        jobs.append((f"wordmark-{theme}.svg", svg))
    for name, svg in jobs:
        assert len(svg.encode()) < 300_000
        (HERE / name).write_text(svg, encoding="utf-8")
    print(f"{len(jobs)} pictures written; wordmark width {width}")


if __name__ == "__main__":
    main()
