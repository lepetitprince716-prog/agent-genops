"""One rule for every theme: four colours of a person or of a preset become all the colours of the page, by day and by night.

Hue and strength are the choice of whoever picked; how light a thing is belongs to the hour, so that one pick serves both.
Whatever is read or pressed is moved until it can be read. Around the picture nothing is strongly coloured, or the eye would see its colours wrong.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from .colour import contrast, far_from, made, mixed, readable, seen, triple

Hour = Literal["night", "day"]
Tokens = dict[str, str]
PICKED = ("room", "paper", "light", "touch")

WORDS = (
    ("text", "sheet"), ("soft", "sheet"), ("text", "ground"), ("text", "glow"), ("text", "rim"), ("soft-out", "ground"), ("soft-out", "glow"), ("bar", "ground"), ("bar", "glow"), ("bar", "rim"), ("name", "ground"), ("name", "glow"),
    ("ink", "lit"), ("ink-soft", "lit"), ("you-ink", "you"), ("you-ink", "slip-off"), ("print-ink", "print"), ("print-ink", "card"), ("soft", "print"), ("slip-empty-ink", "slip-empty"),
    ("key-off-ink", "key-off"), ("bag-text", "bag"), ("bag-text", "bag-side"), ("bag-soft", "bag"), ("bag-soft", "bag-side"), ("bag-text", "open"), ("bag-text", "open-side"), ("text", "card"), ("soft", "card"),
    ("draw-ink", "draw-near"), ("draw-ink", "draw-far"), ("wrong", "sheet"), ("wrong", "print"), ("text", "press"), ("text", "press-over"),
    ("school-soft", "ground"), ("school-soft", "glow"), ("school-soft", "folded"), ("text", "folded"), ("coming-ink", "coming"), ("text", "raised"), ("text", "over"), ("soft", "drawer-room"), ("text", "drawer-room"), ("text", "bare"), ("soft", "bare"),
)
"""What is read, and what it stands on: 4.5 to 1."""
SIGNS = (
    ("lead-off", "sheet"), ("lead-lit", "lit"), ("focus", "ground"), ("focus", "glow"), ("focus", "sheet"), ("focus", "drawer-room"), ("pencil", "lit"), ("key-off", "sheet"), ("key-ink", "lit"),
    ("blue", "sheet"), ("sign", "ground"), ("sign", "glow"), ("run", "print"), ("draw-line", "draw-far"),
)
"""What is pressed, turned or followed with the eye: 3 to 1."""
_WORD, _SIGN = 4.6, 3.1
"""A little more than asked for, because a colour is rounded to what a screen has."""
CALM = 0.05
"""How strongly the light beside a picture may be coloured at most. The first theme has 0.045."""


def _within(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def follow(picked: dict[str, str], hour: Hour, own: Tokens | None = None) -> Tokens:
    """Every colour of the page. `own` are those a preset sets by hand; what stands on them follows."""
    own = own or {}
    night = hour == "night"
    light_r, strong_r, hue = seen(picked["room"])
    lit_l, lit_c, lit_h = seen(picked["paper"])
    lamp_l, lamp_c, lamp_h = seen(picked["light"])
    deep = _within(light_r, 0.17, 0.29) if night else _within(light_r, 0.74, 0.9)
    strong = min(strong_r, 0.075 if night else 0.05)
    faint = min(strong, 0.03)
    t: Tokens = {}

    def put(name: str, colour: str, *on: str, least: float = _WORD) -> str:
        """`on`: the names of what it is read on. A colour set by hand counts as it is."""
        t[name] = own.get(name) or (readable(colour, [t[ground] for ground in on], least) if on else colour)
        return t[name]

    put("lit", made(_within(lit_l, 0.95, 1), min(lit_c, 0.018), lit_h))
    put("ground", made(deep, strong, hue))
    put("rim", made(deep - 0.055 if night else deep + 0.012, strong * 0.8, hue))
    # beside the picture: the light of the room, never its colour
    put("glow", made(deep + (0.12 if night else 0.07), min(strong * 0.6 + lamp_c * 0.15, 0.03), hue if strong > 0.02 else lamp_h))
    put("mat", made(deep + 0.03 if night else deep + 0.04, min(strong * 0.3, 0.01), hue))
    put("sheet", made(deep + 0.125, strong * 0.95, hue) if night else made(0.985, min(strong * 0.2, 0.006), hue))
    put("raised", mixed(t["sheet"], "#FFFFFF", 0.87) if night else made(0.915, faint * 0.7, hue))
    put("over", mixed(t["sheet"], "#FFFFFF", 0.79) if night else made(0.87, faint * 0.8, hue))
    put("press", made(deep + 0.21, min(strong * 0.85, 0.05), hue) if night else made(0.925, faint * 0.8, hue))
    put("press-over", made(deep + 0.25, min(strong * 0.85, 0.05), hue) if night else made(0.88, faint, hue))
    put("ink", made(0.255, faint * 0.8, hue), "lit" if night else "press-over", least=7)
    # what waits for words: by day the same paper without a light, by night a hollow in the sheet
    put("slip-empty", made(deep + 0.055, strong * 0.8, hue) if night else made(0.955, min(lit_c * 1.5 + 0.004, 0.022), lit_h))
    # a print at night is of the colour of the room and written on in that of the paper, so that nothing round a picture is lighter than the picture
    put("print", made(min(deep + 0.185, 0.42), min(strong * 0.8, 0.05), hue) if night else t["lit"])
    put("ink-soft", made(0.44, faint, hue), "lit", *(() if night else ("press",)))
    put("text", made(0.955, faint * 0.4, hue) if night else t["ink"], "ground", "glow", "rim", "sheet", "raised", "over", "press")
    put("soft", made(0.87, faint * 0.6, hue) if night else t["ink-soft"], "sheet", "raised", least=5.6)
    put("bar", made(0.91, faint * 0.5, hue) if night else made(0.22, faint * 0.8, hue), "ground", "glow", "rim")
    put("name", t["text"] if night else t["bar"])
    put("soft-out", t["soft"], "ground", "glow", "rim")

    ink_dark = made(0.25, 0.055, seen(picked["touch"])[2])
    put("you", _stands_out(picked["touch"], [t["lit"], t["slip-empty"]], ink_dark))
    you_l, you_c, you_h = seen(t["you"])
    on_it = max((ink_dark, "#1A1406", "#FFFFFF"), key=lambda ink: (contrast(ink, t["you"]) >= 6.5, ink == ink_dark, contrast(ink, t["you"])))
    put("you-ink", on_it)
    # an accent beside pictures: the colour of the person in full only where their words lie or a light runs
    put("slip-off", readable(made(you_l - 0.05, you_c * 0.74, you_h) if night else made(min(you_l + 0.01, 0.95), you_c * 0.6, you_h), [t["you-ink"]], _WORD))
    put("you-soft", mixed(t["you-ink"], t["you"], 0.82))
    put("slip-empty-ink", t["soft"] if night else made(0.34, faint * 0.8, hue), "slip-empty", least=6.5)
    put("print-ink", made(0.91, min(lit_c * 1.5 + 0.01, 0.03), lit_h) if night else t["ink"], "print", least=7)
    put("tape", f"rgb({triple(t['print-ink'])} / .5)" if night else f"rgb({triple(made(0.81, min(0.02 + lit_c * 1.5, 0.04), lit_h if lit_c > 0.004 else hue))} / .6)")

    put("caret", t["slip-off"] if night else t["slip-empty-ink"])
    put("lead-lit", made(0.36, faint * 0.8, hue), "lit", least=7)
    put("lead-off", t["soft"] if night else t["lead-lit"], "sheet", least=_SIGN)
    put("tick-lit", made(0.65, faint * 0.8, hue))
    put("tick-off", made(deep + 0.38, faint, hue) if night else t["tick-lit"])
    put("key-ink", made(0.255, faint * 0.8, hue))
    put("key-off", made(0.86, faint * 0.6, hue) if night else t["key-ink"], "sheet", least=_SIGN)
    put("key-off-ink", t["key-ink"] if night else t["lit"], "key-off")
    put("bag", mixed(t["sheet"], "#FFFFFF", 0.96) if night else made(deep + 0.045, strong * 0.8, hue))
    put("bag-side", t["sheet"] if night else made(deep + 0.01, strong * 0.9, hue))
    put("bag-in", made(deep + 0.02 if night else deep - 0.06, strong * 0.8, hue))
    put("bag-text", t["text"], "bag", "bag-side")
    put("bag-soft", t["soft"], "bag", "bag-side")
    # an open one is a little lighter than the others, whichever kind of paper they are of
    bag_l, bag_c, bag_h = seen(t["bag"])
    dark = bag_l < 0.6
    put("open", made(bag_l + 0.09, bag_c, bag_h) if dark else t["lit"])
    put("open-side", made(bag_l + 0.055, bag_c, bag_h) if dark else mixed(t["lit"], t["press"], 0.5))
    put("open-in", made(bag_l - 0.08, bag_c, bag_h) if dark else made(0.83, faint * 0.8, hue))
    put("draw-near", made(min(deep + 0.29, 0.5), min(strong * 0.7, 0.05), hue) if night else t["lit"])
    put("draw-far", made(deep + 0.18, min(strong * 0.8, 0.05), hue) if night else t["press"])
    put("draw-ink", t["lit"] if night else t["ink"], "draw-near", "draw-far")
    put("draw-line", made(0.8, faint * 0.8, hue) if night else made(0.58, faint, hue), "draw-far", least=_SIGN)

    # what is drawn on a picture is blue in every theme, so it never looks like something a person touched. All else is written in the light by night and in the ink by day
    put("pencil", "#2F6FD6", "lit", least=_SIGN)
    put("run", t["you"] if night else t["key-off"], "print", least=_SIGN)
    put("focus", made(0.95, min(lamp_c, 0.06), lamp_h) if night else t["key-off"], "ground", "glow", "sheet", least=3.8)
    put("blue", t["soft"] if night else t["key-off"], "sheet", least=3.8)
    put("blue-off", t["blue"])
    put("card", t["sheet"] if night else t["lit"])
    put("sign", t["slip-off"] if night else t["blue"], "ground", "glow", least=_SIGN)
    # trouble is red, and amber where red is what the person touched
    red, amber = ("#FF9C8E", "#FFC271") if night else ("#A8281A", "#7F4600")
    put("wrong", max((red, amber), key=lambda one: min(far_from(one, t["you"]), 0.15)), "sheet", least=5.6)
    t["wrong"] = own.get("wrong") or readable(t["wrong"], [t["print"]], _WORD)

    calm = made(max(lamp_l, 0.88), min(lamp_c, CALM), lamp_h)
    put("side", triple(picked["light"] if night else "#FFFFFF"))
    put("side-by", ".1" if night else "0")
    put("shadow", "rgb(0 0 0 / .55)" if night else f"rgb({triple(made(0.3, faint, hue))} / .3)")
    lies = triple(made(0.3, faint, hue))
    edge = readable(t["you"], [t["lit"]], _SIGN) if not night else ""
    put("halo", f"0 0 14px 1px rgb({triple(mixed(calm, '#FFFFFF', 0.4))} / .34), 0 0 70px 14px rgb({triple(calm)} / .16)" if night else f"0 0 0 2px {t['slip-off']}, 0 8px 22px rgb({lies} / .16)")
    put("now-ring", f"0 0 0 2px {t['print-ink']}, 0 0 14px 3px rgb({triple(calm)} / .4)" if night else f"0 0 0 2px {edge}")
    warm = triple(mixed(calm, "#FFFFFF", 0.7))
    put("print-halo", f"0 0 0 1.5px rgb({warm} / .8), 0 0 14px 2px rgb({warm} / .4), 0 0 70px 18px rgb({triple(calm)} / .22)" if night else t["halo"])
    put("open-halo", "none" if night else f"0 10px 34px rgb({lies} / .22)")
    put("veil", f"rgb({triple(t['rim'])} / .6)" if night else f"rgb({triple(made(0.3, faint, hue))} / .35)")
    put("peek", ".84" if night else "1")
    put("bright", "0" if night else "1")
    put("looking", t["sheet"] if night else made(0.3, faint, hue))

    put("folded", t["sheet"] if night else made(0.935, faint * 0.6, hue))
    put("coming", made(deep + 0.06 if night else deep + 0.045, strong * 0.9, hue))
    put("coming-ink", made(0.72, faint, hue) if night else t["ink-soft"], "coming")
    put("school-soft", made(0.79, faint * 0.8, hue) if night else t["ink-soft"], "ground", "glow", "rim", "folded")
    put("drawer-room", t["ground"] if night else t["raised"], )
    put("bare", made(deep + 0.05, strong * 0.9, hue) if night else made(0.955, faint * 0.5, hue))
    t["soft"] = own.get("soft") or readable(t["soft"], [t["sheet"], t["raised"], t["drawer-room"], t["bare"]], _WORD)
    t["focus"] = own.get("focus") or readable(t["focus"], [t[name] for name in ("ground", "glow", "sheet", "drawer-room")], _SIGN)
    return {**t, **{name: value for name, value in own.items() if name not in t}}


FOLLOWS = {"ground": 0.5, "glow": 0.85, "rim": 0.35, "sheet": 0.7, "raised": 0.7, "over": 0.7, "card": 0.7, "folded": 0.7, "coming": 0.6, "bare": 0.6, "drawer-room": 0.5, "draw-near": 0.5, "draw-far": 0.5, "print": 0.7, "bag": 0.7, "bag-side": 0.7}
"""What takes the hue of the pictures in a skin whose room goes by them, and how much of it."""


def by_the_pictures(known: Tokens) -> Tokens:
    """The room in the hue `--seen-a`, `--seen-b` of the pictures in sight, as far as `--seen` says. How light a thing is stays, and what is nearly white stays white."""
    said = {}
    for name, much in FOLLOWS.items():
        share = round(much * min(1.0, (1 - seen(known[name])[0]) * 4), 3)
        said[name] = f"oklab(from {known[name]} l calc(a * (1 - var(--seen)) + var(--seen-a) * {share}) calc(b * (1 - var(--seen)) + var(--seen-b) * {share}))"
    return said


def _stands_out(touch: str, beside: Iterable[str], ink: str) -> str:
    """What the person touched never looks like empty paper, and either dark or light words can be read on it."""
    light, strong, hue = seen(touch)
    steps = [touch, *(made(light + way * step / 50, strong, hue) for step in range(1, 40) for way in (-1, 1) if 0.2 <= light + way * step / 50 <= 0.97)]
    good = (one for one in steps if min(far_from(one, other) for other in beside) >= 0.12 and max(contrast(one, ink), contrast(one, "#FFFFFF")) >= 6.5)
    return next(good, "#FFD84A")


def faint_ones(tokens: Tokens) -> list[str]:
    """What cannot be read or seen well enough, in words for a test."""
    return [f"{front} on {back}: {contrast(tokens[front], tokens[back]):.2f}" for pairs, least in ((WORDS, 4.5), (SIGNS, 3)) for front, back in pairs if front in tokens and back in tokens and contrast(tokens[front], tokens[back]) < least]
