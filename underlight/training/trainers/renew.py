"""For whoever changes a list of packages: look up each of them for Windows and write `wheels.json` beside it, with sizes and hashes.

    python underlight/training/trainers/renew.py [folder of a trainer ...]     with a Python that has `packaging`

A list holds lines of `name==version`, or the whole name of a wheel where the version has four parts, which the guard of
this repository would take for the address of a computer. Hashes that stand there are kept to, those that are missing are written. What has
no wheel is told: a package of plain Python goes into `beside` of the trainer's `fetch`.
"""
import hashlib
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urljoin

from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import parse_wheel_filename

HERE = Path(__file__).resolve().parent
SIMPLE = "application/vnd.pypi.simple.v1+json"


def tags(python: str) -> list:
    version = tuple(map(int, python.split(".")))
    named = f"cp{version[0]}{version[1]}"
    return [*cpython_tags(version, [named], ["win_amd64"]), *compatible_tags(version, named, ["win_amd64"])]


def ask(address: str, **more) -> tuple[bytes, object]:
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(address, **more), timeout=60) as answer:
                return answer.read(), answer.headers
        except OSError:
            if attempt == 3:
                raise


def offered(name: str, version: str) -> list[tuple[str, str, str, int]]:
    """File, address, hash and size of everything the index has. PyTorch's tells no sizes."""
    if mark := re.search(r"\+(cu\d+)$", version):
        page = f"https://download.pytorch.org/whl/{mark[1]}/{name}/"
        links = [urljoin(page, unescape(link)).replace("download-r2.pytorch.org", "download.pytorch.org") for link in re.findall(r'href="([^"]+)"', ask(page)[0].decode())]
        return [(unquote(address.rsplit("/", 1)[-1]), address, digest, 0) for address, _, digest in (link.partition("#sha256=") for link in links)]
    told = json.loads(ask(f"https://pypi.org/simple/{name}/", headers={"Accept": SIMPLE})[0])
    return [(file["filename"], file["url"], file["hashes"]["sha256"], file["size"]) for file in told["files"]]


def wheel(name: str, version: str, hashes: set[str], fits: list) -> tuple[str, dict] | None:
    fitting = []
    for file, address, digest, size in offered(name, version):
        if file.endswith(".whl") and (not hashes or digest in hashes):
            try:
                _, there, _, marks = parse_wheel_filename(file)
            except ValueError:
                continue
            if str(there) == version and (ranks := [fits.index(tag) for tag in marks if tag in fits]):
                fitting.append((min(ranks), file, address, digest, size))
    if not fitting:
        return None
    _, file, address, digest, size = min(fitting)
    if not digest:
        print(f"{file}: the index tells no hash, so it was loaded from there once and counted")
        whole = ask(address)[0]
        digest, size = hashlib.sha256(whole).hexdigest(), len(whole)
    return file, {"url": address, "bytes": size or int(ask(address, method="HEAD")[1]["Content-Length"]), "sha256": digest}


def renew(listed: Path, python: str) -> None:
    text, fits = listed.read_text("utf-8"), tags(python)
    wanted = [(name, version, set(re.findall(r"sha256:([0-9a-f]{64})", more))) for name, version, more in re.findall(r"^([\w.-]+?)(?:==|-(?=\d[^-\s]*-\S+\.whl))([^\s;-]+)(.*?)(?=^\S|\Z)", text, re.M | re.S)]
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(lambda one: wheel(*one, fits), wanted))
    for (name, version, _), one in zip(wanted, found):
        if one is None:
            print(f"{listed.parent.name}: {name} {version} has no wheel for Python {python} on Windows")
        elif f"\n{name}==" in f"\n{text}" and not re.search(rf"(?m)^{re.escape(name)}==\S+ \\$", text):
            text = re.sub(rf"(?m)^{re.escape(name)}==\S+$", lambda line: f"{line[0]} \\\n    --hash=sha256:{one[1]['sha256']}", text)
    listed.write_text(text, encoding="utf-8", newline="\n")
    there = dict(sorted(filter(None, found)))
    listed.with_name("wheels.json").write_text(json.dumps(there, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{listed.parent.name}: {len(there)} wheels, {sum(one['bytes'] for one in there.values())} bytes")


def main() -> None:
    for folder in map(Path, sys.argv[1:] or [HERE]):
        pin = json.loads((folder / "about.json").read_text("utf-8"))["fetch"] if (folder / "about.json").is_file() else {}
        renew(folder / "packages.txt" if (folder / "packages.txt").is_file() else HERE / "python-3.12.txt", pin.get("python", "3.12"))


if __name__ == "__main__":
    main()
