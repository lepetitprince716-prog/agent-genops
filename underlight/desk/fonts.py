"""Make `page/fonts/marker.woff2` again after a title has changed: `python underlight/desk/fonts.py LXGWMarkerGothic-Regular.ttf`.

Needs `fonttools` and `brotli`, which the pack itself does not. The font is LXGW Marker Gothic, SIL Open Font License 1.1,
https://github.com/lxgw/LxgwMarkerGothic.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = HERE / "page" / "fonts" / "marker.woff2"
ALWAYS = "Underlight Sketchiii" + "".join(map(chr, range(0x20, 0x7F))) + "，。？！、：…「」"


def letters() -> set[str]:
    texts = [json.loads(path.read_text(encoding="utf-8")) for part in ("desk", "training") for path in (HERE.parent / part / "texts").glob("*.json")]
    return set(ALWAYS) | {letter for known in texts for key, text in known.items() if ".title." in key for letter in text}


if __name__ == "__main__":
    from fontTools.subset import main

    main([sys.argv[1], f"--text={''.join(sorted(letters()))}", f"--output-file={FONT}", "--flavor=woff2", "--layout-features=*", "--name-IDs=*"])
    print(FONT.stat().st_size)
