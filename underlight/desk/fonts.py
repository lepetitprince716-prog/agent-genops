"""Make `page/fonts/marker.woff2` again after a title or the name of a card has changed: `python underlight/desk/fonts.py LXGWMarkerGothic-Regular.ttf [more letters]`.

`letters.txt` beside it says which letters are in the file, so that a test can tell which are missing.

Needs `fonttools` and `brotli`, which the pack itself does not. The font is LXGW Marker Gothic, SIL Open Font License 1.1,
https://github.com/lxgw/LxgwMarkerGothic.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = HERE / "page" / "fonts" / "marker.woff2"
ALWAYS = "Underlight Sketchiii" + "".join(map(chr, range(0x20, 0x7F))) + "，。？！、：…「」"


def letters() -> set[str]:
    """Those of every title, of the envelopes and of the cards in them."""
    paths = [path for folder in ("desk", "training", "cards/*", "dev/*") for path in HERE.parent.glob(f"{folder}/texts/*.json")]
    texts = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    return set(ALWAYS) | {letter for known in texts for key, text in known.items() if ".title." in key or key.startswith("desk.envelope.") or re.fullmatch(r"(card\.\w+|desk\.own)\.name", key) for letter in text}


if __name__ == "__main__":
    from fontTools.subset import main

    cut = "".join(sorted(letters() | set("".join(sys.argv[2:]))))
    main([sys.argv[1], f"--text={cut}", f"--output-file={FONT}", "--flavor=woff2", "--layout-features=*", "--name-IDs=*"])
    FONT.with_name("letters.txt").write_text(cut + "\n", encoding="utf-8", newline="\n")
    print(FONT.stat().st_size)
