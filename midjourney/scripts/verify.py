#!/usr/bin/env python3
"""Offline verification of one Midjourney run directory.

Usage:
  verify.py <run_dir> [--allow-fast] [--jobs-jsonl PATH] [--no-write]

Checks, when present:
  jobs.jsonl                status/job_id/mode/softban/extras/panel_defaults/
                            unexpected_profile/echo_matches, unique names
  prompts.json              row count and per-name prompt equality
  RECEIPT.json              job id set equals jobs.jsonl
  sheets/*.index.json       tile count, n = 1..k, file sha256
  snapshot_before/after.json no original file removed or modified

Writes VERIFY.json in run_dir (unless --no-write), prints one JSON summary,
exits 0 on pass and 3 on failure. --no-write leaves the run directory untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "mj-verify-v1"
SHEET_SCHEMA = "mj-sheet-index-v1"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rows.append(json.loads(line))
    return rows


def norm_path(raw) -> str:
    return str(raw).replace("\\", "/")


# --- jobs.jsonl ------------------------------------------------------------


def check_rows(rows: list[dict], allow_fast: bool) -> list[str]:
    bad: list[str] = []
    for n, row in enumerate(rows, 1):
        why = []
        if row.get("status") != "submitted":
            why.append(f"status={row.get('status')}")
        if not row.get("job_id"):
            why.append("no job_id")
        mode = row.get("mode")
        if mode != "relaxed" and not (allow_fast and mode == "fast"):
            why.append(f"mode={mode}")
        if row.get("softban"):
            why.append("softban")
        if row.get("extras"):
            why.append(f"extras={row['extras']}")
        if row.get("panel_defaults"):
            why.append(f"panel_defaults={row['panel_defaults']}")
        if row.get("unexpected_profile"):
            why.append("unexpected_profile")
        if row.get("echo_matches") is False:
            why.append("echo mismatch")
        if why:
            bad.append(f"job row {n} ({row.get('name')}): {', '.join(why)}")
    names = [row.get("name") for row in rows]
    if len(names) != len(set(names)):
        seen: set = set()
        dupes: set[str] = set()
        for name in names:
            if name in seen:
                dupes.add(str(name))
            seen.add(name)
        bad.append(f"duplicate job names: {', '.join(sorted(dupes))}")
    return bad


# --- prompts.json ----------------------------------------------------------


def prompt_entries(data) -> list[dict]:
    if isinstance(data, list):
        entries = data
    elif isinstance(data, dict):
        if isinstance(data.get("prompts"), list):
            entries = data["prompts"]
        elif data and all(isinstance(v, str) for v in data.values()):
            entries = [{"name": k, "prompt": v} for k, v in data.items()]
        else:
            raise ValueError("prompts.json has no prompts list")
    else:
        raise ValueError("prompts.json must be a list or object")
    out = []
    for entry in entries:
        if isinstance(entry, str):
            out.append({"name": None, "prompt": entry})
        elif isinstance(entry, dict):
            out.append({"name": entry.get("name"), "prompt": entry.get("prompt")})
        else:
            raise ValueError("prompts.json entry is not an object")
    return out


def check_prompts(path: Path, rows: list[dict]) -> tuple[list[str], str]:
    bad: list[str] = []
    try:
        entries = prompt_entries(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        return [f"prompts.json: {exc}"], "unreadable"
    if len(entries) != len(rows):
        bad.append(f"prompts.json has {len(entries)} entries, jobs.jsonl has {len(rows)} rows")
    by_name = {e["name"]: e["prompt"] for e in entries if e["name"]}
    job_by_name = {r.get("name"): r.get("prompt") for r in rows if r.get("name")}
    for name, prompt in job_by_name.items():
        if name not in by_name:
            bad.append(f"prompts.json is missing name {name}")
        elif by_name[name] != prompt:
            bad.append(f"prompt mismatch for {name}")
    for name in by_name:
        if name not in job_by_name:
            bad.append(f"jobs.jsonl is missing prompt name {name}")
    return bad, f"{len(entries)} entries"


# --- RECEIPT.json ----------------------------------------------------------


def receipt_job_ids(data) -> list[str] | None:
    jobs = data.get("jobs") if isinstance(data, dict) else data
    if jobs is None and isinstance(data, dict) and isinstance(data.get("new_job"), dict):
        jobs = [data["new_job"]]
    if jobs is None:
        return None
    if not isinstance(jobs, list):
        return None
    ids = []
    for item in jobs:
        if isinstance(item, str):
            ids.append(item)
        elif isinstance(item, dict):
            job_id = item.get("job_id") or item.get("id")
            if job_id:
                ids.append(str(job_id))
    return ids


def check_receipt(path: Path, rows: list[dict]) -> tuple[list[str], str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"RECEIPT.json: {exc}"], "unreadable"
    ids = receipt_job_ids(data)
    if ids is None:
        return ["RECEIPT.json has no jobs list"], "no jobs"
    expected = {str(r.get("job_id")) for r in rows if r.get("job_id")}
    got = set(ids)
    bad = []
    for job_id in sorted(expected - got):
        bad.append(f"RECEIPT.json is missing job {job_id}")
    for job_id in sorted(got - expected):
        bad.append(f"RECEIPT.json has unknown job {job_id}")
    return bad, f"{len(got)} job ids"


# --- sheets/*.index.json ---------------------------------------------------


def check_sheet(path: Path) -> tuple[list[str], str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{path.name}: {exc}"], "unreadable"
    bad: list[str] = []
    if data.get("schema") != SHEET_SCHEMA:
        bad.append(f"{path.name}: schema is not {SHEET_SCHEMA}")
    tiles = data.get("tiles")
    if not isinstance(tiles, list):
        return [f"{path.name}: no tiles list"], "no tiles"
    count = len(tiles)
    numbers = [t.get("n") for t in tiles if isinstance(t, dict)]
    if len(numbers) != count or sorted(numbers) != list(range(1, count + 1)):
        bad.append(f"{path.name}: tile numbers are not contiguous 1..{count}")
    for n, tile in enumerate(tiles, 1):
        if not isinstance(tile, dict):
            bad.append(f"{path.name}: tile {n} is not an object")
            continue
        raw = tile.get("file")
        expected = tile.get("sha256")
        if not raw:
            bad.append(f"{path.name}: tile {n} has no file")
            continue
        if not expected:
            bad.append(f"{path.name}: tile {n} has no sha256")
            continue
        target = Path(raw)
        if not target.is_absolute():
            target = path.parent / target
        if not target.is_file():
            bad.append(f"{path.name}: tile {n} file is missing: {raw}")
            continue
        if sha256_file(target) != expected:
            bad.append(f"{path.name}: tile {n} sha256 mismatch: {raw}")
    return bad, f"{count} tiles"


# --- snapshots -------------------------------------------------------------


def snapshot_entries(data) -> dict[str, dict]:
    if isinstance(data, dict) and isinstance(data.get("files"), (list, dict)):
        data = data["files"]
    if isinstance(data, dict):
        items = data.items()
    elif isinstance(data, list):
        items = []
        for item in data:
            if isinstance(item, dict):
                path = item.get("path") or item.get("file")
                if path:
                    items.append((path, item))
    else:
        return {}
    out: dict[str, dict] = {}
    for raw, value in items:
        if raw in ("schema", "created_at", "root", "run_dir"):
            continue
        if isinstance(value, dict):
            out[norm_path(raw)] = {
                "sha256": value.get("sha256") or value.get("hash"),
                "size": value.get("size"),
            }
        elif isinstance(value, str):
            out[norm_path(raw)] = {"sha256": value, "size": None}
        elif value is None:
            out[norm_path(raw)] = {"sha256": None, "size": None}
    return out


def snapshot_hash(entry: dict, run_dir: Path) -> str | None:
    if entry.get("sha256"):
        return str(entry["sha256"])
    path = Path(entry["path"])
    if not path.is_absolute():
        path = run_dir / path
    if path.is_file():
        return sha256_file(path)
    return None


def check_snapshots(run_dir: Path) -> tuple[list[str], str]:
    before_path = run_dir / "snapshot_before.json"
    after_path = run_dir / "snapshot_after.json"
    try:
        before = snapshot_entries(json.loads(before_path.read_text(encoding="utf-8")))
        after = snapshot_entries(json.loads(after_path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        return [f"snapshot: {exc}"], "unreadable"
    bad = []
    for raw, entry in before.items():
        if raw not in after:
            bad.append(f"snapshot: original file removed: {raw}")
            continue
        current = after[raw]
        old_hash = snapshot_hash({**entry, "path": raw}, run_dir)
        new_hash = snapshot_hash({**current, "path": raw}, run_dir)
        if old_hash and new_hash:
            if old_hash != new_hash:
                bad.append(f"snapshot: original file modified: {raw}")
        elif entry.get("size") is not None and current.get("size") is not None:
            if entry["size"] != current["size"]:
                bad.append(f"snapshot: original file modified: {raw}")
        else:
            bad.append(f"snapshot: cannot compare {raw} (no sha256 or size)")
    return bad, f"{len(before)} original files"


# --- command ---------------------------------------------------------------


def verify(run_dir: Path, jobs_path: Path, allow_fast: bool, write: bool) -> int:
    failures: list[str] = []
    checks: list[dict] = []

    rows: list[dict] = []
    if jobs_path.is_file():
        try:
            rows = load_jsonl(jobs_path)
        except (OSError, ValueError) as exc:
            failures.append(f"jobs.jsonl: {exc}")
            checks.append({"id": "jobs.jsonl", "ok": False, "detail": str(exc)})
        else:
            row_bad = check_rows(rows, allow_fast)
            failures.extend(row_bad)
            checks.append(
                {"id": "jobs.jsonl", "ok": not row_bad, "detail": f"{len(rows)} rows"}
            )
    else:
        failures.append(f"jobs.jsonl not found: {jobs_path}")
        checks.append({"id": "jobs.jsonl", "ok": False, "detail": "missing"})

    prompts = run_dir / "prompts.json"
    if prompts.is_file():
        prompt_bad, detail = check_prompts(prompts, rows)
        failures.extend(prompt_bad)
        checks.append({"id": "prompts.json", "ok": not prompt_bad, "detail": detail})

    receipt = run_dir / "RECEIPT.json"
    if receipt.is_file():
        receipt_bad, detail = check_receipt(receipt, rows)
        failures.extend(receipt_bad)
        checks.append({"id": "RECEIPT.json", "ok": not receipt_bad, "detail": detail})

    sheets = sorted((run_dir / "sheets").glob("*.index.json"))
    for sheet in sheets:
        sheet_bad, detail = check_sheet(sheet)
        failures.extend(sheet_bad)
        checks.append({"id": f"sheets/{sheet.name}", "ok": not sheet_bad, "detail": detail})

    before = run_dir / "snapshot_before.json"
    after = run_dir / "snapshot_after.json"
    if before.is_file() and after.is_file():
        snapshot_bad, detail = check_snapshots(run_dir)
        failures.extend(snapshot_bad)
        checks.append({"id": "snapshot", "ok": not snapshot_bad, "detail": detail})

    ok = not failures
    verify_file = None
    if write:
        verify_file = run_dir / "VERIFY.json"
        payload = {
            "schema": SCHEMA,
            "run_dir": str(run_dir),
            "jobs_file": str(jobs_path),
            "created_at": utc_now(),
            "ok": ok,
            "rows": len(rows),
            "checks": checks,
            "bad": failures,
        }
        tmp = verify_file.with_name(verify_file.name + ".partial")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(verify_file)

    print(
        json.dumps(
            {
                "run_dir": str(run_dir),
                "jobs_file": str(jobs_path),
                "rows": len(rows),
                "ok": ok,
                "failures": failures,
                "verify_file": str(verify_file) if verify_file else None,
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 3


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="verify.py")
    p.add_argument("run_dir", type=Path)
    p.add_argument("--allow-fast", action="store_true")
    p.add_argument("--jobs-jsonl", type=Path, default=None)
    p.add_argument("--no-write", action="store_true")
    args = p.parse_args(argv)

    run_dir = args.run_dir.resolve()
    if not run_dir.is_dir():
        print(f"verify.py: not a directory: {run_dir}", file=sys.stderr)
        return 2
    jobs_path = args.jobs_jsonl
    if jobs_path is None:
        jobs_path = run_dir / "jobs.jsonl"
    elif not jobs_path.is_absolute() and not jobs_path.exists() and (run_dir / jobs_path).exists():
        jobs_path = run_dir / jobs_path
    return verify(run_dir, jobs_path.resolve(), args.allow_fast, not args.no_write)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
