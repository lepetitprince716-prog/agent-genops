"""Validate models.json, sum bundle sizes, and optionally re-check sizes online without downloading."""

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

DEFAULT = Path(__file__).with_name("models.json")
FOLDERS = frozenset({
    "background_removal", "checkpoints", "clip_vision", "diffusion_models", "geometry_estimation",
    "latent_upscale_models", "loras", "model_patches", "text_encoders", "upscale_models", "vae",
})
TIERS = (8, 12, 16)
SHA256 = re.compile(r"[0-9a-f]{64}")
MATCHES = ("size+sha256", "size-only")


def source_url(source: dict) -> str:
    host = source["host"]
    if host == "huggingface":
        return f"https://huggingface.co/{source['repo']}/resolve/{source['revision']}/{quote(source['path'])}"
    if host == "modelscope":
        query = urlencode({"Revision": source["revision"], "FilePath": source["path"]})
        return f"https://modelscope.cn/api/v1/models/{source['repo']}/repo?{query}"
    return source["url"]


def bundle_bytes(data: dict, bundle: dict) -> int:
    sizes = {f["id"]: f["bytes"] for f in data["files"]}
    return sum(sizes[i] for i in bundle["files"])


def _duplicates(values) -> list:
    seen, twice = set(), []
    for value in values:
        if value in seen:
            twice.append(value)
        seen.add(value)
    return twice


def _https(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(parts.netloc)


def _file_errors(entry: dict) -> list[str]:
    errors = []
    name = entry["id"]
    if entry["folder"] not in FOLDERS:
        errors.append(f"{name}: unknown folder {entry['folder']}")
    if not entry["name"] or "/" in entry["name"] or "\\" in entry["name"] or entry["name"].startswith("."):
        errors.append(f"{name}: file name must be a plain name")
    if type(entry["bytes"]) is not int or entry["bytes"] <= 0:
        errors.append(f"{name}: bytes must be a positive integer")
    if not SHA256.fullmatch(entry["sha256"]):
        errors.append(f"{name}: sha256 must be 64 lowercase hex digits")
    if type(entry["gated"]) is not bool:
        errors.append(f"{name}: gated must be true or false")
    licence = entry["licence"]
    if not licence["id"] or not _https(licence["url"]):
        errors.append(f"{name}: licence needs an id and an https url")
    if not licence["limits"].get("zh") or not licence["limits"].get("en"):
        errors.append(f"{name}: limits need zh and en")
    for key in ("pictures_sellable", "model_in_paid_product"):
        if licence[key] not in ("yes", "no", "conditional"):
            errors.append(f"{name}: {key} must be yes, no or conditional")
    if not entry["sources"]:
        errors.append(f"{name}: no source")
    for source in entry["sources"]:
        if source["host"] not in ("huggingface", "modelscope", "github"):
            errors.append(f"{name}: unknown host {source['host']}")
            continue
        if not _https(source_url(source)):
            errors.append(f"{name}: source url must be https")
        if source["match"] not in MATCHES:
            errors.append(f"{name}: unknown match level {source['match']}")
    return errors


def validate(data: dict) -> list[str]:
    errors = []
    files, bundles = data["files"], data["bundles"]
    errors += [f"duplicate file id {i}" for i in _duplicates(f["id"] for f in files)]
    errors += [f"two files would overwrite {p}" for p in _duplicates((f["folder"], f["name"]) for f in files)]
    errors += [f"duplicate bundle id {i}" for i in _duplicates(b["id"] for b in bundles)]
    for entry in files:
        errors += _file_errors(entry)
    known = {f["id"] for f in files}
    used: set[str] = set()
    for bundle in bundles:
        name = bundle["id"]
        if bundle["tier_gb"] not in TIERS:
            errors.append(f"{name}: tier must be one of {TIERS}")
        missing = [i for i in bundle["files"] if i not in known]
        errors += [f"{name}: unknown file {i}" for i in missing]
        errors += [f"{name}: file listed twice {i}" for i in _duplicates(bundle["files"])]
        if not bundle["files"]:
            errors.append(f"{name}: empty bundle")
        if not missing and bundle["bytes"] != bundle_bytes(data, bundle):
            errors.append(f"{name}: bytes {bundle['bytes']} differs from the sum {bundle_bytes(data, bundle)}")
        used.update(bundle["files"])
    errors += [f"{i}: in no bundle" for i in sorted(known - used)]
    return errors


class _KeepHead(urllib.request.HTTPRedirectHandler):
    # urllib turns a redirected HEAD into a GET, which would download the weights.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.method = req.get_method()
        return new


@dataclass(frozen=True)
class Checked:
    size: int


@dataclass(frozen=True)
class Unchecked:
    reason: str


def remote_size(url: str, opener: urllib.request.OpenerDirector | None = None) -> Checked | Unchecked:
    opener = opener or urllib.request.build_opener(_KeepHead)
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "model-index-check/1.0"})
    try:
        with opener.open(request, timeout=30) as response:
            length = response.headers.get("Content-Length")
    except urllib.error.HTTPError as error:
        return Unchecked(f"HTTP {error.code}")
    except OSError as error:
        return Unchecked(type(error).__name__)
    return Checked(int(length)) if length else Unchecked("no Content-Length")


def online(data: dict, only: set[str]) -> int:
    wrong = 0
    for entry in data["files"]:
        if only and entry["id"] not in only:
            continue
        for source in entry["sources"]:
            result = remote_size(source_url(source))
            if isinstance(result, Unchecked):
                print(f"  ?     {entry['id']} {source['host']}: {result.reason}")
            elif result.size != entry["bytes"]:
                wrong += 1
                print(f"  WRONG {entry['id']} {source['host']}: {result.size} != {entry['bytes']}")
            else:
                print(f"  ok    {entry['id']} {source['host']}")
    return wrong


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--sum", action="store_true", help="rewrite bundle sizes from the file list")
    parser.add_argument("--online", nargs="*", metavar="ID", help="HEAD the sources, all files or the given ids")
    args = parser.parse_args(argv)
    data = json.loads(args.path.read_text("utf-8"))
    if args.sum:
        for bundle in data["bundles"]:
            bundle["bytes"] = bundle_bytes(data, bundle)
        args.path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")
    errors = validate(data)
    for error in errors:
        print("ERROR", error)
    if errors:
        return 1
    for bundle in data["bundles"]:
        print(f"{bundle['id']:28} {bundle['bytes'] / 1e9:7.2f} GB")
    print(f"{len(data['files'])} files, {len(data['bundles'])} bundles: ok")
    if args.online is not None:
        return 1 if online(data, set(args.online)) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
