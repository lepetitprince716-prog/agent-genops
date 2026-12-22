#!/usr/bin/env python3
"""Fail-closed pre-training dataset and caption gate for diffusion/DiT LoRA & FT runs.

Checks before spending GPU compute:
  1. Dataset size floors by task type (style >= 55, character >= 20, concept >= 40, prior-override >= 200).
  2. Exact 1:1 image-caption pairing and zero AppleDouble (``._*``) artifacts.
  3. Caption linting:
       - ``tag`` mode (Anima / Danbooru-tag backbones): bans legacy quality/score tags,
         underscores outside emoticons, and verifies required trigger placement.
       - ``prose`` mode (MOSS-Image / Flux / DiT natural-language backbones): bans Danbooru
         tag soup, style/medium leakage words (for triggerless style training), and stale ``@`` triggers.
  4. Pixel-level image hygiene (when Pillow is installed; fail-closed unless ``--skip-pixels``):
       - 0 corrupt files, 0 exact SHA-256 duplicates, 0 near-duplicates (dHash hamming <= 4),
         0 true-transparent RGBA images (alpha min < 250), 0 extreme strips (aspect > 3.0),
         0 low-resolution files (short side < 512px).
  5. Cryptographically bound visual eyeball audit receipt (``EYEBALL_AUDIT.json``) tied to
     the exact sorted ``image_set_sha256`` so any silent file swap invalidates the receipt.

Python 3.9+, standard library only for metadata/caption/receipt verification; Pillow optional
for pixel checks and contact-sheet rendering.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp"})
TASK_MIN_IMAGES = {
    "style": 55,
    "character": 20,
    "concept": 40,
    "prior-override": 200,
}

BANNED_QUALITY_TAGS = frozenset({
    "masterpiece", "best quality", "high quality", "amazing quality",
    "very aesthetic", "absurdres", "highres", "newest", "recent",
    "score_9", "score_8_up", "score_7_up", "worst quality", "low quality",
})

EMOTICON_UNDERSCORES = frozenset({
    "0_0", "o_o", ">_<", "^_^", "t_t", "u_u", "x_x", ";_;", "=_=", "-_-", "q_q", "v_v",
})

TAG_SOUP_MARKERS = frozenset({
    "1girl", "2girls", "solo", "looking at viewer", "simple background", "white background",
})

STYLE_MEDIUM_LEAK_RE = re.compile(
    r"\b(?:anime[- ]style|digital illustration|digital painting|oil painting|"
    r"watercolor|gouache|impasto|brushstrokes?|brushwork|cel[- ]shaded|lineart|line art)\b",
    re.IGNORECASE,
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_image_set_sha256(imgs: list[Path]) -> tuple[str, dict[Path, str]]:
    file_hashes: dict[Path, str] = {}
    entries: list[str] = []
    for img in sorted(imgs, key=lambda p: p.name):
        digest = sha256_file(img)
        file_hashes[img] = digest
        entries.append(f"{img.name}:{digest}")
    combined = hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()
    return combined, file_hashes


def scan_flat_dataset(dataset_dir: Path) -> tuple[list[Path], list[str]]:
    errors: list[str] = []
    imgs: list[Path] = []
    if not dataset_dir.is_dir():
        return imgs, [f"MISSING_DATASET_DIR: {dataset_dir}"]
    for entry in sorted(dataset_dir.iterdir()):
        if entry.name.startswith("._"):
            errors.append(f"APPLEDOUBLE_FILE: {entry.name}")
            continue
        if entry.is_file() and entry.suffix.lower() in IMAGE_EXTS:
            imgs.append(entry)
    return imgs, errors


def audit_captions(
    imgs: list[Path],
    *,
    mode: str = "prose",
    trigger: str = "",
    allow_style_words: bool = False,
    dataset_dir: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    cap_owners: dict[str, list[str]] = {}
    expected_cap_names: set[str] = set()
    for img in imgs:
        cap_path = img.with_suffix(".txt")
        expected_cap_names.add(cap_path.name)
        cap_owners.setdefault(cap_path.name.lower(), []).append(img.name)

    for cap_key, owners in sorted(cap_owners.items()):
        if len(owners) > 1:
            errors.append(f"DUPLICATE_CAPTION_STEM: {cap_key} shared by {', '.join(owners)}")

    root_dir = dataset_dir if dataset_dir is not None else (imgs[0].parent if imgs else None)
    if root_dir is not None and root_dir.is_dir():
        for entry in sorted(root_dir.iterdir()):
            if not entry.is_file() or entry.name.startswith("._"):
                continue
            if entry.name.lower() in {"sha256sums.txt", "checksums.txt"}:
                continue
            if entry.suffix.lower() == ".txt" and entry.name not in expected_cap_names:
                errors.append(f"ORPHAN_CAPTION: {entry.name}")

    audited_caps: set[str] = set()
    for img in imgs:
        cap_path = img.with_suffix(".txt")
        cap_key = cap_path.name.lower()
        if cap_key in audited_caps:
            continue
        audited_caps.add(cap_key)
        if not cap_path.is_file():
            errors.append(f"MISSING_CAPTION: {img.name}")
            continue
        text = cap_path.read_text(encoding="utf-8", errors="strict").strip()
        if not text:
            errors.append(f"EMPTY_CAPTION: {cap_path.name}")
            continue
        if mode == "tag":
            tokens = [t.strip() for t in text.split(",") if t.strip()]
            low_tokens = [t.lower() for t in tokens]
            if trigger and (not low_tokens or trigger.lower() not in low_tokens[:2]):
                errors.append(f"TRIGGER_POSITION: {cap_path.name} missing {trigger!r} in first 2 tokens")
            for tok in low_tokens:
                if tok in BANNED_QUALITY_TAGS:
                    errors.append(f"BANNED_QUALITY_TAG: {cap_path.name} contains {tok!r}")
                elif "_" in tok and tok not in EMOTICON_UNDERSCORES and not tok.startswith("@"):
                    errors.append(f"UNDERSCORE_TAG: {cap_path.name} contains {tok!r}")
        elif mode == "prose":
            low = text.lower()
            soup_hits = [m for m in TAG_SOUP_MARKERS if re.search(rf"\b{re.escape(m)}\b", low)]
            if len(soup_hits) >= 2:
                errors.append(f"TAG_SOUP_IN_PROSE: {cap_path.name} matched {sorted(soup_hits)}")
            if not allow_style_words and STYLE_MEDIUM_LEAK_RE.search(text):
                errors.append(f"STYLE_MEDIUM_LEAK: {cap_path.name} contains style/medium cue")
            if not trigger and re.search(r"(?:^|\s)@[a-z0-9_]{3,}\b", low):
                errors.append(f"STALE_TRIGGER_IN_TRIGGERLESS: {cap_path.name}")
        else:
            raise ValueError(f"Unsupported caption mode: {mode!r}")
    return errors


def _dhash64_pil(im: Any) -> int:
    from PIL import Image

    g = im.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    px = list(g.get_flattened_data()) if hasattr(g, "get_flattened_data") else list(g.getdata())
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (1 if px[r * 9 + c] > px[r * 9 + c + 1] else 0)
    return bits


def audit_pixels(
    imgs: list[Path],
    file_hashes: dict[Path, str],
    *,
    min_short_side: int = 512,
    max_aspect_ratio: float = 3.0,
    near_dup_hamming: int = 4,
) -> list[str]:
    try:
        from PIL import Image
    except ImportError:
        return ["PIL_UNAVAILABLE: install Pillow or pass --skip-pixels for metadata-only check"]

    errors: list[str] = []
    sha_seen: dict[str, str] = {}
    dhashes: list[tuple[str, int]] = []
    for img in imgs:
        digest = file_hashes[img]
        if digest in sha_seen:
            errors.append(f"EXACT_DUPLICATE: {img.name} == {sha_seen[digest]}")
        else:
            sha_seen[digest] = img.name
        try:
            with Image.open(img) as im:
                im.load()
                w, h = im.size
                if min(w, h) < min_short_side:
                    errors.append(f"LOW_RES: {img.name} ({w}x{h} < {min_short_side}px)")
                ar = max(w / max(h, 1), h / max(w, 1))
                if ar > max_aspect_ratio:
                    errors.append(f"EXTREME_ASPECT: {img.name} ({w}x{h}, AR={ar:.2f})")
                bands = im.getbands()
                has_trns = "transparency" in im.info and im.info["transparency"] is not None
                if "A" in bands or "a" in bands or has_trns:
                    alpha = im.getchannel("A") if "A" in bands else im.convert("RGBA").getchannel("A")
                    lo, _ = alpha.getextrema()
                    if lo < 250:
                        errors.append(f"TRANSPARENT_ALPHA: {img.name} (alpha_min={lo})")
                dh = _dhash64_pil(im)
                for prev_name, prev_dh in dhashes:
                    if (dh ^ prev_dh).bit_count() <= near_dup_hamming:
                        errors.append(f"NEAR_DUPLICATE: {img.name} ~ {prev_name}")
                        break
                dhashes.append((img.name, dh))
        except Exception as exc:
            errors.append(f"CORRUPT_IMAGE: {img.name} ({exc})")
    return errors


def sign_eyeball_receipt(dataset_dir: Path, *, reviewer: str, notes: str = "") -> Path:
    imgs, scan_errs = scan_flat_dataset(dataset_dir)
    if scan_errs or not imgs:
        raise ValueError(f"Cannot sign empty/invalid dataset: {scan_errs}")
    img_sha, _ = compute_image_set_sha256(imgs)
    receipt = {
        "schema": "pretrain_gate.eyeball_audit.v1",
        "reviewed_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reviewer": reviewer,
        "image_count": len(imgs),
        "image_set_sha256": img_sha,
        "notes": notes,
    }
    out = dataset_dir / "EYEBALL_AUDIT.json"
    out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def verify_eyeball_receipt(dataset_dir: Path, expected_sha: str, expected_count: int) -> list[str]:
    receipt_path = dataset_dir / "EYEBALL_AUDIT.json"
    if not receipt_path.is_file():
        return [f"MISSING_EYEBALL_AUDIT: {receipt_path.name} not found in {dataset_dir}"]
    try:
        data = json.loads(receipt_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"INVALID_EYEBALL_AUDIT_JSON: {exc}"]
    errs: list[str] = []
    if data.get("image_set_sha256") != expected_sha:
        errs.append("EYEBALL_SHA_MISMATCH: dataset files changed since EYEBALL_AUDIT.json was signed")
    if int(data.get("image_count", -1)) != expected_count:
        errs.append(f"EYEBALL_COUNT_MISMATCH: receipt={data.get('image_count')} actual={expected_count}")
    if not str(data.get("reviewer", "")).strip():
        errs.append("EYEBALL_MISSING_REVIEWER")
    return errs


def verify_dataset(
    dataset_dir: Path,
    *,
    task: str = "style",
    caption_mode: str = "prose",
    trigger: str = "",
    allow_style_words: bool = False,
    min_images: int | None = None,
    skip_pixels: bool = False,
    require_eyeball: bool = True,
) -> dict[str, Any]:
    imgs, errors = scan_flat_dataset(dataset_dir)
    floor = min_images if min_images is not None else TASK_MIN_IMAGES[task]
    if len(imgs) < floor:
        errors.append(f"UNDER_FLOOR: found {len(imgs)} images, task {task!r} requires >= {floor}")
    img_sha, file_hashes = compute_image_set_sha256(imgs)
    errors.extend(
        audit_captions(
            imgs,
            mode=caption_mode,
            trigger=trigger,
            allow_style_words=allow_style_words,
            dataset_dir=dataset_dir,
        )
    )
    if not skip_pixels:
        errors.extend(audit_pixels(imgs, file_hashes))
    if require_eyeball:
        errors.extend(verify_eyeball_receipt(dataset_dir, img_sha, len(imgs)))
    return {
        "ok": len(errors) == 0,
        "dataset_dir": str(dataset_dir),
        "image_count": len(imgs),
        "image_set_sha256": img_sha,
        "errors": errors,
    }


def make_eyeball_sheet(dataset_dir: Path, out_path: Path, *, cols: int = 6, cell: int = 240) -> int:
    from PIL import Image, ImageDraw

    imgs, errs = scan_flat_dataset(dataset_dir)
    if errs or not imgs:
        raise ValueError(f"Cannot build contact sheet: {errs}")
    rows = math.ceil(len(imgs) / cols)
    hdr = 22
    canvas = Image.new("RGB", (cols * cell, rows * (cell + hdr)), (18, 20, 26))
    draw = ImageDraw.Draw(canvas)
    for idx, p in enumerate(imgs):
        r, c = divmod(idx, cols)
        x0, y0 = c * cell, r * (cell + hdr)
        draw.rectangle([x0, y0, x0 + cell, y0 + hdr], fill=(28, 32, 42))
        draw.text((x0 + 6, y0 + 5), f"{idx+1:03d} | {p.stem[:20]}", fill=(235, 240, 245))
        with Image.open(p) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((cell - 6, cell - 6), Image.Resampling.LANCZOS)
            canvas.paste(rgb, (x0 + (cell - rgb.width) // 2, y0 + hdr + (cell - rgb.height) // 2))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=92)
    return len(imgs)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fail-closed pre-training dataset & eyeball audit gate.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ver = sub.add_parser("verify", help="Verify a dataset directory against all hygiene and audit gates.")
    p_ver.add_argument("dataset_dir", type=Path)
    p_ver.add_argument("--task", choices=tuple(TASK_MIN_IMAGES.keys()), default="style")
    p_ver.add_argument("--caption-mode", choices=("prose", "tag"), default="prose")
    p_ver.add_argument("--trigger", default="")
    p_ver.add_argument("--allow-style-words", action="store_true")
    p_ver.add_argument("--min-images", type=int, default=None)
    p_ver.add_argument("--skip-pixels", action="store_true")
    p_ver.add_argument("--no-eyeball", action="store_true")

    p_sign = sub.add_parser("sign-eyeball", help="Sign EYEBALL_AUDIT.json bound to the exact image SHA-256 set.")
    p_sign.add_argument("dataset_dir", type=Path)
    p_sign.add_argument("--reviewer", required=True)
    p_sign.add_argument("--notes", default="")

    p_sheet = sub.add_parser("make-eyeball-sheet", help="Render numbered contact sheet for 100%% visual audit.")
    p_sheet.add_argument("dataset_dir", type=Path)
    p_sheet.add_argument("--out", type=Path, required=True)
    p_sheet.add_argument("--cols", type=int, default=6)

    args = ap.parse_args(argv)
    if args.cmd == "sign-eyeball":
        out = sign_eyeball_receipt(args.dataset_dir, reviewer=args.reviewer, notes=args.notes)
        print(f"SIGNED: {out}")
        return 0
    if args.cmd == "make-eyeball-sheet":
        n = make_eyeball_sheet(args.dataset_dir, args.out, cols=args.cols)
        print(f"SHEET: {args.out} ({n} images)")
        return 0

    res = verify_dataset(
        args.dataset_dir,
        task=args.task,
        caption_mode=args.caption_mode,
        trigger=args.trigger,
        allow_style_words=args.allow_style_words,
        min_images=args.min_images,
        skip_pixels=args.skip_pixels,
        require_eyeball=not args.no_eyeball,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
