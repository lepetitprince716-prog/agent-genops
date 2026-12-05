"""SFW scouting, resumable screening, pool audit, and dataset export."""

import hashlib
import json
import os
import shutil
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory

from . import __version__
from .gpt_backend import PLATE_LABELS_PREFIX, CodexMultimodalBackend
from .prefilter import (
    IMAGE_SUFFIXES, GateError, ImageItem, gate_argv, pillow_image, prefilter_pool,
    require_gate, rgb_pixels, scan_images, sfw_statuses, sha256_file,
)
from .schemas import (
    GRID_SCREEN_SCHEMA, POOL_AUDIT_SCHEMA, SOURCE_SCOUT_SCHEMA, build_deep_audit_prompt,
    build_grid_screen_prompt, build_pool_audit_prompt, build_scout_prompt, validate_json,
)
from .sheets import (
    build_deep_crop_sheet, build_grid_sheet, build_pool_overview_sheet, plate_label, spread_sample,
)


def _json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _write_report(out_dir, name, report):
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out_dir, prefix=".receipt-") as directory:
        staged = Path(directory) / name
        staged.write_text(_json(report), encoding="utf-8")
        staged.replace(out_dir / name)
    return report


def _evaluate(backend, prompt, images, schema, model, effort, timeout_s):
    response = (backend if backend is not None else CodexMultimodalBackend()).evaluate(
        prompt, images, schema, model=model, effort=effort, timeout_s=timeout_s,
    )
    validate_json(response, schema)
    return response


def _snapshot(items, root):
    paths = []
    for i, item in enumerate(items):
        path = root / str(i) / item.path.name
        path.parent.mkdir(parents=True)
        shutil.copyfile(item.path, path)
        if sha256_file(path) != item.sha256:
            raise ValueError(f"input changed since it was checked: {item.path}")
        paths.append(path)
    return paths


def _save_sheet(src, out_dir, name):
    sheets_dir = Path(out_dir).resolve() / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=sheets_dir, prefix=".sheet-") as directory:
        staged = Path(directory) / name
        shutil.copyfile(src, staged)
        staged.replace(sheets_dir / name)
    return sheets_dir / name


def _norm_label(text):
    return " ".join(str(text).split())


def _label_matches(returned, index, expected_label):
    got = _norm_label(returned)
    if not got:
        return False
    stem = _norm_label(expected_label.split(" | ", 1)[1])
    return got in {
        _norm_label(expected_label),
        stem,
        f"{index:02d} {stem}",
        f"{index:02d}_{stem}",
        f"{index:02d}|{stem}",
        f"{index} | {stem}",
        f"{index} {stem}",
    }


def scout(input_dir, out_dir, *, task="style", brief="", model="gpt-6.2-sol", effort="medium",
          sfw_gate_cmd=None, allow_unverified_sfw=False, recursive=False, pack_sheet=True,
          backend=None, timeout_s=300):
    require_gate(sfw_gate_cmd, allow_unverified_sfw=allow_unverified_sfw)
    paths = spread_sample(scan_images(input_dir, recursive), 12)
    candidates = [ImageItem(path, sha256_file(path)) for path in paths]
    statuses = sfw_statuses(paths, sfw_gate_cmd, allow_unverified_sfw=allow_unverified_sfw)
    items = [item for item in candidates if statuses[item.path] in ("PASS", "BYPASSED")]
    if not items:
        raise GateError("no source samples cleared the SFW gate")
    has_pillow = False
    if pack_sheet:
        try:
            pillow_image()
            has_pillow = True
        except RuntimeError:
            has_pillow = False
    sheet_saved = None
    with TemporaryDirectory(prefix="gpt-curator-scout-") as directory:
        root = Path(directory)
        attachments = _snapshot(items, root / "samples")
        if has_pillow:
            sheet = build_grid_sheet(attachments, root / "scout_sheet.png",
                                     cols=min(4, len(attachments)), cell_size=384)
            sheet_saved = str(_save_sheet(sheet, out_dir, "scout_sheet.png"))
            attachments = [sheet]
        scorecard = _evaluate(backend, build_scout_prompt(task, brief), attachments,
                              SOURCE_SCOUT_SCHEMA, model, effort, timeout_s)
    return _write_report(out_dir, "S1_SOURCE_SCORECARD.json", scorecard | {
        "model": model, "effort": effort, "task": task,
        "samples": [item.to_dict() for item in items],
        "sheet": sheet_saved,
        "excluded": [{"path": str(path), "status": "FAIL", "reason": f"sfw_{status.lower()}"}
                     for path, status in statuses.items() if status in ("FAIL", "UNVERIFIED")],
        "sfw_gate": "verified" if sfw_gate_cmd is not None else "bypassed",
    })


def prefilter(input_dir, out_dir, ledger, **options):
    result = prefilter_pool(input_dir, ledger, **options)
    _write_report(out_dir, "prefilter_manifest.json", result.to_dict())
    return result


def _anchor_items(anchors, ledger, sfw_gate_cmd, allow_unverified_sfw):
    if not anchors:
        return []
    paths = []
    for supplied in anchors:
        path = Path(supplied).resolve()
        if path.is_dir():
            paths.extend(scan_images(path))
        elif path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            paths.append(path)
        else:
            raise ValueError(f"anchor must be an image file or directory: {path}")
    paths = list(dict.fromkeys(paths))[:3]
    if not paths:
        raise ValueError("no style anchor images found")
    items = [ImageItem(path, sha256_file(path)) for path in paths]
    quarantined = ledger.quarantined_shas()
    if any(item.sha256 in quarantined for item in items):
        raise GateError("a style anchor is permanently quarantined")
    statuses = sfw_statuses(paths, sfw_gate_cmd, allow_unverified_sfw=allow_unverified_sfw)
    if any(status not in ("PASS", "BYPASSED") for status in statuses.values()):
        raise GateError("one or more style anchors failed or are unverified by the SFW gate")
    return items


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _screen_batches(items, out_dir, ledger, rubric_hash, stage, prompt, *, batch_size, workers,
                    model, effort, backend, timeout_s, anchor_paths=None, anchor_sheet=None):
    def evaluate_batch(batch_pair):
        batch_index, batch = batch_pair
        if ledger.quarantined_shas().intersection(item.sha256 for item in batch):
            raise GateError("a plate was quarantined after planning; rerun screening")
        with TemporaryDirectory(prefix="gpt-curator-sheet-") as directory:
            root = Path(directory)
            plates = _snapshot(batch, root / "plates")
            sheet = root / "sheet.png"
            if stage == "deep":
                build_deep_crop_sheet(plates, sheet)
                attachments = [sheet, anchor_sheet] if anchor_sheet else [sheet]
            else:
                build_grid_sheet(plates, sheet, anchor_paths=anchor_paths)
                attachments = [sheet]
            _save_sheet(sheet, out_dir, f"{stage}_{batch_index:03d}.png")
            labels = [plate_label(i, plate) for i, plate in enumerate(plates, 1)]
            request = f"{prompt}\n{PLATE_LABELS_PREFIX}{json.dumps(labels, ensure_ascii=True)}"
            response = _evaluate(backend, request, attachments, GRID_SCREEN_SCHEMA, model, effort, timeout_s)
        cells = {}
        for cell in response["cells"]:
            index = cell["index"]
            if index in cells or not 1 <= index <= len(batch) or not _label_matches(
                cell["label"], index, labels[index - 1]
            ):
                raise ValueError("model returned a duplicate, out-of-range, or mislabeled cell")
            item = batch[index - 1]
            cells[index] = cell | {"image_sha256": item.sha256, "source_path": item.path}
        if len(cells) != len(batch):
            raise ValueError("model did not return one verdict for each plate; sheet not recorded")
        ledger.record_sheet(rubric_hash, stage, model, cells.values())

    if not items:
        return
    batches = [(idx, items[i:i + batch_size]) for idx, i in enumerate(range(0, len(items), batch_size), 1)]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for _ in executor.map(evaluate_batch, batches):
            pass


def screen(
    input_dir, out_dir, ledger, *, task="style", brief="", anchors=None, workers=4, grid_size=9,
    model="gpt-6.2-sol", effort="medium", deep_borderline=False, deep_model="gpt-6.2-sol",
    deep_effort="xhigh", dry_run=False, backend=None, timeout_s=300, clean=None, **prefilter_options,
):
    if workers < 1 or grid_size < 1:
        raise ValueError("workers and grid-size must be positive")
    if clean is None:
        clean = prefilter_pool(input_dir, ledger, **prefilter_options)
    anchor_items = _anchor_items(anchors, ledger, prefilter_options.get("sfw_gate_cmd"),
                                 prefilter_options.get("allow_unverified_sfw", False))
    grid_prompt = build_grid_screen_prompt(task, brief, has_anchors=bool(anchor_items))
    deep_prompt = build_deep_audit_prompt(task, brief, has_anchors=bool(anchor_items))
    rubric_hash = _digest({
        "version": __version__,
        "prompts": [grid_prompt, deep_prompt], "schema": GRID_SCREEN_SCHEMA,
        "grid": [model, effort, grid_size], "deep": [deep_model, deep_effort],
        "anchors": [(item.path.name, item.sha256) for item in anchor_items],
    })
    items = clean.accepted
    cache = ledger.cached_stage(rubric_hash, "screen")
    quarantined = ledger.quarantined_shas()
    pending = [item for item in items if item.sha256 not in cache and item.sha256 not in quarantined]

    def deep_pending():
        with ledger.pool_snapshot(rubric_hash) as rows:
            return [item for item in items if (
                (row := rows.get((rubric_hash, item.sha256))) and not row["quarantined"]
                and row["stage"] == "screen" and row["verdict"] == "BORDERLINE"
            )]

    deep = deep_pending() if dry_run and deep_borderline else []
    if not dry_run:
        with TemporaryDirectory(prefix="gpt-curator-anchors-") as directory:
            root = Path(directory)
            anchor_paths = _snapshot(anchor_items, root / "anchors") if pending or deep_borderline else []
            _screen_batches(pending, out_dir, ledger, rubric_hash, "screen", grid_prompt, anchor_paths=anchor_paths,
                            batch_size=grid_size, workers=workers, model=model, effort=effort,
                            backend=backend, timeout_s=timeout_s)
            if deep_borderline:
                deep = deep_pending()
                anchor_sheet = None
                if deep and anchor_paths:
                    anchor_sheet = build_grid_sheet([], root / "anchors.png", anchor_paths=anchor_paths)
                _screen_batches(deep, out_dir, ledger, rubric_hash, "deep", deep_prompt, anchor_sheet=anchor_sheet,
                                batch_size=4, workers=workers, model=deep_model, effort=deep_effort,
                                backend=backend, timeout_s=timeout_s)

    results = []
    with ledger.pool_snapshot(rubric_hash) as rows:
        for item in items:
            row = rows.get((rubric_hash, item.sha256))
            if row is None:
                continue
            data = {key: row[key] for key in (
                "verdict", "stage", "model", "craft_score", "style_cohesion",
                "lighting_pole", "shot_type", "reason",
            )}
            if row["quarantined"] and data["verdict"] != "REJECT":
                data.update(verdict="REJECT", reason=f"permanent quarantine (overrode {data['verdict']})")
            results.append(item.to_dict() | data | {"defects": json.loads(row["defects_json"])})
    stats = {
        "cached": sum(item.sha256 in cache for item in items),
        "screen_pending" if dry_run else "screened": len(pending),
        "deep_pending" if dry_run else "deep_audited": len(deep),
        "prefilter_failed": len(clean.rejected), "verdicts": dict(Counter(row["verdict"] for row in results)),
    }
    report = {
        "rubric_hash": rubric_hash, "dry_run": dry_run, "stats": stats, "results": results,
        "prefilter_failed": clean.rejected, "sfw_gate": clean.sfw_gate,
    }
    if not dry_run:
        report["run_id"] = ledger.record_run(Path(input_dir).name, task, rubric_hash, model, stats)
    return _write_report(out_dir, "screening_results.json", report)


def _pool_items(input_dir, recursive):
    seen = set()
    items = []
    for path in scan_images(input_dir, recursive):
        sha = sha256_file(path)
        if sha not in seen:
            items.append(ImageItem(path, sha))
            seen.add(sha)
    return items


def _select_pool(items, rows, rubric_hash, min_craft_score):
    if not 1 <= min_craft_score <= 10:
        raise ValueError("min-craft-score must be in 1–10")
    if rubric_hash is None:
        shas = {item.sha256 for item in items}
        matching = {rubric for (rubric, sha), row in rows.items()
                    if sha in shas and not row["quarantined"] and row["verdict"] == "KEEP"}
        if len(matching) > 1:
            raise ValueError("multiple rubrics have KEEP verdicts for this pool; specify --rubric-hash")
        rubric_hash = next(iter(matching), None)
    selected = []
    for item in items:
        row = rows.get((rubric_hash, item.sha256))
        if (row and not row["quarantined"] and row["verdict"] == "KEEP"
                and row["craft_score"] is not None and row["craft_score"] >= min_craft_score):
            selected.append((item, row))
    return rubric_hash, selected


_LINEAR = [(i / 255 / 12.92 if i / 255 <= 0.04045 else ((i / 255 + 0.055) / 1.055) ** 2.4)
           for i in range(256)]


def _oklab_l(rgb):
    r, g, b = (_LINEAR[channel] for channel in rgb)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return min(1.0, max(0.0, 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s))


def _luminance(items):
    if not items:
        return None
    try:
        Image = pillow_image()
    except RuntimeError:
        return None
    means = []
    for item in items:
        with Image.open(item.path) as image:
            sample = image.convert("RGB")
            sample.thumbnail((32, 32), Image.Resampling.NEAREST)
            means.append(fmean(_oklab_l(pixel) for pixel in rgb_pixels(sample)))
    means.sort()

    def percentile(p):
        low = int(rank := (len(means) - 1) * p)
        high = min(low + 1, len(means) - 1)
        return round(means[low] + (means[high] - means[low]) * (rank - low), 6)

    return {"mean": round(fmean(means), 6), "p10": percentile(0.1), "p90": percentile(0.9)}


def audit_pool(input_dir, out_dir, ledger, *, task="style", brief="", rubric_hash=None,
               model="gpt-6.2-astra", effort="max", min_images=55, min_craft_score=1, dry_run=False,
               sfw_gate_cmd=None, allow_unverified_sfw=False, recursive=False, items=None,
               preverified_shas=None, backend=None, timeout_s=300):
    if min_images < 1:
        raise ValueError("min-images must be positive")
    items = _pool_items(input_dir, recursive) if items is None else items
    with ledger.pool_snapshot(rubric_hash) as rows:
        rubric_hash, selected = _select_pool(items, rows, rubric_hash, min_craft_score)
    plates = [item for item, _ in selected]
    audit = None
    failed = []
    if plates and not dry_run:
        require_gate(sfw_gate_cmd, allow_unverified_sfw=allow_unverified_sfw)
        verified = set(preverified_shas) if (preverified_shas is not None and sfw_gate_cmd is not None) else set()
        to_gate = [item.path for item in plates if item.sha256 not in verified]
        statuses = (
            sfw_statuses(to_gate, sfw_gate_cmd, allow_unverified_sfw=allow_unverified_sfw)
            if to_gate else {}
        )
        for item in plates:
            status = "PASS" if item.sha256 in verified else statuses[item.path]
            if status in ("FAIL", "UNVERIFIED"):
                failed.append({"path": str(item.path), "status": "FAIL", "reason": f"sfw_{status.lower()}"})
            else:
                try:
                    unchanged = sha256_file(item.path) == item.sha256
                except OSError:
                    unchanged = False
                if not unchanged:
                    failed.append({"path": str(item.path), "status": "FAIL", "reason": "changed_during_audit"})
    metrics = {
        "count": len(plates), "min_images": min_images, "meets_floor": len(plates) >= min_images,
        "shot_type": dict(Counter(row["shot_type"] or "unknown" for _, row in selected)),
        "lighting_pole": dict(Counter(row["lighting_pole"] or "unknown" for _, row in selected)),
        "oklab_luminance": None if failed else _luminance(plates),
    }
    if plates and not dry_run and not failed:
        with TemporaryDirectory(prefix="gpt-curator-pool-") as directory:
            root = Path(directory)
            sample = spread_sample(plates, 64)
            if ledger.quarantined_shas().intersection(item.sha256 for item in plates):
                raise GateError("the pool changed during audit; rerun with the current pool")
            paths = _snapshot(sample, root / "plates")
            sheet = build_pool_overview_sheet(paths, root / "pool.png")
            _save_sheet(sheet, out_dir, "pool_overview.png")
            prompt = (build_pool_audit_prompt(task, brief)
                      + f"\nDeterministic pool metrics (full pool): {json.dumps(metrics)}")
            audit = _evaluate(backend, prompt, [sheet], POOL_AUDIT_SCHEMA, model, effort, timeout_s)
    verdict = ("ABORT" if failed or not metrics["meets_floor"] else
               audit["verdict"] if audit else "DRY_RUN")
    report = {
        "verdict": verdict, "dry_run": dry_run, "rubric_hash": rubric_hash, "model": model,
        "effort": effort, "metrics": metrics, "audit": audit, "sfw_failed": failed,
        "sfw_gate": ("not_run" if dry_run or not plates else "failed" if failed else
                     "verified" if sfw_gate_cmd is not None else "bypassed"),
        "image_sha256s": [item.sha256 for item in plates],
    }
    if not dry_run:
        report["run_id"] = ledger.record_run(Path(input_dir).name, task, rubric_hash or "", model,
                                             {"verdict": verdict, "metrics": metrics})
    return _write_report(out_dir, "POOL_AUDIT_REPORT.json", report)


def freeze(
    input_dir, out_dir, ledger, *, rubric_hash=None, min_craft_score=7, copy_mode="copy",
    pretrain_gate_cmd=None, recursive=False, items=None, expected_shas=None,
):
    if copy_mode not in ("copy", "hardlink"):
        raise ValueError("copy-mode must be copy or hardlink")
    out_dir = Path(out_dir).resolve()
    dataset = out_dir / "dataset"
    if dataset.exists() or dataset.is_symlink():
        raise ValueError(f"refusing to replace an existing dataset: {dataset}")
    items = _pool_items(input_dir, recursive) if items is None else items
    with ledger.pool_snapshot(rubric_hash) as rows:
        rubric_hash, selected = _select_pool(items, rows, rubric_hash, min_craft_score)
    selected_shas = {item.sha256 for item, _ in selected}
    if expected_shas is not None and selected_shas != set(expected_shas):
        raise ValueError("KEEP pool changed after audit; audit it again")
    if not selected:
        raise ValueError("no non-quarantined KEEP plates meet the freeze criteria")

    out_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out_dir, prefix=".freeze-") as directory:
        root = Path(directory)
        staged = root / "dataset"
        staged.mkdir()
        entries = []
        for item, row in selected:
            name = item.sha256 + item.path.suffix.lower()
            target = staged / name
            (shutil.copyfile if copy_mode == "copy" else os.link)(item.path, target)
            if sha256_file(target) != item.sha256:
                raise ValueError(f"input changed since it was screened: {item.path}")
            entries.append({"file": f"dataset/{name}", "sha256": item.sha256,
                            "source_path": str(item.path), "craft_score": row["craft_score"]})
        if pretrain_gate_cmd is not None:
            try:
                result = subprocess.run(
                    gate_argv(pretrain_gate_cmd, sorted(staged.iterdir()), dataset=staged), timeout=600,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise GateError(f"pretrain gate could not run: {exc}") from exc
            if result.returncode:
                raise GateError(f"pretrain gate failed (exit {result.returncode}); dataset not published")
        if {p.name for p in staged.iterdir()} != {Path(row["file"]).name for row in entries}:
            raise GateError("staged dataset file list changed before publication")
        for entry in entries:
            path = root / entry["file"]
            if path.is_symlink() or not path.is_file() or sha256_file(path) != entry["sha256"]:
                raise GateError(f"staged file changed before publication: {entry['file']}")

        manifest = {
            "rubric_hash": rubric_hash, "min_craft_score": min_craft_score, "copy_mode": copy_mode,
            "pretrain_gate": "PASS" if pretrain_gate_cmd is not None else "not_run",
            "count": len(entries), "files": entries,
        }
        receipts = {
            "SHA256SUMS.txt": "".join(f"{entry['sha256']}  {entry['file']}\n" for entry in entries),
            "CURATION_MANIFEST.json": _json(manifest),
        }
        for name, content in receipts.items():
            (root / name).write_text(content, encoding="utf-8")
        # A concurrent REJECT must not slip between the ledger recheck and publishing.
        with ledger.pool_snapshot(rubric_hash, publishing=True) as rows:
            _, current = _select_pool(items, rows, rubric_hash, min_craft_score)
            if ([(item.sha256, row["craft_score"]) for item, row in current]
                    != [(item.sha256, row["craft_score"]) for item, row in selected]):
                raise ValueError("KEEP pool changed during freeze; dataset not published")
            if dataset.exists() or dataset.is_symlink():
                raise ValueError(f"refusing to replace an existing dataset: {dataset}")
            for name in receipts:
                (root / name).replace(out_dir / name)
            staged.rename(dataset)
    return manifest


def run(input_dir, out_dir, ledger, *, screen_options=None, audit_options=None, freeze_options=None,
        **prefilter_options):
    root = Path(out_dir)
    screening = dict(screen_options or {})
    auditing = dict(audit_options or {})
    freezing = dict(freeze_options or {})
    clean = prefilter(input_dir, root, ledger, **prefilter_options)
    gate = {name: prefilter_options[name] for name in ("sfw_gate_cmd", "allow_unverified_sfw")
            if name in prefilter_options}
    screened = screen(input_dir, root, ledger, clean=clean, **screening, **gate)
    rubric_hash = screened["rubric_hash"]
    preverified = {item.sha256 for item in clean.accepted} if clean.sfw_gate == "verified" else None
    auditing.pop("preverified_shas", None)
    audited = audit_pool(
        input_dir, root, ledger, items=clean.accepted, rubric_hash=rubric_hash,
        task=screening.get("task", "style"), brief=screening.get("brief", ""),
        dry_run=screening.get("dry_run", False), min_craft_score=freezing.get("min_craft_score", 7),
        preverified_shas=preverified, **auditing, **gate,
    )
    frozen = (freeze(input_dir, root, ledger, items=clean.accepted, rubric_hash=rubric_hash,
                     expected_shas=audited["image_sha256s"], **freezing)
              if audited["verdict"] == "GO" else None)
    return {"rubric_hash": rubric_hash, "verdict": audited["verdict"], "frozen_count": frozen["count"] if frozen else 0}
