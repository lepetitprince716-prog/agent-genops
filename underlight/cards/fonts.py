"""Make `editor/fonts/marker.woff2` again after a title has changed: `python underlight/cards/fonts.py LXGWMarkerGothic-Regular.ttf`.

Needs `fonttools` and `brotli`, which the pack itself does not. The font is LXGW Marker Gothic, SIL Open Font License 1.1,
https://github.com/lxgw/LxgwMarkerGothic. It has the letters of all five languages.
"""
import json
import re
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
FONT = PACK / "editor" / "fonts" / "marker.woff2"
_TITLES = re.compile(r"card\.\w+\.(card\.\w+|part\.\w+|name|result)")
_ALWAYS = "".join(map(chr, range(0x20, 0x7F))) + "，。？、：…（）「」·"


def letters() -> set[str]:
    known = [json.loads(path.read_text(encoding="utf-8")) for path in PACK.glob("**/texts/*.json")]
    return {*_ALWAYS, *(letter for texts in known for key, text in texts.items() if _TITLES.fullmatch(key) for letter in text)}


if __name__ == "__main__":
    from fontTools.subset import main

    FONT.parent.mkdir(exist_ok=True)
    main([sys.argv[1], f"--text={''.join(sorted(letters()))}", f"--output-file={FONT}", "--flavor=woff2", "--layout-features=*", "--name-IDs=*"])
    print(FONT.stat().st_size)
