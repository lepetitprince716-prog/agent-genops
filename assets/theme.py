"""Colours, fonts and text measuring shared by the README pictures."""
import unicodedata

SANS = ("-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,'PingFang SC','Hiragino Sans GB',"
        "'Microsoft YaHei','Noto Sans CJK SC',sans-serif")
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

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


def lang_tag(lang):
    return "zh-CN" if lang == "zh" else "en"
