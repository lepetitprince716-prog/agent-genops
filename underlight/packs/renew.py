"""For whoever keeps the list: work out the hashes and Python packages of an offered pack and write them into `offers.json` and `wheels.json`.

    python underlight/packs/renew.py <pack id> [...]     with the Python of the newest portable ComfyUI
"""
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
# A piece of the pack lies in a folder of another name.
spec = importlib.util.spec_from_file_location("underlight", HERE.parent / "__init__.py", submodule_search_locations=[str(HERE.parent)])
sys.modules["underlight"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sys.modules["underlight"])
from underlight.packs.archive import contents_of, read_archive  # noqa: E402

PYTHONS = ("3.10", "3.11", "3.12", "3.13")
# Two distributions that write the same module. ComfyUI must end up with one of them.
SAME_MODULE = {"opencv-python": "cv2", "opencv-python-headless": "cv2", "opencv-contrib-python": "cv2", "onnxruntime": "onnxruntime", "onnxruntime-gpu": "onnxruntime"}


def plain(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def brought_by_comfy() -> dict[str, str]:
    listed = subprocess.run([sys.executable, "-B", "-s", "-m", "pip", "list", "--format", "json"], capture_output=True, text=True, check=True).stdout
    return {plain(p["name"]): p["version"] for p in json.loads(listed.splitlines()[0])}


def resolve(wanted: list[str], python: str, brought: dict[str, str]) -> dict:
    from packaging.requirements import Requirement

    own = python == f"{sys.version_info.major}.{sys.version_info.minor}"
    with tempfile.TemporaryDirectory() as away:
        held, report = Path(away, "held.txt"), Path(away, "report.json")
        held.write_text("\n".join(f"{n}=={v}" for n, v in brought.items() if own and "+" not in v), encoding="utf-8")
        subprocess.run([
            sys.executable, "-B", "-s", "-m", "pip", "install", "--dry-run", "--quiet", "--only-binary", ":all:", "--target", str(Path(away, "t")),
            "--platform", "win_amd64", "--python-version", python, "--implementation", "cp", "-c", str(held), "--report", str(report), *wanted], check=True)
        found = json.loads(report.read_text(encoding="utf-8"))["install"]
    where = {"python_version": python, "python_full_version": f"{python}.0", "sys_platform": "win32", "platform_system": "Windows", "os_name": "nt",
             "platform_machine": "AMD64", "implementation_name": "cpython", "platform_python_implementation": "CPython", "extra": ""}
    by_name = {plain(one["metadata"]["name"]): one for one in found}
    asked: dict[str, set[str]] = {}
    lock, wheels = {"wheels": [], "expects": {}}, {}
    waiting, seen = [Requirement(text) for text in wanted], set()
    while waiting:
        need = waiting.pop()
        name = plain(need.name)
        if need.marker is not None and not need.marker.evaluate(where):
            continue
        asked.setdefault(name, set()).update(r for r in str(need.specifier).split(",") if r)
        # What ComfyUI brings has its own needs met already.
        if name not in brought and name not in seen:
            seen.add(name)
            waiting += [Requirement(text) for text in by_name[name]["metadata"].get("requires_dist", [])]
    for name, ranges in sorted(asked.items()):
        range_ = ",".join(sorted(ranges))
        if name in brought:
            lock["expects"][name] = range_
            continue
        one = by_name[name]
        url = one["download_info"]["url"]
        file = url.rsplit("/", 1)[-1]
        wheels[file] = {"name": name, "url": url, "sha256": one["download_info"]["archive_info"]["hashes"]["sha256"], "bytes": size_of(url),
                        "license": licence_of(one["metadata"]), **({"module": SAME_MODULE[name]} if name in SAME_MODULE else {})}
        lock["wheels"].append({"file": file, "range": range_})
    lock["wheels"].sort(key=lambda w: w["file"])
    return {"lock": lock, "wheels": wheels}


def licence_of(metadata: dict) -> str:
    named = [c.rsplit(" :: ", 1)[-1] for c in metadata.get("classifier", []) if c.startswith("License")]
    return metadata.get("license_expression") or "; ".join(named) or (metadata.get("license") or "").split("\n")[0][:60]


def size_of(url: str) -> int:
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as answer:
        return int(answer.headers["Content-Length"])


def main() -> None:
    offers_file, wheels_file = HERE / "offers.json", HERE / "wheels.json"
    offers = json.loads(offers_file.read_text(encoding="utf-8"))
    wheels = json.loads(wheels_file.read_text(encoding="utf-8")) if wheels_file.exists() else {}
    brought = brought_by_comfy()
    for id in sys.argv[1:]:
        offer = next(o for o in offers if o["id"] == id)
        with urllib.request.urlopen(offer["url"], timeout=300) as answer:
            raw = answer.read()
        files = read_archive(raw)
        offer["bytes"], offer["contents"] = len(raw), contents_of(files)
        offer["python"] = {}
        for python in PYTHONS if offer["needs"] else ():
            try:
                found = resolve(offer["needs"], python, brought)
            except subprocess.CalledProcessError:
                print(f"{id}: nothing fits Python {python}")
                continue
            offer["python"][python] = found["lock"]
            wheels.update(found["wheels"])
            print(id, python, len(found["lock"]["wheels"]), "wheels", round(sum(found["wheels"][w["file"]]["bytes"] for w in found["lock"]["wheels"]) / 1e6), "MB", [w["file"].split("-")[0] for w in found["lock"]["wheels"]], found["lock"]["expects"])
        print(id, offer["contents"][:12], len(files), "files; install.py" if "install.py" in files else "files")
    used = {w["file"] for o in offers for lock in o["python"].values() for w in lock["wheels"]}
    wheels_file.write_text(json.dumps({f: wheels[f] for f in sorted(used)}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    offers_file.write_text(json.dumps(offers, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
