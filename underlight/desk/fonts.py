"""Make `page/fonts/marker.woff2` again after a title, the name of a card or the name of a sheet in the editor has changed: `python underlight/desk/fonts.py LXGWMarkerGothic-Regular.ttf [more letters]`.

`letters.txt` beside it says which letters are in the file, so that a test can tell which are missing. What was in it once stays, because names come and go.

Needs `fonttools` and `brotli`, which the pack itself does not. The font is LXGW Marker Gothic, SIL Open Font License 1.1,
https://github.com/lxgw/LxgwMarkerGothic.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = HERE / "page" / "fonts" / "marker.woff2"
TITLE = re.compile(r".*\.title\..*|desk\.envelope\..*|desk\.own\.name|card\.\w+\.(card\.\w+|part\.\w+|name|result)")
ALWAYS = "Underlight Sketchiii" + "".join(map(chr, range(0x20, 0x7F))) + "，。？！、：…「」（）·"


def letters() -> set[str]:
    """Those of every title, of the envelopes, of the cards in them and of the sheets they lay in the editor."""
    texts = [json.loads(path.read_text(encoding="utf-8")) for path in HERE.parent.glob("**/texts/*.json")]
    return set(ALWAYS) | {letter for known in texts for key, text in known.items() if TITLE.fullmatch(key) for letter in text}


if __name__ == "__main__":
    from fontTools.subset import main

    listed = FONT.with_name("letters.txt")
    cut = "".join(sorted(letters() | set("".join(sys.argv[2:])) | set(listed.read_text(encoding="utf-8").strip("\n"))))
    main([sys.argv[1], f"--text={cut}", f"--output-file={FONT}", "--flavor=woff2", "--layout-features=*", "--name-IDs=*"])
    listed.write_text(cut + "\n", encoding="utf-8", newline="\n")
    print(FONT.stat().st_size)
