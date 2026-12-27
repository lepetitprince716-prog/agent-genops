#!/usr/bin/env python3
"""Numbered contact sheets for Midjourney jobs, with a sibling JSON index.

Subcommands:
  sheet.py draft <job_dir> <out.jpg> [--srefs c1,c2,... | --jobs-jsonl path --name N] [--cols 6] [--tile 260] [--title "..."] [--manifest m.json]
  sheet.py matrix <round_dir> <out.jpg> [--jobs-jsonl path] [--names a,b] [--tile 300] [--prefer full|thumb] [--title "..."] [--manifest m.json]
  sheet.py grid <out.jpg> --inputs <file_or_dir>... [--cols 4] [--tile 340] [--title "..."] [--manifest m.json]
  sheet.py <dir> <prefix> [<prefix> ...]   (legacy 2x2 per prefix, no index)

Every draft/matrix/grid run writes <out_stem>.index.json next to the JPG
(schema mj-sheet-index-v1) and reports its path as "index" in the stdout JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

BG = (16, 17, 22)
CARD_BG = (24, 26, 33)
LABEL_BG = (20, 22, 29)
ACCENT = (255, 204, 92)
TEXT = (236, 238, 244)
MUTED = (158, 165, 180)
IMG_EXTS = {".png", ".webp", ".jpg", ".jpeg"}

INDEX_SCHEMA = "mj-sheet-index-v1"
SIZE_TAGS = ("384", "640")
SID_RE = re.compile(r"^(S\d{2,3})(?:_|$)")
JOB8_RE = re.compile(r"^[0-9a-f]{8}$", re.IGNORECASE)
UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(os.getenv("MJ_FONT", "DejaVuSans.ttf"), size=size)
    except OSError:
        return ImageFont.load_default(size=size)


def sorted_images(folder: Path) -> list[Path]:
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS]

    def key(p: Path) -> tuple[int, str]:
        m = re.search(r"_(\d+)(?:_\d+)?$", p.stem)
        return (int(m.group(1)) if m else 9999, p.name)

    return sorted(files, key=key)


def make_tile(img_path: Path, num: int, label: str, tile_w: int, tile_h: int, font) -> Image.Image:
    label_h = 32
    card = Image.new("RGB", (tile_w, tile_h + label_h), CARD_BG)
    with Image.open(img_path) as im:
        fitted = ImageOps.contain(im.convert("RGB"), (tile_w, tile_h), Image.Resampling.LANCZOS)
    card.paste(fitted, ((tile_w - fitted.width) // 2, (tile_h - fitted.height) // 2))
    draw = ImageDraw.Draw(card)
    draw.rectangle([0, tile_h, tile_w, tile_h + label_h], fill=LABEL_BG)
    num_tag = f"{num:02d}"
    draw.rectangle([4, tile_h + 4, 38, tile_h + label_h - 4], fill=(44, 48, 62))
    draw.text((9, tile_h + 7), num_tag, fill=ACCENT, font=font)
    draw.text((44, tile_h + 7), label[:36], fill=TEXT, font=font)
    return card


def render_grid_sheet(
    items: list[tuple[Path, str]],
    out: Path,
    cols: int,
    tile_w: int,
    title: str,
) -> Path:
    if not items:
        raise SystemExit("sheet.py: no images found")
    with Image.open(items[0][0]) as first:
        ratio = first.height / max(first.width, 1)
    tile_h = max(120, int(round(tile_w * ratio)))
    gap = 10
    margin = 18
    top_h = 44 if title else 0
    rows = (len(items) + cols - 1) // cols
    card_h = tile_h + 32
    canvas_w = margin * 2 + cols * tile_w + (cols - 1) * gap
    canvas_h = margin * 2 + top_h + rows * card_h + (rows - 1) * gap

    canvas = Image.new("RGB", (canvas_w, canvas_h), BG)
    draw = ImageDraw.Draw(canvas)
    title_font = load_font(20)
    tile_font = load_font(15)
    if title:
        draw.text((margin, margin + 8), title, fill=TEXT, font=title_font)

    for idx, (path, label) in enumerate(items, start=1):
        r, c = divmod(idx - 1, cols)
        x = margin + c * (tile_w + gap)
        y = margin + top_h + r * (card_h + gap)
        canvas.paste(make_tile(path, idx, label, tile_w, tile_h, tile_font), (x, y))

    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, format="JPEG", quality=90, optimize=True)
    return out


# --- index -----------------------------------------------------------------


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_image_name(path: Path) -> tuple[str | None, int | None, str | None]:
    """Split a tile filename into (job8, index, size tag).

    Handles <job8>_<idx>, <job8>_<idx>_640, <job8>_<uuid>_<idx>,
    <uuid>_<idx> and the prefixless <idx>_640 form.
    """
    parts = path.stem.split("_")
    size = None
    if parts and parts[-1] in SIZE_TAGS:
        size = parts.pop()
    index = None
    if parts and parts[-1].isdigit():
        index = int(parts.pop())
    prefix = None
    if parts:
        tail = parts[-1]
        if UUID_RE.match(tail):
            prefix = tail[:8].lower()
        elif JOB8_RE.match(tail):
            prefix = tail.lower()
        elif JOB8_RE.match(parts[0]):
            prefix = parts[0].lower()
    return prefix, index, size


def is_thumb_size(size: str | None) -> bool:
    return size in SIZE_TAGS


def manifest_entries(path: Path) -> list[dict]:
    """Read an explicit file list: strings or objects with file/path."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"sheet.py: cannot read manifest {path}: {exc}") from exc
    if isinstance(data, dict):
        entries = data.get("tiles") or data.get("files") or data.get("images")
        if entries is None:
            raise SystemExit("sheet.py: manifest needs a tiles/files/images list")
    else:
        entries = data
    if not isinstance(entries, list):
        raise SystemExit("sheet.py: manifest must be a list")
    out: list[dict] = []
    for i, entry in enumerate(entries, 1):
        if isinstance(entry, str):
            entry = {"file": entry}
        if not isinstance(entry, dict):
            raise SystemExit(f"sheet.py: manifest entry {i} is not a string or object")
        raw = entry.get("file") or entry.get("path")
        if not raw:
            raise SystemExit(f"sheet.py: manifest entry {i} has no file")
        resolved = Path(raw)
        if not resolved.is_absolute():
            resolved = path.parent / resolved
        item = dict(entry)
        item["file"] = resolved
        out.append(item)
    return out


def sheet_id(out: Path) -> str:
    m = SID_RE.match(out.stem)
    return m.group(1) if m else out.stem


def source_size_of(paths: list[Path]) -> str:
    tags = set()
    for p in paths:
        _, _, size = parse_image_name(p)
        tags.add(size or "full")
    return tags.pop() if len(tags) == 1 else "mixed"


def build_index_tiles(out: Path, rows: list[dict]) -> list[dict]:
    tiles = []
    for n, row in enumerate(rows, 1):
        path: Path = row["path"]
        rel = Path(os.path.relpath(path.resolve(), out.parent.resolve())).as_posix()
        tiles.append(
            {
                "n": n,
                "job_id": row.get("job_id") or None,
                "index": row.get("index"),
                "file": rel,
                "sha256": sha256_file(path),
                "sref": row.get("sref") or None,
                "name": row.get("name") or None,
            }
        )
    return tiles


def write_sheet_index(out: Path, cols: int, rows: list[dict]) -> Path:
    index_path = out.parent / f"{out.stem}.index.json"
    payload = {
        "schema": INDEX_SCHEMA,
        "sid": sheet_id(out),
        "image": out.name,
        "created_at": utc_now(),
        "cols": cols,
        "source_size": source_size_of([r["path"] for r in rows]),
        "tiles": build_index_tiles(out, rows),
    }
    index_path.parent.mkdir(parents=True, exist_ok=True)
    # Write beside the target and replace, so a reader never sees half a file.
    tmp = index_path.with_name(index_path.name + ".partial")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(index_path)
    return index_path


def label_for(prefix: str | None, index: int | None, fallback: str) -> str:
    if prefix and index is not None:
        return f"{prefix}_{index}"
    return fallback


def read_jobs_meta(path: Path | None, name: str) -> dict:
    if not path or not path.exists():
        return {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("name") and rec["name"] == name:
            return rec
    return {}


# --- subcommands -----------------------------------------------------------


def cmd_draft(argv: list[str]) -> None:
    p = argparse.ArgumentParser(prog="sheet.py draft")
    p.add_argument("job_dir", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--srefs", default="")
    p.add_argument("--jobs-jsonl", type=Path, default=None)
    p.add_argument("--name", default="")
    p.add_argument("--cols", type=int, default=6)
    p.add_argument("--tile", type=int, default=260)
    p.add_argument("--title", default="")
    p.add_argument("--manifest", type=Path, default=None)
    args = p.parse_args(argv)

    srefs = [s.strip() for s in args.srefs.split(",") if s.strip()]
    rec = read_jobs_meta(args.jobs_jsonl, args.name or args.job_dir.name)
    if not srefs and rec:
        srefs = [str(c) for c in (rec.get("sref_codes") or [])]

    if args.manifest:
        entries = manifest_entries(args.manifest)
    else:
        entries = [{"file": img} for img in sorted_images(args.job_dir)]

    rows = []
    for i, entry in enumerate(entries):
        img = Path(entry["file"])
        prefix, index, _ = parse_image_name(img)
        job_id = entry.get("job_id") or rec.get("job_id")
        index = entry.get("index") if entry.get("index") is not None else index
        sref = entry.get("sref")
        if sref is None and i < len(srefs):
            sref = srefs[i]
        if sref is not None:
            label = f"sref {sref}"
        else:
            job8 = str(job_id)[:8] if job_id else prefix
            label = label_for(job8, index, img.stem)
        rows.append(
            {
                "path": img,
                "label": label,
                "job_id": job_id,
                "index": index if index is not None else i,
                "sref": sref,
                "name": entry.get("name") or rec.get("name"),
            }
        )

    title = args.title or f"Draft Style Gacha ({len(rows)} styles) — {args.job_dir.name}"
    out = render_grid_sheet([(r["path"], r["label"]) for r in rows], args.out, args.cols, args.tile, title)
    index_path = write_sheet_index(out, args.cols, rows)
    print(
        json.dumps(
            {
                "out": str(out),
                "count": len(rows),
                "srefs_labelled": min(len(rows), len(srefs)),
                "index": str(index_path),
            }
        )
    )


def select_four(images: list[Path], prefer: str) -> list[tuple[Path, int]]:
    """One file per index, 0..3 at most; never the same index twice."""
    by_index: dict[int, list[tuple[Path, str | None]]] = {}
    unparsed: list[Path] = []
    for img in images:
        _, index, size = parse_image_name(img)
        if index is None:
            unparsed.append(img)
        else:
            by_index.setdefault(index, []).append((img, size))

    def rank(item: tuple[Path, str | None]) -> tuple[int, int, str]:
        img, size = item
        kind = "thumb" if is_thumb_size(size) else "full"
        # Larger thumbs first when both 384 and 640 are present.
        return (0 if kind == prefer else 1, -(int(size) if size else 0), img.name)

    selected = [(min(by_index[idx], key=rank)[0], idx) for idx in sorted(by_index)]
    if not selected and unparsed:
        selected = [(img, i) for i, img in enumerate(sorted(unparsed))]
    selected.sort(key=lambda item: item[1])
    return selected[:4]


def cmd_matrix(argv: list[str]) -> None:
    p = argparse.ArgumentParser(prog="sheet.py matrix")
    p.add_argument("round_dir", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--jobs-jsonl", type=Path, default=None)
    p.add_argument("--names", default="")
    p.add_argument("--tile", type=int, default=300)
    p.add_argument("--title", default="")
    p.add_argument("--prefer", choices=("full", "thumb"), default="full")
    p.add_argument("--manifest", type=Path, default=None)
    args = p.parse_args(argv)

    meta: dict[str, dict] = {}
    jpath = args.jobs_jsonl or (args.round_dir / "jobs.jsonl")
    if jpath.exists():
        for line in jpath.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("name"):
                meta[str(rec["name"])] = rec

    rows_data: list[tuple[str, str, list[tuple[Path, int]]]] = []
    if args.manifest:
        entries = manifest_entries(args.manifest)
        folders: dict[str, list[dict]] = {}
        for entry in entries:
            folder = Path(entry["file"]).parent
            folders.setdefault(folder.name, []).append(entry)
        for name, items in folders.items():
            rec = meta.get(name, {})
            picks = []
            for pos, entry in enumerate(items):
                img = Path(entry["file"])
                _, parsed_index, _ = parse_image_name(img)
                index = entry.get("index") if entry.get("index") is not None else parsed_index
                picks.append((img, index if index is not None else pos))
            rows_data.append((name, matrix_sub(rec), picks))
    else:
        if args.names:
            order = [n.strip() for n in args.names.split(",") if n.strip()]
            folders = [args.round_dir / n for n in order if (args.round_dir / n).is_dir()]
        elif meta:
            folders = [args.round_dir / n for n in meta.keys() if (args.round_dir / n).is_dir()]
        else:
            folders = sorted(d for d in args.round_dir.iterdir() if d.is_dir() and d.name not in ("sheets", "pages"))
        for f in folders:
            picks = select_four(sorted_images(f), args.prefer)
            if not picks:
                continue
            rows_data.append((f.name, matrix_sub(meta.get(f.name, {})), picks))

    if not rows_data:
        raise SystemExit("sheet.py matrix: no job folders with images")

    with Image.open(rows_data[0][2][0][0]) as first:
        ratio = first.height / max(first.width, 1)
    tile_w = args.tile
    tile_h = max(140, int(round(tile_w * ratio)))
    cols = max(len(r[2]) for r in rows_data)
    gap = 12
    margin = 20
    top_h = 46
    row_hdr_h = 34
    card_h = tile_h + 32
    row_block_h = row_hdr_h + card_h

    canvas_w = margin * 2 + cols * tile_w + (cols - 1) * gap
    canvas_h = margin * 2 + top_h + len(rows_data) * row_block_h + (len(rows_data) - 1) * 16
    canvas = Image.new("RGB", (canvas_w, canvas_h), BG)
    draw = ImageDraw.Draw(canvas)
    title_font = load_font(20)
    hdr_font = load_font(17)
    tile_font = load_font(15)

    draw.text((margin, margin + 8), args.title or f"Midjourney Matrix — {args.round_dir.name}", fill=TEXT, font=title_font)

    counter = 1
    index_rows: list[dict] = []
    for r_idx, (name, sub, picks) in enumerate(rows_data):
        ry = margin + top_h + r_idx * (row_block_h + 16)
        hdr = f"Row {r_idx + 1:02d} | {name}" + (f"   ({sub})" if sub else "")
        draw.text((margin, ry + 6), hdr, fill=ACCENT, font=hdr_font)
        rec = meta.get(name, {})
        job8 = str(rec.get("job_id") or "")[:8]
        for c_idx, (img, index) in enumerate(picks):
            prefix, _, _ = parse_image_name(img)
            x = margin + c_idx * (tile_w + gap)
            y = ry + row_hdr_h
            label = label_for(job8 or prefix, index, img.stem)
            canvas.paste(make_tile(img, counter, label, tile_w, tile_h, tile_font), (x, y))
            index_rows.append(
                {
                    "path": img,
                    "job_id": rec.get("job_id"),
                    "index": index,
                    "name": name,
                }
            )
            counter += 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(args.out, format="JPEG", quality=90, optimize=True)
    index_path = write_sheet_index(args.out, cols, index_rows)
    print(
        json.dumps(
            {
                "out": str(args.out),
                "rows": len(rows_data),
                "tiles": counter - 1,
                "index": str(index_path),
            }
        )
    )


def matrix_sub(rec: dict) -> str:
    sub = ""
    if rec.get("sref_codes"):
        sub += f"sref={','.join(rec['sref_codes'][:2])} "
    if rec.get("personalization"):
        sub += f"p={','.join(rec['personalization'])} "
    if rec.get("job_id"):
        sub += f"job={str(rec['job_id'])[:8]}"
    return sub.strip()


def cmd_grid(argv: list[str]) -> None:
    p = argparse.ArgumentParser(prog="sheet.py grid")
    p.add_argument("out", type=Path)
    p.add_argument("--inputs", nargs="+", required=True)
    p.add_argument("--cols", type=int, default=4)
    p.add_argument("--tile", type=int, default=340)
    p.add_argument("--title", default="")
    p.add_argument("--manifest", type=Path, default=None)
    args = p.parse_args(argv)

    entries: list[tuple[Path, dict]] = []
    if args.manifest:
        entries = [(Path(e["file"]), e) for e in manifest_entries(args.manifest)]
    else:
        for raw in args.inputs:
            pth = Path(raw)
            if pth.is_dir():
                for img in sorted_images(pth):
                    entries.append((img, {"name": pth.name}))
            elif pth.is_file():
                entries.append((pth, {}))

    rows = []
    for i, (img, entry) in enumerate(entries):
        prefix, index, _ = parse_image_name(img)
        job_id = entry.get("job_id")
        index = entry.get("index") if entry.get("index") is not None else index
        job8 = str(job_id)[:8] if job_id else prefix
        rows.append(
            {
                "path": img,
                "label": label_for(job8, index, img.stem),
                "job_id": job_id,
                "index": index if index is not None else i,
                "sref": entry.get("sref"),
                "name": entry.get("name"),
            }
        )

    out = render_grid_sheet(
        [(r["path"], r["label"]) for r in rows], args.out, args.cols, args.tile, args.title or args.out.stem
    )
    index_path = write_sheet_index(out, args.cols, rows)
    print(json.dumps({"out": str(out), "count": len(rows), "index": str(index_path)}))


def cmd_legacy(argv: list[str]) -> None:
    root = Path(argv[0])
    for prefix in argv[1:]:
        imgs = [p for p in sorted_images(root) if p.name.startswith(f"{prefix}_")][:4]
        if not imgs:
            continue
        out = root / f"{prefix}_sheet.jpg"
        render_grid_sheet([(p, p.stem) for p in imgs], out, 2, 420, prefix)
        print(out)


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sub = sys.argv[1]
    if sub == "draft":
        cmd_draft(sys.argv[2:])
    elif sub == "matrix":
        cmd_matrix(sys.argv[2:])
    elif sub == "grid":
        cmd_grid(sys.argv[2:])
    else:
        cmd_legacy(sys.argv[1:])


if __name__ == "__main__":
    main()
