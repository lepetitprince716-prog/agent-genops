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
    ("ink", "lit"), ("ink-soft", "lit"), ("ink", "lit-quiet"), ("ink-soft", "lit-quiet"), ("you-ink", "you"), ("you-ink", "slip-off"), ("you-ink", "note"), ("print-ink", "print"), ("slip-empty-ink", "slip-empty"), ("ink-soft", "slip-empty"),
    ("key", "key-ink"), ("key-off-ink", "key-off"), ("bag-text", "bag"), ("bag-text", "bag-side"), ("bag-soft", "bag"), ("bag-soft", "bag-side"), ("ink", "open-side"), ("ink-soft", "open-side"),
    ("draw-ink", "draw-near"), ("draw-ink", "draw-far"), ("wrong", "sheet"), ("ink", "press"), ("ink", "press-over"),
    ("school-soft", "ground"), ("school-soft", "glow"), ("school-soft", "folded"), ("text", "folded"), ("coming-ink", "coming"), ("text", "raised"), ("text", "over"), ("soft", "drawer-room"), ("text", "drawer-room"), ("text", "bare"), ("soft", "bare"),
)
"""What is read, and what it stands on: 4.5 to 1."""
SIGNS = (
    ("lead-off", "sheet"), ("lead-lit", "lit"), ("focus", "ground"), ("focus", "glow"), ("focus", "sheet"), ("focus", "drawer-room"), ("pencil", "lit"), ("pencil", "slip-empty"), ("key-off", "sheet"), ("key-ink", "lit"),
    ("blue", "sheet"), ("sign", "ground"), ("sign", "glow"), ("run", "lit"), ("draw-line", "draw-far"),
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
    put("lit-quiet", mixed(t["lit"], made(0.86, faint, hue), 0.6) if night else t["lit"])
    put("ground", made(deep, strong, hue))
    put("rim", made(deep - 0.055 if night else deep + 0.012, strong * 0.8, hue))
    # beside the picture: the light of the room, never its colour
    put("glow", made(deep + (0.12 if night else 0.07), min(strong * 0.6 + lamp_c * 0.15, 0.03), hue if strong > 0.02 else lamp_h))
    put("mat", made(deep + 0.03 if night else deep + 0.04, min(strong * 0.3, 0.01), hue))
    put("sheet", made(deep + 0.125, strong * 0.95, hue) if night else made(0.985, min(strong * 0.2, 0.006), hue))
    put("raised", mixed(t["sheet"], "#FFFFFF", 0.87) if night else made(0.915, faint * 0.7, hue))
    put("over", mixed(t["sheet"], "#FFFFFF", 0.79) if night else made(0.87, faint * 0.8, hue))
    put("press", made(0.925, faint * 0.8, hue))
    put("press-over", made(0.88, faint, hue))
    put("ink", made(0.255, faint * 0.8, hue), "press-over", least=7)
    # what waits for words, and what a picture was printed on: the same paper, only not under the lamp
    put("print", made(0.885 if night else 0.955, min(lit_c * 1.5 + 0.004, 0.022), lit_h))
    put("slip-empty", t["print"])
    put("ink-soft", made(0.44, faint, hue), "lit", "lit-quiet", "slip-empty", "press")
    put("text", made(0.955, faint * 0.4, hue) if night else t["ink"], "ground", "glow", "rim", "sheet", "raised", "over")
    put("soft", made(0.87, faint * 0.6, hue) if night else t["ink-soft"], "sheet", "raised", least=5.6)
    put("bar", made(0.91, faint * 0.5, hue) if night else made(0.22, faint * 0.8, hue), "ground", "glow", "rim")
    put("name", t["text"] if night else t["bar"])
    put("soft-out", t["soft"], "ground", "glow", "rim")

    ink_dark = made(0.25, 0.055, seen(picked["touch"])[2])
    put("you", _stands_out(picked["touch"], [t["lit"], t["slip-empty"]], ink_dark))
    you_l, you_c, you_h = seen(t["you"])
    on_it = max((ink_dark, "#1A1406", "#FFFFFF"), key=lambda ink: (contrast(ink, t["you"]) >= 6.5, ink == ink_dark, contrast(ink, t["you"])))
    put("you-ink", on_it)
    put("slip-off", made(you_l - (0.035 if contrast("#000000", t["you-ink"]) < 4 else 0.02), you_c, you_h) if night else t["you"])
    put("you-soft", mixed(t["you-ink"], t["you"], 0.82))
    put("peg-lit", f"rgb({triple(t['press-over'])} / .9)")
    put("slip-empty-ink", made(0.34, faint * 0.8, hue), "slip-empty", least=6.5)
    put("print-ink", t["ink"], "print", least=7)
    put("note", mixed(t["you"], t["ground"], 0.92) if night else t["you"])
    for name, turn in (("tape", 100), ("tape-two", 190), ("tape-three", 280)):
        put(name, made(0.78 if night else 0.8, 0.075, (you_h + turn) % 360))

    put("caret", t["slip-empty-ink"])
    put("lead-lit", made(0.36, faint * 0.8, hue), "lit", least=7)
    put("lead-off", t["soft"] if night else t["lead-lit"], "sheet", least=_SIGN)
    put("tick-lit", made(0.65, faint * 0.8, hue))
    put("tick-off", made(deep + 0.38, faint, hue) if night else t["tick-lit"])
    put("tick-quiet", made(0.59, faint * 0.8, hue) if night else t["tick-lit"])
    put("key-ink", made(0.255, faint * 0.8, hue))
    put("key", t["lit"], "key-ink")
    put("key-off", made(0.86, faint * 0.6, hue) if night else t["key-ink"], "sheet", least=_SIGN)
    put("key-off-ink", t["key-ink"] if night else t["lit"], "key-off")
    put("bag", mixed(t["sheet"], "#FFFFFF", 0.96) if night else made(0.975, min(strong * 0.2, 0.006), hue))
    put("bag-side", t["sheet"] if night else made(0.94, faint * 0.5, hue))
    put("bag-in", made(deep + 0.02 if night else deep - 0.06, strong * 0.8, hue))
    put("bag-text", t["text"], "bag", "bag-side")
    put("bag-soft", t["soft"], "bag", "bag-side")
    put("open-side", made(0.925, faint * 0.6, hue) if night else mixed(t["lit"], t["press"], 0.5), )
    put("open-in", made(0.83, faint * 0.8, hue))
    put("draw-near", made(min(deep + 0.29, 0.5), faint, hue) if night else t["lit"])
    put("draw-far", made(deep + 0.18, faint, hue) if night else t["press"])
    put("draw-ink", t["lit"] if night else t["ink"], "draw-near", "draw-far")
    put("draw-line", made(0.8, faint * 0.8, hue) if night else made(0.58, faint, hue), "draw-far", least=_SIGN)

    # drawing, arrows and the keyboard are blue in every theme, so they never look like something a person touched
    put("pencil", "#2F6FD6", "lit", "slip-empty", least=_SIGN)
    put("run", "#2F6FE0" if night else "#1F5FCB", "lit", least=_SIGN)
    put("focus", "#8CBBFF" if night else "#1450B4", "ground", "glow", "sheet", least=3.8)
    put("blue", "#7FB2FF" if night else "#1F5FCB", "sheet", least=3.8)
    put("blue-off", t["blue"])
    put("card", t["sheet"] if night else t["lit"])
    put("sign", t["blue"], "ground", "glow", least=_SIGN)
    # trouble is red, and amber where red is what the person touched
    red, amber = ("#FF9C8E", "#FFC271") if night else ("#A8281A", "#7F4600")
    put("wrong", max((red, amber), key=lambda one: min(far_from(one, t["you"]), 0.15)), "sheet", least=5.6)

    calm = made(max(lamp_l, 0.88), min(lamp_c, CALM), lamp_h)
    put("side", triple(picked["light"] if night else "#FFFFFF"))
    put("side-by", ".2" if night else "0")
    put("shadow", "rgb(0 0 0 / .55)" if night else f"rgb({triple(made(0.3, faint, hue))} / .3)")
    put("halo", f"0 0 10px 1px rgb({triple(mixed(calm, '#FFFFFF', 0.4))} / .62), 0 0 58px 12px rgb({triple(calm)} / .3)" if night else f"0 0 0 1px {t['lit']}, 0 0 12px 3px rgb(255 255 255 / .9), 0 0 60px 18px rgb(255 255 255 / .6), 0 0 190px 60px rgb(255 255 255 / .3)")
    put("now-ring", f"0 0 0 3px {t['lit']}, 0 0 16px 5px rgb({triple(calm)} / .5)" if night else f"0 0 0 3px {t['ink']}")
    put("open-halo", "none" if night else t["halo"])
    put("veil", f"rgb({triple(t['rim'])} / .6)" if night else f"rgb({triple(made(0.3, faint, hue))} / .35)")
    put("peek", ".84" if night else "1")
    put("bright", "0" if night else "1")
    put("looking", t["sheet"] if night else made(0.3, faint, hue))

    put("folded", t["sheet"] if night else made(0.935, faint * 0.6, hue))
    put("coming", made(deep + 0.06 if night else deep + 0.045, strong * 0.9, hue))
    put("coming-ink", made(0.72, faint, hue) if night else t["ink-soft"], "coming")
    put("school-soft", made(0.79, faint * 0.8, hue) if night else t["ink-soft"], "ground", "glow", "rim", "folded")
    put("peg", t["rim"] if night else t["tick-lit"])
    put("drawer-room", t["ground"] if night else t["raised"], )
    put("bare", made(deep + 0.05, strong * 0.9, hue) if night else made(0.955, faint * 0.5, hue))
    t["soft"] = own.get("soft") or readable(t["soft"], [t["sheet"], t["raised"], t["drawer-room"], t["bare"]], _WORD)
    t["focus"] = own.get("focus") or readable(t["focus"], [t[name] for name in ("ground", "glow", "sheet", "drawer-room")], _SIGN)
    return {**t, **{name: value for name, value in own.items() if name not in t}}


def _stands_out(touch: str, beside: Iterable[str], ink: str) -> str:
    """What the person touched never looks like empty paper, and either dark or light words can be read on it."""
    light, strong, hue = seen(touch)
    steps = [touch, *(made(light + way * step / 50, strong, hue) for step in range(1, 40) for way in (-1, 1) if 0.2 <= light + way * step / 50 <= 0.97)]
    good = (one for one in steps if min(far_from(one, other) for other in beside) >= 0.12 and max(contrast(one, ink), contrast(one, "#FFFFFF")) >= 6.5)
    return next(good, "#FFD84A")


def faint_ones(tokens: Tokens) -> list[str]:
    """What cannot be read or seen well enough, in words for a test."""
    return [f"{front} on {back}: {contrast(tokens[front], tokens[back]):.2f}" for pairs, least in ((WORDS, 4.5), (SIGNS, 3)) for front, back in pairs if front in tokens and back in tokens and contrast(tokens[front], tokens[back]) < least]
