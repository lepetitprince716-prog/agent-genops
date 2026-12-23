#!/usr/bin/env python3
"""Write the README pictures in this folder from the tool outputs in inputs/.

Standard library only; running it twice writes byte-identical files. capture.py refreshes inputs/.
theme.py holds the colours and fonts, exchange.py the request-to-next-step pictures, and pixels.py
the opening picture, the module cards and the wordmark.
"""
from pathlib import Path

import exchange
import pixels
from theme import check_contrast

HERE = Path(__file__).resolve().parent


def main():
    check_contrast()
    count = 0
    for name, svg in (*exchange.pictures(), *pixels.pictures()):
        assert len(svg.encode()) < 300_000
        (HERE / name).write_text(svg, encoding="utf-8", newline="\n")
        count += 1
    print(f"{count} pictures written")


if __name__ == "__main__":
    main()
