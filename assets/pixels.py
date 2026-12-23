"""The README's opening picture, module cards and wordmark, drawn on one square grid in two colours."""
import math
import random
import re
from html import escape
from pathlib import Path

from theme import FIT, SANS, THEMES, lang_tag, prop_width

INPUTS = Path(__file__).resolve().parent / "inputs"

STEP, DOT = 10, 8  # grid pitch and square size in px
INK, ACCENT = "ink", "accent"

# Titles and texts of the module cards; a newline is a line break.
CARDS = {
    "comfyui": {
        "en": ("comfyui", "Checks the server and the workflow,\nexplains errors, renders and repaints."),
        "zh": ("comfyui", "查服务，查工作流，讲清报错怎么修；\n出图、扫参、局部重画。"),
    },
    "prompt-qa": {
        "en": ("prompt-qa", "Checks the prompt against its model.\nClick a flaw in the picture to repaint it."),
        "zh": ("prompt-qa", "出图前按模型家族检查提示词；\n成图哪里坏了，点哪里重画。"),
    },
    "hardware": {
        "en": ("hardware", "Names the models that fit your graphics\ncard, with every file to download."),
        "zh": ("hardware", "说出你的显卡装得下哪些模型，\n每个文件去哪下、放哪里。"),
    },
    "midjourney": {
        "en": ("midjourney", "Checks prompts offline, numbers the\nresults, downloads only your picks."),
        "zh": ("midjourney", "离线检查提示词，给出图编号，\n只下载你选中的。"),
    },
    "lab": {
        "en": ("lab", "LoRA training, datasets, speed tests\nand the method behind them."),
        "zh": ("lab", "训练 LoRA、做数据集、测速，\n还有背后的整套工作方法。"),
    },
    "manual": {
        "en": ("field manual", "Fourteen chapters on running\nimage models with agents."),
        "zh": ("实战手册", "十四章实战经验，\n讲怎么让 agent 管好本地出图。"),
    },
}

DIGITS = {
    "0": ("###", "#.#", "#.#", "#.#", "###"),
    "1": (".#.", "##.", ".#.", ".#.", "###"),
    "2": ("###", "..#", "###", "#..", "###"),
    "3": ("###", "..#", "###", "..#", "###"),
}


def squares(cells, colour, theme, x0=0, y0=0):
    """One path holding every cell of a colour; cells maps (column, row) to a colour."""
    d = "".join(f"M{x0 + c * STEP} {y0 + r * STEP}h{DOT}v{DOT}h-{DOT}z"
                for (c, r), value in sorted(cells.items(), key=lambda kv: (kv[0][1], kv[0][0])) if value == colour)
    return f'<path fill="{THEMES[theme][colour]}" d="{d}"/>' if d else ""


def field(cols, rows, sun):
    """Noise on the left that settles into a sunset over water on the right."""
    rng = random.Random(716)
    cx, cy, radius = sun
    horizon = round(rows * 0.68)
    cells, ripples = {}, set()
    for r in range(horizon + 1, rows, 2):
        c = rng.randint(0, 4)
        while c < cols:
            length = rng.randint(2, 7)
            ripples.update((x, r) for x in range(c, c + length))
            c += length + rng.randint(3, 9)
    for r in range(rows):
        for c in range(cols):
            scene = None
            ridge = horizon - 3.2 - 2.6 * math.sin(c / 7.5 + 0.6) - 1.5 * math.sin(c / 3.1 + 2)
            if r >= horizon:
                # Water: broken lines, with the sun's reflection narrowing towards the viewer.
                reach = radius * (1.05 - 0.5 * (r - horizon) / max(1, rows - horizon))
                if (r - horizon) % 2 == 1:
                    if abs(c - cx) <= reach:
                        scene = ACCENT
                    elif (c, r) in ripples and abs(c - cx) > reach + 2:
                        scene = INK
            elif r >= ridge:
                scene = INK
            elif (c - cx) ** 2 + (r - cy) ** 2 <= radius ** 2:
                scene = ACCENT
            settled = min(1.0, max(0.0, (c / cols - 0.10) / 0.52)) ** 1.5
            if rng.random() >= settled:
                roll = rng.random()
                scene = INK if roll < 0.30 else ACCENT if roll < 0.38 else None
            if scene:
                cells[c, r] = scene
    return cells


def rect(cells, c, r, w, h, colour):
    for y in range(r, r + h):
        for x in range(c, c + w):
            cells[x, y] = colour


def art_comfyui():
    """Three linked nodes, the broken one marked."""
    cells = {}
    rect(cells, 0, 1, 8, 4, INK)
    rect(cells, 0, 7, 8, 3, INK)
    rect(cells, 14, 3, 8, 5, ACCENT)
    rect(cells, 28, 2, 9, 7, INK)
    for c, r in [(8, 3), (9, 3), (10, 3), (11, 3), (11, 4), (12, 4), (13, 4),
                 (8, 8), (9, 8), (10, 8), (11, 8), (11, 7), (12, 7), (13, 7)]:
        cells[c, r] = INK
    for c in range(22, 28):
        cells[c, 5] = INK
    return cells


def art_prompt_qa():
    """Three finished pictures, one square of one of them marked for a repaint."""
    cells = {}
    for i in range(3):
        rect(cells, i * 13, 0, 11, 11, INK)
    rect(cells, 18, 3, 4, 4, ACCENT)
    for c in range(17, 23):
        for r in (2, 7):
            cells.pop((c, r), None)
    for r in range(2, 8):
        for c in (17, 22):
            cells.pop((c, r), None)
    return cells


def art_hardware():
    """An 8 GB card holding the model the picker names for it, its working memory, and the room left."""
    text = (INPUTS / "pick-8-16.txt").read_text(encoding="utf-8")
    vram = int(re.search(r"--vram (\d+)", text).group(1))
    model = float(re.search(r"([\d.]+) GB in the diffusion model", text).group(1))
    working = float(re.search(r"plus ([\d.]+) GB fits in GPU memory", text).group(1))
    columns = 37
    full, used = (round(columns * size / vram) for size in (model, model + working))
    cells = {}
    rect(cells, 0, 2, columns, 7, INK)
    rect(cells, 0, 2, full, 7, ACCENT)
    for c in range(used, columns - 1):
        for r in range(3, 8):
            del cells[c, r]
    return cells


def art_midjourney():
    """A numbered contact sheet with one pick."""
    cells = {}
    for i, number in enumerate(("01", "02", "03")):
        for j, digit in enumerate(number):
            for r, line in enumerate(DIGITS[digit]):
                for c, mark in enumerate(line):
                    if mark == "#":
                        cells[i * 14 + j * 4 + c, r + 3] = ACCENT if number == "02" else INK
    return cells


def art_lab():
    """A training loss curve and the checkpoint worth keeping."""
    cells = {}
    rng = random.Random(11)
    previous = 0
    for c in range(37):
        wobble = rng.choice((-1, 0, 0, 1)) if 3 < c < 26 else 0
        r = min(9, max(0, round(9.2 * (1 - math.exp(-c / 7))) + wobble))
        for y in range(min(previous, r), max(previous, r) + 1):
            cells[c, y] = INK
        previous = r
    rect(cells, 28, 8, 3, 3, ACCENT)
    return cells


def art_manual():
    """Fourteen spines on a shelf, the first one to read marked."""
    cells = {}
    count = len(list((INPUTS.parent.parent / "docs" / "en").glob("[0-9][0-9]-*.md")))
    heights = (10, 8, 9, 7, 10, 9, 6, 8, 10, 7, 9, 8, 10, 9)
    assert count == len(heights), f"docs/en has {count} chapters, the shelf draws {len(heights)}"
    c = 0
    for i, height in enumerate(heights):
        width = 2 if i % 3 else 1
        rect(cells, c, 11 - height, width, height, INK if i else ACCENT)
        c += width + 1
    return cells


ART = {
    "comfyui": art_comfyui, "prompt-qa": art_prompt_qa, "hardware": art_hardware,
    "midjourney": art_midjourney, "lab": art_lab, "manual": art_manual,
}


def svg(width, height, lang, title, body):
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="t" xml:lang="{lang_tag(lang)}">',
        f'<title id="t">{escape(title, quote=False)}</title>', *filter(None, body), "</svg>",
    ]) + "\n"


def hero(theme, narrow):
    cols, rows, sun = (39, 20, (29, 7, 5.2)) if narrow else (83, 24, (62, 8, 6.4))
    cells = field(cols, rows, sun)
    return svg(cols * STEP - (STEP - DOT), rows * STEP - (STEP - DOT), "en",
               "Random squares settle into a sunset over water",
               [squares(cells, colour, theme) for colour in (INK, ACCENT)])


def card(key, lang, theme):
    width, height, size, lead = 410, 228, 16, 23
    title, text = CARDS[key][lang]
    t = THEMES[theme]
    lines = text.split("\n")
    widest = max(prop_width(line, size) * FIT for line in lines)
    assert widest <= width - 24, f"{key} {lang}: {widest:.0f} px"
    cells = ART[key]()
    assert max(c for c, _ in cells) < 38 and max(r for _, r in cells) < 11, key
    body = [squares(cells, colour, theme) for colour in (INK, ACCENT)]
    body.append(f'<g font-family="{SANS}">')
    body.append(f'<text x="0" y="148" font-size="22" font-weight="700" fill="{t["ink"]}">{escape(title)}</text>')
    body += [f'<text x="0" y="{176 + i * lead}" font-size="{size}" fill="{t["muted"]}">{escape(line)}</text>'
             for i, line in enumerate(lines)]
    body.append("</g>")
    label = f"{title}：{''.join(lines)}" if lang == "zh" else f"{title}: {' '.join(lines)}"
    return svg(width, height, lang, label, body)


def wordmark(theme):
    t = THEMES[theme]
    plain, accent = (INPUTS / "wordmark.txt").read_text(encoding="utf-8").strip().split("|")
    size = 40
    width = int(prop_width(plain + accent, size) * FIT + 8)
    return svg(width, 52, "en", plain + accent, [
        f'<text x="0" y="39" font-family="{SANS}" font-size="{size}" font-weight="700" fill="{t["ink"]}">'
        f'{escape(plain, quote=False)}<tspan fill="{t["accent"]}">{escape(accent, quote=False)}</tspan></text>'])


def pictures():
    for theme in THEMES:
        yield f"wordmark-{theme}.svg", wordmark(theme)
        yield f"hero-{theme}.svg", hero(theme, narrow=False)
        yield f"hero-narrow-{theme}.svg", hero(theme, narrow=True)
        for key in CARDS:
            for lang in ("en", "zh"):
                yield f"card-{key}{'-zh' if lang == 'zh' else ''}-{theme}.svg", card(key, lang, theme)
