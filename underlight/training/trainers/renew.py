"""For whoever changes `python-3.12.txt`: look up each of its wheels and write `wheels.json` beside it.

    python underlight/training/trainers/renew.py     with a Python that has `packaging`
"""
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urljoin

from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import parse_wheel_filename

HERE = Path(__file__).resolve().parent
INDEXES = {"+cu130": "https://download.pytorch.org/whl/cu130/", "": "https://pypi.org/simple/"}
TAGS = [*cpython_tags((3, 12), ["cp312"], ["win_amd64"]), *compatible_tags((3, 12), "cp312", ["win_amd64"])]


def wheel(name: str, version: str, hashes: set[str]) -> tuple[str, dict]:
    page = next(index for mark, index in INDEXES.items() if mark in version) + f"{name}/"
    with urllib.request.urlopen(page, timeout=60) as answer:
        links = [urljoin(page, unescape(link)).replace("download-r2.pytorch.org", "download.pytorch.org") for link in re.findall(r'href="([^"]+)"', answer.read().decode())]
    fitting = []
    for link in links:
        address, _, digest = link.partition("#sha256=")
        file = unquote(address.rsplit("/", 1)[-1])
        if digest in hashes and file.endswith(".whl") and (ranks := [TAGS.index(tag) for tag in parse_wheel_filename(file)[3] if tag in TAGS]):
            fitting.append((min(ranks), file, address, digest))
    _, file, address, digest = min(fitting)
    with urllib.request.urlopen(urllib.request.Request(address, method="HEAD"), timeout=60) as answer:
        return file, {"url": address, "bytes": int(answer.headers["Content-Length"]), "sha256": digest}


def main() -> None:
    wanted = re.findall(r"^([\w.-]+)==([^\s;]+)(.*?)(?=^\S|\Z)", (HERE / "python-3.12.txt").read_text("utf-8"), re.M | re.S)
    with ThreadPoolExecutor(8) as pool:
        found = dict(pool.map(lambda one: wheel(one[0], one[1], set(re.findall(r"sha256:([0-9a-f]{64})", one[2]))), wanted))
    (HERE / "wheels.json").write_text(json.dumps(dict(sorted(found.items())), indent=1) + "\n", encoding="utf-8", newline="\n")
    print(len(found), "wheels,", sum(one["bytes"] for one in found.values()), "bytes")


if __name__ == "__main__":
    main()
