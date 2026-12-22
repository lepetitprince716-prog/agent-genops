#!/usr/bin/env python3
"""Training-first multimodal image lakehouse core & CLI (LanceDB + DINOv3 + SigLIP2).

Design principles:
  - Embed each source image once (DINOv3 for visual craft/style geometry, SigLIP2 for
    zero-shot semantic text queries) and store immutable SHA-256 facts + OKLab lighting
    metrics + permanent eyeball-audit quarantine flags in one embedded LanceDB table.
  - Pull clean, deduplicated, visually diverse training slices on demand using
    inlier-first exemplar scoring, SemDeDup cosine collapse, and K-Center Greedy
    coverage selection (always run K-Center *inside* verified inliers, never on raw
    unfiltered outlier pools).

Core math and selection algorithms (`rgb_to_oklab_l`, `classify_lighting_pole`,
`hamming_hex64`, `semdedup_indices`, `kcenter_greedy_indices`, `parse_pool_spec`)
use only the Python standard library so unit tests run everywhere without ML deps.
CLI lakehouse commands lazily import `numpy`, `lancedb`, `pyarrow`, `PIL`, `torch`,
`timm`, and `transformers`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Sequence

IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
DEFAULT_DINO_MODEL = "vit_small_patch16_dinov3.lvd1689m"
DEFAULT_SIGLIP_MODEL = "google/siglip2-base-patch16-384"
SKIP_DIR_TOKENS = ("eyeball", "sheet", "thumb", "rejected", "probe", "eval", "showcase", "__pycache__")


def parse_pool_spec(spec: str) -> tuple[str, Path, bool]:
    """Parse ``name=/path/to/dir`` or ``name=/path/to/dir:verified`` CLI pool spec."""
    if "=" not in spec:
        raise ValueError(f"Pool spec must be NAME=PATH[:verified], got {spec!r}")
    name, rest = spec.split("=", 1)
    name = name.strip()
    if not name:
        raise ValueError(f"Empty pool name in {spec!r}")
    verified = False
    if rest.endswith(":verified"):
        verified = True
        rest = rest[: -len(":verified")]
    path = Path(rest).expanduser()
    return name, path, verified


def rgb_to_oklab_l(r_u8: int, g_u8: int, b_u8: int) -> float:
    """Convert one sRGB pixel (0..255) to perceptual OKLab lightness L in [0, 1]."""
    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r = _lin(r_u8 / 255.0)
    g = _lin(g_u8 / 255.0)
    b = _lin(b_u8 / 255.0)
    l_cone = max(0.0, 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_cone = max(0.0, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_cone = max(0.0, 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return 0.2104542553 * (l_cone ** (1.0 / 3.0)) + 0.7936177850 * (m_cone ** (1.0 / 3.0)) - 0.0040720468 * (s_cone ** (1.0 / 3.0))


def classify_lighting_pole(oklab_l_mean: float, dark_ratio: float) -> str:
    """Partition lighting into three coarse training-balance poles."""
    if dark_ratio >= 0.20 and oklab_l_mean <= 0.56:
        return "low_key_backlit"
    if oklab_l_mean >= 0.68 and dark_ratio < 0.08:
        return "high_key_luminous"
    return "balanced_editorial"


def hamming_hex64(a_hex: str, b_hex: str) -> int:
    return (int(a_hex, 16) ^ int(b_hex, 16)).bit_count()


def _l2_normalize(vec: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [x / norm for x in vec]


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def semdedup_indices(
    vectors: Sequence[Sequence[float]],
    scores: Sequence[float],
    *,
    cos_threshold: float = 0.94,
) -> list[int]:
    """Greedy highest-score-first semantic deduplication (SemDeDup).

    Candidates are visited in descending ``scores`` order; any candidate whose
    cosine similarity to an already-kept item exceeds ``cos_threshold`` is dropped.
    """
    if len(vectors) != len(scores):
        raise ValueError("vectors and scores must have equal length")
    normed = [_l2_normalize(v) for v in vectors]
    order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))
    kept: list[int] = []
    for idx in order:
        v = normed[idx]
        if any(_dot(v, normed[k]) >= cos_threshold for k in kept):
            continue
        kept.append(idx)
    return kept


def kcenter_greedy_indices(
    vectors: Sequence[Sequence[float]],
    k: int,
    *,
    seed_index: int = 0,
) -> list[int]:
    """Select ``k`` maximally diverse indices via cosine K-Center Greedy.

    Always run this *inside* an already QA-verified inlier pool so outliers cannot
    hijack early farthest-point picks.
    """
    n = len(vectors)
    if k <= 0 or n == 0:
        return []
    k = min(k, n)
    if not (0 <= seed_index < n):
        raise ValueError(f"seed_index {seed_index} out of range [0, {n})")
    normed = [_l2_normalize(v) for v in vectors]
    chosen = [seed_index]
    min_dist = [1.0 - _dot(normed[i], normed[seed_index]) for i in range(n)]
    min_dist[seed_index] = -1.0

    for _ in range(1, k):
        nxt = max(range(n), key=lambda i: min_dist[i])
        chosen.append(nxt)
        min_dist[nxt] = -1.0
        vn = normed[nxt]
        for i in range(n):
            if min_dist[i] < 0.0:
                continue
            d = 1.0 - _dot(normed[i], vn)
            if d < min_dist[i]:
                min_dist[i] = d
    return chosen


def discover_pool_images(pools: Sequence[tuple[str, Path, bool]]) -> list[tuple[Path, str, bool]]:
    found: list[tuple[Path, str, bool]] = []
    for pool_name, root, verified in pools:
        if not root.is_dir():
            continue
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if not any(tok in d.lower() for tok in SKIP_DIR_TOKENS))
            for fn in sorted(fns):
                if fn.startswith(".") or fn.startswith("._"):
                    continue
                p = Path(dp) / fn
                if p.suffix.lower() in IMAGE_EXTS:
                    found.append((p, pool_name, verified))
    return found


def cmd_stats(db_path: Path, table_name: str) -> int:
    import lancedb  # type: ignore

    db = lancedb.connect(str(db_path))
    tbl = db.open_table(table_name)
    df = tbl.to_pandas()[["source_pool", "lighting_pole", "eyeball_status", "has_dino", "has_siglip"]]
    summary = {
        "rows": int(len(df)),
        "has_dino": int(df["has_dino"].sum()),
        "has_siglip": int(df["has_siglip"].sum()),
        "eyeball_status": {str(k): int(v) for k, v in df["eyeball_status"].value_counts().items()},
        "lighting_pole": {str(k): int(v) for k, v in df["lighting_pole"].value_counts().items()},
        "source_pools": {str(k): int(v) for k, v in df["source_pool"].value_counts().items()},
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def validate_sha256_list(shas: list[str]) -> list[str]:
    seen: set[str] = set()
    valid: list[str] = []
    for raw in shas:
        s = raw.strip().lower()
        if not s:
            continue
        if len(s) != 64 or not all(c in "0123456789abcdef" for c in s):
            raise ValueError(f"Invalid SHA-256 entry: {raw!r}")
        if s not in seen:
            seen.add(s)
            valid.append(s)
    if not valid:
        raise ValueError("No valid SHA-256 entries provided.")
    return valid


def build_mark_eyeball_where(shas: list[str], *, status: str) -> str:
    if status not in ("VERIFIED_CLEAN", "REJECTED"):
        raise ValueError(f"Unsupported eyeball status: {status!r}")
    valid = validate_sha256_list(shas)
    quoted = ", ".join(f"'{s}'" for s in valid)
    where = f"image_sha256 IN ({quoted})"
    if status == "VERIFIED_CLEAN":
        # Permanent quarantine: clean updates must never overwrite REJECTED rows.
        where = f"{where} AND (eyeball_status IS NULL OR eyeball_status != 'REJECTED')"
    return where


def apply_eyeball_update(tbl: Any, shas: list[str], *, status: str, reason: str) -> dict[str, int]:
    valid = validate_sha256_list(shas)
    quoted = ", ".join(f"'{s}'" for s in valid)
    preserved_rejected = 0
    if status == "VERIFIED_CLEAN" and hasattr(tbl, "count_rows"):
        preserved_rejected = int(tbl.count_rows(f"image_sha256 IN ({quoted}) AND eyeball_status = 'REJECTED'"))
    where = build_mark_eyeball_where(valid, status=status)
    tbl.update(where=where, values={"eyeball_status": status, "eyeball_reason": reason})
    return {"requested": len(valid), "preserved_rejected": preserved_rejected}


def cmd_mark_eyeball(db_path: Path, table_name: str, sha_file: Path, status: str, reason: str) -> int:
    import lancedb  # type: ignore

    raw_lines = sha_file.read_text(encoding="utf-8").splitlines()
    try:
        valid = validate_sha256_list(raw_lines)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    db = lancedb.connect(str(db_path))
    tbl = db.open_table(table_name)
    res = apply_eyeball_update(tbl, valid, status=status, reason=reason)
    if res["preserved_rejected"]:
        print(
            f"Preserved {res['preserved_rejected']} permanently REJECTED row(s); "
            f"refused to overwrite with {status!r}.",
            file=sys.stderr,
        )
    print(f"Processed {res['requested']} SHA-256 entries -> eyeball_status={status!r}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Embedded multimodal image lakehouse CLI (LanceDB + DINOv3 + SigLIP2).")
    ap.add_argument("--db", type=Path, required=True, help="Path to LanceDB directory.")
    ap.add_argument("--table", default="assets", help="Table name (default: assets).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stats", help="Print row counts, embedding coverage, and audit status breakdown.")

    p_mark = sub.add_parser("mark-eyeball", help="Persist VERIFIED_CLEAN or REJECTED audit verdicts by SHA-256 list.")
    p_mark.add_argument("--sha-file", type=Path, required=True)
    p_mark.add_argument("--status", choices=("VERIFIED_CLEAN", "REJECTED"), required=True)
    p_mark.add_argument("--reason", default="manual_audit")

    p_scan = sub.add_parser("scan-pools", help="Dry-run discover image files across NAME=PATH[:verified] pools.")
    p_scan.add_argument("--pool", action="append", required=True)

    args = ap.parse_args(argv)
    if args.cmd == "stats":
        return cmd_stats(args.db, args.table)
    if args.cmd == "mark-eyeball":
        return cmd_mark_eyeball(args.db, args.table, args.sha_file, args.status, args.reason)
    if args.cmd == "scan-pools":
        specs = [parse_pool_spec(s) for s in args.pool]
        files = discover_pool_images(specs)
        counts: dict[str, int] = {}
        for _, pool_name, _ in files:
            counts[pool_name] = counts.get(pool_name, 0) + 1
        print(json.dumps({"total_files": len(files), "pools": counts}, indent=2))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
