"""For whoever builds the pack: brings a part that is an unchanged copy of a repository of its own up to that repository.

    python underlight/setup/renew_copy.py moss/accel [commit or branch]

`source.json` beside the copy names the repository, the commit and the files. The part's own test holds the copy to it.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]


def fetched(address: str) -> bytes:
    with urllib.request.urlopen(address, timeout=60) as answer:
        return answer.read()


def renew(part: str, wanted: str = "HEAD") -> str:
    place = PACK / part
    source = json.loads((place / "source.json").read_text("utf-8"))
    name = source["repository"].removeprefix("https://github.com/")
    commit = json.loads(fetched(f"https://api.github.com/repos/{name}/commits/{wanted}"))["sha"]
    there = [entry["path"] for entry in json.loads(fetched(f"https://api.github.com/repos/{name}/git/trees/{commit}"))["tree"]]
    texts = {file: fetched(f"https://raw.githubusercontent.com/{name}/{commit}/{file}").replace(b"\r\n", b"\n") for file in source["files"]}
    files = {file: hashlib.sha256(text).hexdigest() for file, text in texts.items()}
    changed = [file for file in files if files[file] != source["files"][file]]
    for file in changed:
        (place / file).write_bytes(texts[file])
    (place / "source.json").write_text(json.dumps(source | {"commit": commit, "files": files}, indent=1) + "\n", encoding="utf-8", newline="\n")
    left = [file for file in there if file.endswith(".py") and file not in files and file != "__init__.py"]
    return f"{part} is {name} at {commit[:7]}. Changed: {', '.join(changed) or 'nothing'}." + (f" There but not copied: {', '.join(left)}." if left else "")


if __name__ == "__main__":
    print(renew(*sys.argv[1:]))
