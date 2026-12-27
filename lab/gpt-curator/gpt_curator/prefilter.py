"""Deterministic file and pixel hygiene, followed by a fail-closed SFW gate."""

import hashlib
import json
import math
import os
import re
import shlex
import subprocess
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
_EXCLUDED = {".pending", "_quarantine", "quarantine_sfw"}
GATE_BATCH_SIZE = 64


class SFWGateRequiredError(ValueError):
    pass


class GateError(RuntimeError):
    pass


def pillow_image():
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required for pixel checks and contact sheets.") from exc
    return Image


def rgb_pixels(image):
    data = image.tobytes()
    return zip(data[::3], data[1::3], data[2::3])


@dataclass(frozen=True)
class ImageItem:
    path: Path
    sha256: str
    width: int | None = None
    height: int | None = None

    def to_dict(self):
        return asdict(self) | {"path": str(self.path)}


@dataclass
class PrefilterResult:
    accepted: list[ImageItem]
    rejected: list[dict]
    sfw_gate: str

    def to_dict(self):
        return {
            "sfw_gate": self.sfw_gate,
            "accepted": [item.to_dict() for item in self.accepted],
            "rejected": self.rejected,
        }


def sha256_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def scan_images(input_dir, recursive=False):
    root = Path(input_dir).resolve()
    if not root.is_dir():
        raise ValueError(f"input is not a directory: {root}")
    if root.name in _EXCLUDED or root.name.startswith("._"):
        return []
    images = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if recursive and name not in _EXCLUDED and not name.startswith("._")]
        for name in files:
            path = Path(directory) / name
            if name.startswith("._") or name in _EXCLUDED or path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            if not path.is_symlink() and path.is_file():
                images.append(path)
    return sorted(images)


def _command_parts(command):
    parts = shlex.split(command) if isinstance(command, str) else list(command)
    if not parts or not parts[0]:
        raise ValueError("gate command is empty")
    return parts


def gate_argv(command, paths, *, dataset=None):
    parts = _command_parts(command)
    files = list(map(str, paths))
    argv = []
    inserts_paths = False
    for part in parts:
        if part == "{files}":
            argv.extend(files)
            inserts_paths = True
        elif part == "{dataset}" and dataset is not None:
            argv.append(str(dataset))
            inserts_paths = True
        else:
            argv.append(part)
    return argv if inserts_paths else argv + files


def require_gate(command, *, require_sfw_gate=True, allow_unverified_sfw=False):
    if command is None and require_sfw_gate and not allow_unverified_sfw:
        raise SFWGateRequiredError(
            "SFW gate required: provide --sfw-gate-cmd or explicitly use --allow-unverified-sfw."
        )


def _gate_rows(stdout):
    try:
        payload = json.loads(stdout)
    except ValueError:
        rows = []
        for line in stdout.splitlines():
            match = re.fullmatch(r"(PASS|FAIL|UNVERIFIED)\s+(.+?)\s*", line.strip())
            if match:
                verdict, name = match.groups()
                name = re.split(r"\s{2,}(?:exp=|\(no rating)", name, maxsplit=1)[0]
                rows.append((name, verdict))
        if rows:
            return rows, True
        raise GateError("SFW gate returned no JSON results or PASS/FAIL lines.") from None

    rows = []
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        for row in payload["results"]:
            if not isinstance(row, dict) or not isinstance(row.get("path"), str):
                raise GateError("Invalid SFW gate result row.")
            verdict = row.get("verdict")
            if "ok" in row:
                if type(row["ok"]) is not bool:
                    raise GateError("SFW gate 'ok' must be a boolean.")
                inferred = "PASS" if row["ok"] else "FAIL"
                if verdict is not None and verdict != inferred:
                    raise GateError("Conflicting SFW gate results.")
                verdict = inferred
            if verdict not in ("PASS", "FAIL", "UNVERIFIED"):
                raise GateError("Unknown SFW gate verdict.")
            rows.append((row["path"], verdict))
    elif isinstance(payload, dict) and ("passed" in payload or "failed" in payload):
        for field, verdict in (("passed", "PASS"), ("failed", "FAIL")):
            names = payload.get(field, [])
            if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
                raise GateError("SFW gate passed/failed lists must contain paths.")
            rows.extend((name, verdict) for name in names)
    else:
        raise GateError("SFW gate returned an unsupported JSON response.")
    return rows, False


def sfw_statuses(paths, command, *, require_sfw_gate=True, allow_unverified_sfw=False):
    require_gate(command, require_sfw_gate=require_sfw_gate, allow_unverified_sfw=allow_unverified_sfw)
    if command is None:
        return {Path(path).resolve(): "BYPASSED" for path in paths}
    argv = _command_parts(command)
    paths = list(dict.fromkeys(Path(path).resolve() for path in paths))
    statuses = {}
    basename_counts = Counter(path.name for path in paths)
    for start in range(0, len(paths), GATE_BATCH_SIZE):
        batch = paths[start:start + GATE_BATCH_SIZE]
        expected = set(batch)
        basenames = {path.name: path for path in batch if basename_counts[path.name] == 1}
        try:
            result = subprocess.run(gate_argv(argv, batch), capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
            raise GateError(f"SFW gate could not run: {exc}") from exc
        if result.returncode not in (0, 1):
            raise GateError(f"SFW gate exited with {result.returncode}.")
        rows, permit_basename = _gate_rows(result.stdout)
        matched = {}
        for name, verdict in rows:
            path = Path(name).resolve()
            if permit_basename and Path(name).name == name:
                path = basenames.get(name)
            if path not in expected or path in matched:
                raise GateError("SFW gate returned an unknown, ambiguous, or duplicate path.")
            matched[path] = verdict
        if result.returncode == 1 and all(matched.get(path) == "PASS" for path in batch):
            raise GateError("SFW gate exited nonzero despite reporting only PASS.")
        statuses.update({path: matched.get(path, "UNVERIFIED") for path in batch})
    return statuses


def _pixel_info(path, Image, min_short_side, max_aspect_ratio, drop_monochrome):
    try:
        with Image.open(path) as image:
            width, height = image.size
            if min(width, height) < min_short_side:
                return "low_resolution"
            if max(width, height) / max(1, min(width, height)) > max_aspect_ratio:
                return "extreme_aspect_ratio"
            image.load()
            bands = image.getbands()
            if "A" in bands or "a" in bands or image.info.get("transparency") is not None:
                normalized = (image.convert("LA") if image.mode == "La" else image).convert("RGBA")
                if normalized.getchannel("A").getextrema()[0] < 250:
                    return "transparency"
            rgb = image.convert("RGB")
            if drop_monochrome:
                sample = rgb.resize((64, 64), Image.Resampling.BOX)
                colored = sum(max(pixel) - min(pixel) >= 12 for pixel in rgb_pixels(sample))
                if colored < 0.01 * 64 * 64:
                    return "monochrome"
            values = rgb.convert("L").resize((9, 8), Image.Resampling.LANCZOS).tobytes()
            dhash = 0
            for i in range(72):
                if i % 9 != 8:
                    dhash = (dhash << 1) | (values[i] > values[i + 1])
            return width, height, dhash
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return "corrupt_decode"


def _near_duplicate_filter(scored, threshold):
    # With at most k differing bits, at least one of k+1 disjoint bands matches.
    widths = [range(64 * i // (threshold + 1), 64 * (i + 1) // (threshold + 1))
              for i in range(threshold + 1)] if threshold < 64 else [range(64)]
    masks = [(band.start, (1 << len(band)) - 1) for band in widths]
    buckets = defaultdict(list)
    kept, duplicates = [], []
    for item, dhash in sorted(scored, key=lambda pair: (-pair[0].width * pair[0].height, pair[0].path)):
        keys = [(shift, (dhash >> shift) & mask) for shift, mask in masks]
        candidates = {index for key in keys for index in buckets[key]}
        if threshold == 64 and kept:
            candidates = {0}
        match = min((i for i in candidates if (dhash ^ kept[i][1]).bit_count() <= threshold), default=None)
        if match is not None:
            duplicates.append((item, kept[match][0]))
        else:
            for key in keys:
                buckets[key].append(len(kept))
            kept.append((item, dhash))
    return [item for item, _ in kept], duplicates


def prefilter_pool(
    input_dir, ledger=None, *, recursive=False, min_short_side=512, max_aspect_ratio=3.0,
    near_dup_hamming=4, drop_monochrome=False, skip_pixels=False, sfw_gate_cmd=None,
    require_sfw_gate=True, allow_unverified_sfw=False,
):
    require_gate(sfw_gate_cmd, require_sfw_gate=require_sfw_gate, allow_unverified_sfw=allow_unverified_sfw)
    if not (min_short_side >= 1 and math.isfinite(max_aspect_ratio) and max_aspect_ratio >= 1
            and 0 <= near_dup_hamming <= 64):
        raise ValueError("invalid pixel hygiene limits")
    if skip_pixels and drop_monochrome:
        raise ValueError("monochrome filtering requires pixel checks")
    Image = None if skip_pixels else pillow_image()
    quarantined = ledger.quarantined_shas() if ledger else set()
    accepted, rejected, scored, seen = [], [], [], {}

    def reject(item, reason, duplicate_of=None):
        row = item.to_dict() | {"status": "FAIL", "reason": reason}
        if duplicate_of is not None:
            row["duplicate_of"] = str(duplicate_of)
        rejected.append(row)

    for path in scan_images(input_dir, recursive):
        try:
            sha = sha256_file(path)
        except OSError:
            rejected.append({"path": str(path), "sha256": None, "status": "FAIL", "reason": "unreadable_file"})
            continue
        item = ImageItem(path, sha)
        if sha in quarantined:
            reject(item, "quarantined")
        elif sha in seen:
            reject(item, "exact_duplicate", seen[sha])
        else:
            seen[sha] = path
            if Image is None:
                accepted.append(item)
                continue
            info = _pixel_info(path, Image, min_short_side, max_aspect_ratio, drop_monochrome)
            if isinstance(info, str):
                reject(item, info)
            else:
                width, height, dhash = info
                scored.append((ImageItem(path, sha, width, height), dhash))

    if Image is not None:
        accepted, duplicates = _near_duplicate_filter(scored, near_dup_hamming)
        for item, keeper in duplicates:
            reject(item, "near_duplicate", keeper.path)
    accepted.sort(key=lambda item: item.path)
    statuses = sfw_statuses(
        (item.path for item in accepted), sfw_gate_cmd, require_sfw_gate=require_sfw_gate,
        allow_unverified_sfw=allow_unverified_sfw,
    )
    passed = []
    for item in accepted:
        if statuses[item.path] in ("PASS", "BYPASSED"):
            if sha256_file(item.path) == item.sha256:
                passed.append(item)
            else:
                reject(item, "changed_during_prefilter")
        else:
            reject(item, f"sfw_{statuses[item.path].lower()}")
    return PrefilterResult(passed, sorted(rejected, key=lambda row: row["path"]),
                           "verified" if sfw_gate_cmd is not None else "bypassed")
