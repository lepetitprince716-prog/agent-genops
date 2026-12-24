"""Check the model list: `python -m underlight.models.check [--online [id ...]]`."""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..hub import texts
from .model_list import LIST, link

HAS = {
    "files": ("id", "folder", "name", "bytes", "sha256", "sources"),
    "bundles": ("id", "name", "jobs", "offer", "terms", "needs", "files"),
    "styles": ("id", "base", "likes", "terms", "words", "strength", "files"),
    "terms": ("id", "url"),
}
"""What every entry holds."""
NEEDS = ("card_gb", "memory_gb", "easy_memory_gb")
FOLDERS = {
    "background_removal", "checkpoints", "clip_vision", "detection", "diffusion_models", "geometry_estimation",
    "latent_upscale_models", "loras", "model_patches", "text_encoders", "upscale_models", "vae",
}
HOSTS = {"huggingface": ("repo", "path", "revision"), "modelscope": ("repo", "path", "revision"), "civitai": ("version",), "github": ("url",)}
OFFERS = {"yes", "marked", "reserve"}
SHA256 = re.compile(r"[0-9a-f]{64}")
AGENT = {"User-Agent": "Mozilla/5.0 (model downloader)"}


def errors(data: dict[str, Any]) -> list[str]:
    if lacks := _lacks(data):
        return lacks
    found = []
    for part in ("files", "bundles", "styles", "terms"):
        found += [f"{name} is listed twice in {part}" for name, times in Counter(e["id"] for e in data[part]).items() if times > 1]
    found += [f"two files would overwrite {place}" for place, times in Counter((f["folder"], f["name"].lower()) for f in data["files"]).items() if times > 1]
    found += [f"{name} is a model and a style" for name in {b["id"] for b in data["bundles"]} & {s["id"] for s in data["styles"]}]
    for file in data["files"]:
        found += [f"{file['id']}: {what}" for what in _file(file)]
    known, terms = {f["id"] for f in data["files"]}, {t["id"] for t in data["terms"]}
    families = {b.get("family") for b in data["bundles"]}
    for entry in data["bundles"] + data["styles"]:
        found += [f"{entry['id']}: unknown file {file}" for file in entry["files"] if file not in known]
        if entry["terms"] not in terms:
            found.append(f"{entry['id']}: unknown terms {entry['terms']}")
    for entry in data["bundles"]:
        if not entry["files"] or entry["offer"] not in OFFERS:
            found.append(f"{entry['id']}: needs files, and an offer out of {sorted(OFFERS)}")
        if entry.get("instead", entry["id"]) not in {b["id"] for b in data["bundles"]}:
            found.append(f"{entry['id']}: unknown model {entry['instead']} to take instead")
        if entry["needs"]["easy_memory_gb"] < entry["needs"]["memory_gb"]:
            found.append(f"{entry['id']}: easy memory is below the least memory")
    for style in data["styles"]:
        if style["base"] not in families:
            found.append(f"{style['id']}: no model of the family {style['base']}")
        if style["files"] and not style.get("name"):
            found.append(f"{style['id']}: a file needs the name its maker gave it")
        if not style["files"] and not style["words"]:
            found.append(f"{style['id']}: neither a file nor words")
    used = {file for entry in data["bundles"] + data["styles"] for file in entry["files"]}
    found += [f"{file}: belongs to nothing" for file in sorted(known - used)]
    said = [(entry["id"], f"models.for.{entry['id']}") for entry in data["bundles"] + data["styles"]]
    said += [(name, f"models.terms.{name}") for name in sorted(terms)] + [(name, f"models.may.{name}") for name in sorted({b["terms"] for b in data["bundles"]})]
    return found + [f"{name}: no {key} in texts/{language}.json" for name, key in said for language in texts.LANGUAGES if key not in texts.load(language)]


def _lacks(data: dict[str, Any]) -> list[str]:
    """What an entry leaves out. Whatever reads the list stumbles over it."""
    found = []
    for part, keys in HAS.items():
        for entry in data[part]:
            name = entry.get("id") or json.dumps(entry, ensure_ascii=False)[:60]
            found += [f"{name}: no {key} in {part}" for key in keys if key not in entry]
            found += [f"{name}: no {key} in needs" for key in NEEDS if key not in entry.get("needs", NEEDS)]
            found += [f"{name}: no {key} in a source" for source in entry.get("sources", ()) for key in ("host", *HOSTS.get(source.get("host"), ())) if key not in source]
    return found


def _file(file: dict[str, Any]) -> list[str]:
    found = []
    if file["folder"] not in FOLDERS:
        found.append(f"unknown folder {file['folder']}")
    if not file["name"] or re.search(r'[\\/:*?"<>|]', file["name"]) or file["name"].startswith("."):
        found.append("not a plain file name")
    if type(file["bytes"]) is not int or file["bytes"] <= 0:
        found.append("bytes must be a positive whole number")
    if not SHA256.fullmatch(file["sha256"]):
        found.append("sha256 must be 64 lowercase hex digits")
    if not file["sources"]:
        found.append("no source")
    if "login" in file and len(file["sources"]) > 1:
        found.append("a file behind a login has no second source around it")
    for source in file["sources"]:
        if source["host"] not in HOSTS or urlsplit(link(source)).scheme != "https":
            found.append(f"source {source['host']} is not one we know over https")
    return found


def seen_online(file: dict[str, Any], source: dict[str, Any]) -> str:
    """What the source itself says about size and hash, read from the first byte only."""
    try:
        request = urllib.request.Request(link(source), headers={**AGENT, "Range": "bytes=0-0"})
        opener = urllib.request.build_opener(_Remembering())
        with opener.open(request, timeout=40) as answer:
            size = int((answer.headers.get("Content-Range") or "/0").rsplit("/", 1)[-1])
            told = getattr(request, "told_hash", "") or answer.headers.get("X-Linked-ETag", "")
    except urllib.error.HTTPError as error:
        return "login" if error.code in (401, 403) and "login" in file else f"WRONG: answers {error.code}"
    except (OSError, ValueError) as error:
        return f"WRONG: {type(error).__name__}"
    if not size and "login" in file:
        return "login"
    if size != file["bytes"]:
        return f"WRONG: {size} bytes, listed {file['bytes']}"
    told = told.strip('"')
    if SHA256.fullmatch(told):
        return "size and hash" if told == file["sha256"] else f"WRONG: hash {told}"
    return "size"


class _Remembering(urllib.request.HTTPRedirectHandler):
    """The hash stands on the first answer, which only points elsewhere."""

    def redirect_request(self, request, body, code, message, headers, address):
        onward = super().redirect_request(request, body, code, message, headers, address)
        first = getattr(request, "first", request)
        first.told_hash = headers.get("X-Linked-ETag") or getattr(first, "told_hash", "")
        onward.first = first
        return onward


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=LIST)
    parser.add_argument("--online", nargs="*", metavar="ID", help="ask every source for size and hash, for all files or these")
    args = parser.parse_args()
    data = json.loads(args.path.read_text("utf-8"))
    wrong = errors(data)
    print("\n".join(wrong) or f"{len(data['bundles'])} models, {len(data['styles'])} styles, {len(data['files'])} files: the list is sound")
    if args.online is None or wrong:
        return bool(wrong)
    holds = {entry["id"]: entry["files"] for entry in data["bundles"] + data["styles"]}
    if unknown := [name for name in args.online if name not in {f["id"] for f in data["files"]}]:
        print("\n".join(f"{name}: no file of the list" + (f", but a model with {', '.join(holds[name])}" if holds.get(name) else "") for name in unknown))
        return 1
    asked = [(f, s) for f in data["files"] if not args.online or f["id"] in args.online for s in f["sources"]]
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(lambda pair: seen_online(*pair), asked))
    for (file, source), answer in zip(asked, answers):
        print(f"{file['id']:26} {source['host']:12} {answer}")
    return any(answer.startswith("WRONG") for answer in answers)


if __name__ == "__main__":
    sys.exit(main())
