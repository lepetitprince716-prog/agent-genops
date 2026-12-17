#!/usr/bin/env python3
"""Resolve outputs/midjourney/user_picks/<batch>/picks.md into picks.jsonl.

Usage:
  picks.py resolve <batch_dir> [--roots DIR1,DIR2]

Input references:
  S03 07 12 19                     sheet id plus printed tile numbers (01 based)
  <midjourney job URL>?index=N     job link, index required
  <job8>_<idx>                     job prefix plus MJ index (0 based)
  inbox/<file>                     a file the user dropped, plus unreferenced drops

Action words are a closed vocabulary: 板 锁风 扩 修 原图 放大 参考 不要.
Anything unrecognised on the line is kept in "note".  Parsing is fail-closed:
any bad line writes resolved/errors.md, exits non-zero and writes no picks.jsonl.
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
from urllib.parse import parse_qs

SCHEMA = "mj-pick-v1"
ACTIONS = {
    "板": "moodboard",
    "锁风": "sref",
    "扩": "expand",
    "修": "edit",
    "原图": "full",
    "放大": "upscale",
    "参考": "reference",
    "不要": "reject",
}
ACTION_ORDER = ["keep", "moodboard", "sref", "expand", "edit", "full", "upscale", "reference", "reject"]
IMG_EXTS = {".png", ".webp", ".jpg", ".jpeg"}
SIZE_TAGS = {"384", "640"}
SHEET_TOKEN = re.compile(r"^S\d{1,3}$", re.IGNORECASE)
JOBFILE_TOKEN = re.compile(r"^([0-9a-fA-F]{8})_(\d+)$")
UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
JOB_URL = re.compile(
    rf"^https?://(?:www\.)?midjourney\.com/jobs/({UUID})(?:\?(.*))?$",
    re.IGNORECASE,
)
UUID_AND_INDEX = re.compile(rf"({UUID})[_\-](\d+)")
UUID_FULL = re.compile(rf"^{UUID}$")
JOB8 = re.compile(r"^[0-9a-fA-F]{8}$")
HEADER = re.compile(r"^\s*([^\s:：/#]{1,16})\s*[:：]\s*(.*?)\s*$")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_media_name(path: Path) -> tuple[str | None, int | None, str | None]:
    """(job8, index, size tag) from a Midjourney download filename."""
    parts = path.stem.split("_")
    size = None
    if parts and parts[-1] in SIZE_TAGS:
        size = parts.pop()
    index = None
    if parts and parts[-1].isdigit():
        index = int(parts.pop())
    prefix = None
    for part in reversed(parts):
        m = UUID_AND_INDEX.search(part)
        if m:
            prefix = m.group(1)[:8].lower()
            break
        if UUID_FULL.match(part):
            prefix = part[:8].lower()
            break
        if JOB8.match(part):
            prefix = part.lower()
            break
    return prefix, index, size


def rel_to(path: Path, base: Path) -> str:
    return Path(os.path.relpath(path.resolve(), base.resolve())).as_posix()


def sort_actions(actions: list[str]) -> list[str]:
    return sorted(set(actions), key=ACTION_ORDER.index)


# --- local indexes ---------------------------------------------------------


class JobsIndex:
    def __init__(self) -> None:
        self.records: dict[str, dict] = {}
        self.by_prefix: dict[str, set[str]] = {}

    def add(self, rec: dict) -> None:
        job_id = rec.get("job_id") or rec.get("id")
        if not job_id:
            return
        job_id = str(job_id)
        merged = dict(self.records.get(job_id, {}))
        for key, value in rec.items():
            if value not in (None, "", [], {}) or key not in merged:
                merged[key] = value
        merged["job_id"] = job_id
        self.records[job_id] = merged
        self.by_prefix.setdefault(job_id[:8], set()).add(job_id)


class LocalFiles:
    """Image files keyed by (job8, index), with lazy sha256 lookup."""

    SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}

    def __init__(self, roots: list[Path]) -> None:
        self.paths: list[Path] = []
        self.by_job: dict[tuple[str, int], list[Path]] = {}
        seen: set[Path] = set()
        for root in roots:
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(d for d in dirnames if d not in self.SKIP_DIRS)
                for name in sorted(filenames):
                    path = Path(dirpath) / name
                    if path.suffix.lower() not in IMG_EXTS:
                        continue
                    resolved = path.resolve()
                    if resolved in seen:
                        continue
                    seen.add(resolved)
                    self.paths.append(path)
                    prefix, index, _ = parse_media_name(path)
                    if prefix is not None and index is not None:
                        self.by_job.setdefault((prefix, index), []).append(path)
        self._sha: dict[str, tuple[str, int, Path]] | None = None

    def candidates(self, job_id: str, index: int) -> list[Path]:
        return list(self.by_job.get((job_id[:8], index), []))

    def max_index(self, job_id: str) -> int | None:
        indices = [idx for (prefix, idx) in self.by_job if prefix == job_id[:8]]
        return max(indices) if indices else None

    def by_sha(self) -> dict[str, tuple[str, int, Path]]:
        if self._sha is None:
            table: dict[str, tuple[str, int, Path]] = {}
            for (prefix, index), paths in self.by_job.items():
                for path in paths:
                    digest = sha256_file(path)
                    table.setdefault(digest, (prefix, index, path))
            self._sha = table
        return self._sha


def kind_of(path: Path) -> str:
    _, _, size = parse_media_name(path)
    if size:
        return "thumb"
    if any(part.lower() in ("thumb", "thumbs", "small", "preview") for part in path.parts[-3:-1]):
        return "thumb"
    return "full"


def load_jobs(roots: list[Path], batch_dir: Path) -> JobsIndex:
    jobs = JobsIndex()
    seen: set[Path] = set()
    paths: list[Path] = []
    for root in roots:
        if root.is_dir():
            paths.extend(sorted(root.rglob("jobs.jsonl")))
    snapshot = batch_dir / "resolved" / "feed_snapshot.jsonl"
    if snapshot.exists():
        paths.append(snapshot)
    for path in paths:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                jobs.add(rec)
    return jobs


def load_sheets(batch_dir: Path, errors: list[str]) -> dict[str, tuple[Path, dict]]:
    sheets: dict[str, tuple[Path, dict]] = {}
    for path in sorted(batch_dir.rglob("*.index.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"- batch: cannot read sheet index {path.name}: {exc}")
            continue
        if data.get("schema") != "mj-sheet-index-v1":
            errors.append(f"- batch: {path.name} is not an mj-sheet-index-v1 index")
            continue
        sid = str(data.get("sid") or "")
        if not sid:
            errors.append(f"- batch: {path.name} has no sid")
            continue
        if sid in sheets:
            errors.append(f"- batch: duplicate sheet id {sid} ({sheets[sid][0].name}, {path.name})")
            continue
        sheets[sid] = (path, data)
    return sheets


# --- line parsing ----------------------------------------------------------


def is_header(line: str) -> tuple[str, str] | None:
    m = HEADER.match(line)
    if not m:
        return None
    key = m.group(1).strip()
    if key.lower() in ("http", "https"):
        return None
    return key, m.group(2).strip()


def parse_line(line: str, lineno: int) -> tuple[list[dict], list[str], str, list[str]]:
    """Return (refs, actions, note, errors)."""
    refs: list[dict] = []
    actions: list[str] = []
    note: list[str] = []
    errors: list[str] = []
    pending_sheet: str | None = None
    pending_count = 0

    def flush_sheet() -> None:
        nonlocal pending_sheet, pending_count
        if pending_sheet and pending_count == 0:
            errors.append(f"- line {lineno}: sheet {pending_sheet} has no tile numbers")
        pending_sheet = None
        pending_count = 0

    for token in line.split():
        if SHEET_TOKEN.match(token):
            flush_sheet()
            pending_sheet = token.upper()
            continue
        if pending_sheet and re.fullmatch(r"\d{1,3}", token):
            refs.append(
                {
                    "kind": "sheet_ref",
                    "raw": f"{pending_sheet} {token}",
                    "line": lineno,
                    "sid": pending_sheet,
                    "n": int(token),
                }
            )
            pending_count += 1
            continue
        m = JOB_URL.match(token)
        if m:
            params = parse_qs(m.group(2) or "")
            values = params.get("index") or []
            if not values or not values[0].isdigit():
                errors.append(f"- line {lineno}: job URL without ?index=: {token}")
            else:
                refs.append(
                    {
                        "kind": "job_url",
                        "raw": token,
                        "line": lineno,
                        "job_id": m.group(1).lower(),
                        "index": int(values[0]),
                    }
                )
            continue
        m = JOBFILE_TOKEN.match(token)
        if m:
            refs.append(
                {
                    "kind": "job_file_ref",
                    "raw": token,
                    "line": lineno,
                    "prefix": m.group(1).lower(),
                    "index": int(m.group(2)),
                }
            )
            continue
        if token.startswith("inbox/"):
            refs.append({"kind": "inbox_file", "raw": token, "line": lineno})
            continue
        if token in ACTIONS:
            actions.append(ACTIONS[token])
            continue
        note.append(token)

    flush_sheet()
    return refs, actions, " ".join(note).strip(), errors


# --- resolution ------------------------------------------------------------


class Resolver:
    def __init__(self, batch_dir: Path, jobs: JobsIndex, sheets: dict, files: LocalFiles) -> None:
        self.batch_dir = batch_dir
        self.jobs = jobs
        self.sheets = sheets
        self.files = files
        self.errors: list[str] = []
        self.selected: dict[tuple, int] = {}

    def error(self, lineno: int, message: str) -> None:
        self.errors.append(f"- line {lineno}: {message}" if lineno else f"- batch: {message}")

    def duplicate(self, key: tuple, lineno: int) -> bool:
        if key in self.selected:
            self.error(lineno, f"duplicate tile selection (first seen on line {self.selected[key]})")
            return True
        self.selected[key] = lineno
        return False

    def check_range(self, job_id: str, index: int, lineno: int) -> bool:
        rec = self.jobs.records.get(job_id) or {}
        batch_size = rec.get("batch_size")
        if isinstance(batch_size, int) and not isinstance(batch_size, bool) and batch_size > 0:
            if index < 0 or index >= batch_size:
                self.error(
                    lineno,
                    f"index {index} out of range for job {job_id[:8]} (batch_size {batch_size})",
                )
                return False
        return True

    def meta(self, job_id: str | None) -> dict:
        return self.jobs.records.get(job_id or "", {}) or {}

    def find_files(self, job_id: str, index: int) -> tuple[Path | None, Path | None]:
        candidates = self.files.candidates(job_id, index)
        if not candidates:
            return None, None
        preferred = sorted(
            candidates,
            key=lambda p: (
                0 if self.batch_dir.resolve() in p.resolve().parents else 1,
                kind_of(p) != "thumb",
                p.name,
            ),
        )
        thumb = next((p for p in preferred if kind_of(p) == "thumb"), None)
        full = next((p for p in preferred if kind_of(p) == "full"), None)
        return thumb, full

    def build_pick(
        self,
        pick_id: str,
        ref: dict,
        job_id: str | None,
        index: int | None,
        provenance: str,
        resolved_by: str,
        files: dict,
        shas: dict,
        actions: list[str],
        note: str,
        upload_allowed: bool,
        metadata: dict | None = None,
    ) -> dict:
        meta = metadata if metadata is not None else self.meta(job_id)
        web_url = meta.get("web_url")
        if not web_url and job_id and index is not None:
            web_url = f"https://www.midjourney.com/jobs/{job_id}?index={index}"
        return {
            "schema": SCHEMA,
            "pick_id": pick_id,
            "source": {"kind": ref.get("kind"), "raw": ref.get("raw"), "line": ref.get("line")},
            "job_id": job_id,
            "index": index,
            "provenance": provenance,
            "resolved_by": resolved_by,
            "job_type": meta.get("job_type"),
            "size": meta.get("size"),
            "prompt": meta.get("prompt"),
            "sref_codes": list(meta.get("sref_codes") or []),
            "personalization": list(meta.get("personalization") or []),
            "web_url": web_url,
            "files": files,
            "sha256": shas,
            "actions": sort_actions(actions),
            "note": note,
            "resolved_at": utc_now(),
            "upload_allowed": upload_allowed,
        }

    def resolve_job_ref(self, ref: dict, prefix_or_id: str | None) -> str | None:
        if ref["kind"] == "job_url":
            return ref["job_id"]
        if ref["kind"] == "job_file_ref":
            prefix = ref["prefix"]
            matches = self.jobs.by_prefix.get(prefix, set())
            if not matches:
                self.error(ref["line"], f"job {prefix} not found in local jobs.jsonl/feed")
                return None
            if len(matches) > 1:
                names = ", ".join(sorted(matches))
                self.error(ref["line"], f"ambiguous job prefix {prefix} matches {len(matches)} jobs: {names}")
                return None
            return next(iter(matches))
        return prefix_or_id

    def from_job(self, pick_id: str, ref: dict, job_id: str, actions: list[str], note: str) -> dict | None:
        index = ref["index"]
        if not self.check_range(job_id, index, ref["line"]):
            return None
        if self.duplicate((job_id, index), ref["line"]):
            return None
        thumb, full = self.find_files(job_id, index)
        rel_files = {
            "thumb": rel_to(thumb, self.batch_dir) if thumb else None,
            "full": rel_to(full, self.batch_dir) if full else None,
        }
        shas = {
            "thumb": sha256_file(thumb) if thumb else None,
            "full": sha256_file(full) if full else None,
        }
        return self.build_pick(
            pick_id,
            ref,
            job_id,
            index,
            "mj_job",
            "jobs_index" if ref["kind"] != "job_url" else "job_url",
            rel_files,
            shas,
            actions,
            note,
            True,
        )

    def from_sheet(self, pick_id: str, ref: dict, actions: list[str], note: str) -> dict | None:
        sid = ref["sid"]
        if sid not in self.sheets:
            self.error(ref["line"], f"no sheet index for {sid} under {self.batch_dir.name}")
            return None
        index_path, data = self.sheets[sid]
        tiles = data.get("tiles") or []
        tile = next((t for t in tiles if t.get("n") == ref["n"]), None)
        if tile is None:
            self.error(ref["line"], f"sheet {sid} has no tile {ref['n']:02d} (out of range)")
            return None
        job_id = tile.get("job_id")
        index = tile.get("index")
        if not job_id or not isinstance(index, int):
            self.error(ref["line"], f"sheet {sid} tile {ref['n']:02d} has no job_id/index")
            return None
        if self.duplicate((job_id, index), ref["line"]):
            return None
        path = Path(tile.get("file") or "")
        if not path.is_absolute():
            path = index_path.parent / path
        if not path.is_file():
            self.error(ref["line"], f"sheet {sid} tile {ref['n']:02d} file is missing: {tile.get('file')}")
            return None
        digest = sha256_file(path)
        if not tile.get("sha256"):
            self.error(ref["line"], f"sheet {sid} tile {ref['n']:02d} has no sha256")
            return None
        if digest != tile["sha256"]:
            self.error(ref["line"], f"sheet {sid} tile {ref['n']:02d} index sha256 mismatch")
            return None
        kind = kind_of(path)
        files = {"thumb": rel_to(path, self.batch_dir) if kind == "thumb" else None,
                 "full": rel_to(path, self.batch_dir) if kind == "full" else None}
        shas = {"thumb": digest if kind == "thumb" else None, "full": digest if kind == "full" else None}
        thumb, full = self.find_files(job_id, index)
        if not files["thumb"] and thumb:
            files["thumb"] = rel_to(thumb, self.batch_dir)
            shas["thumb"] = sha256_file(thumb)
        if not files["full"] and full:
            files["full"] = rel_to(full, self.batch_dir)
            shas["full"] = sha256_file(full)
        return self.build_pick(
            pick_id, ref, job_id, index, "mj_job", "sheet_index", files, shas, actions, note, True
        )

    def from_inbox(self, pick_id: str, ref: dict, actions: list[str], note: str, upload_ok: bool) -> dict | None:
        inbox = self.batch_dir / "inbox"
        raw = ref["raw"]
        path = (self.batch_dir / raw).resolve()
        inbox_resolved = inbox.resolve()
        if inbox_resolved not in path.parents:
            self.error(ref["line"], f"inbox reference escapes inbox/: {raw}")
            return None
        if not path.is_file():
            self.error(ref["line"], f"inbox file is missing: {raw}")
            return None

        job_id = None
        index = None
        m = UUID_AND_INDEX.search(path.name)
        if m:
            job_id, index = m.group(1).lower(), int(m.group(2))
        else:
            match = self.files.by_sha().get(sha256_file(path))
            if match:
                job_id, index, _ = match

        if job_id is not None and index is not None:
            if not self.check_range(job_id, index, ref["line"]):
                return None
            if self.duplicate((job_id, index), ref["line"]):
                return None
            digest = sha256_file(path)
            kind = kind_of(path)
            resolved_by = "inbox_filename" if m else "inbox_sha256"
            return self.build_pick(
                pick_id,
                ref,
                job_id,
                index,
                "mj_job",
                resolved_by,
                {"thumb": rel_to(path, self.batch_dir) if kind == "thumb" else None,
                 "full": rel_to(path, self.batch_dir) if kind == "full" else None},
                {"thumb": digest if kind == "thumb" else None, "full": digest if kind == "full" else None},
                actions,
                note,
                True,
            )

        if self.duplicate(("external", str(path)), ref["line"]):
            return None
        return self.build_pick(
            pick_id,
            ref,
            None,
            None,
            "external_file",
            "external",
            {"thumb": None, "full": rel_to(path, self.batch_dir)},
            {"thumb": None, "full": sha256_file(path)},
            actions,
            note,
            upload_ok,
            metadata={},
        )


# --- command ---------------------------------------------------------------


def write_errors(batch_dir: Path, errors: list[str]) -> Path:
    out = batch_dir / "resolved" / "errors.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    text = "# picks resolve errors\n\n"
    text += f"Batch: {batch_dir.name}\n"
    text += f"Run: {utc_now()}\n\n"
    text += "\n".join(errors) + "\n"
    tmp = out.with_name(out.name + ".partial")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(out)
    return out


def archive_stale_errors(batch_dir: Path) -> None:
    """A successful run must not leave an errors.md that gates the next step."""
    stale = batch_dir / "resolved" / "errors.md"
    if not stale.exists():
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stale.rename(stale.with_name(f"errors.md.previous-{stamp}"))


def resolve(batch_dir: Path, roots: list[Path]) -> int:
    picks_md = batch_dir / "picks.md"
    if not picks_md.is_file():
        print(f"picks.py: no picks.md in {batch_dir}", file=sys.stderr)
        return 2

    headers: dict[str, str] = {}
    parsed: list[tuple[dict, list[str], str]] = []
    parse_errors: list[str] = []
    for lineno, raw in enumerate(picks_md.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        header = is_header(line)
        if header and not JOB_URL.match(line):
            headers[header[0]] = header[1]
            continue
        refs, actions, note, errors = parse_line(line, lineno)
        parse_errors.extend(errors)
        if not refs:
            parse_errors.append(f"- line {lineno}: no reference on pick line: {line}")
            continue
        if "reject" in actions and len(set(actions)) > 1:
            parse_errors.append(
                f"- line {lineno}: conflicting actions (reject with {'/'.join(a for a in actions if a != 'reject')})"
            )
            continue
        for ref in refs:
            parsed.append((ref, actions or ["keep"], note))

    upload_ok = headers.get("上传", "").strip() == "可以"
    jobs = load_jobs(roots, batch_dir)
    sheet_errors: list[str] = []
    sheets = load_sheets(batch_dir, sheet_errors)
    files = LocalFiles(roots + [batch_dir / "thumbs", batch_dir / "full", batch_dir / "inbox"])
    resolver = Resolver(batch_dir, jobs, sheets, files)
    resolver.errors.extend(sheet_errors + parse_errors)

    picks: list[dict] = []
    for n, (ref, actions, note) in enumerate(parsed, 1):
        pick_id = f"P{n:02d}"
        if ref["kind"] == "sheet_ref":
            pick = resolver.from_sheet(pick_id, ref, actions, note)
        elif ref["kind"] == "inbox_file":
            pick = resolver.from_inbox(pick_id, ref, actions, note, upload_ok)
        else:
            job_id = resolver.resolve_job_ref(ref, None)
            pick = resolver.from_job(pick_id, ref, job_id, actions, note) if job_id else None
        if pick:
            picks.append(pick)

    # Files dropped into inbox/ without a line are picks too; they keep.
    explicit = {(batch_dir / p["files"]["full"]).resolve() for p in picks if p["files"]["full"]}
    explicit |= {(batch_dir / p["files"]["thumb"]).resolve() for p in picks if p["files"]["thumb"]}
    inbox = batch_dir / "inbox"
    if inbox.is_dir():
        for path in sorted(inbox.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in IMG_EXTS:
                continue
            if path.resolve() in explicit:
                continue
            rel = rel_to(path, batch_dir)
            ref = {"kind": "inbox_file", "raw": rel, "line": None}
            pick = resolver.from_inbox(f"P{len(picks) + 1:02d}", ref, ["keep"], "", upload_ok)
            if pick:
                picks.append(pick)

    if resolver.errors:
        path = write_errors(batch_dir, resolver.errors)
        print(
            json.dumps({"ok": False, "errors": len(resolver.errors), "errors_file": str(path)}, ensure_ascii=False)
        )
        return 1

    archive_stale_errors(batch_dir)
    out = batch_dir / "resolved" / "picks.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".partial")
    with tmp.open("w", encoding="utf-8") as fh:
        for pick in picks:
            fh.write(json.dumps(pick, ensure_ascii=False) + "\n")
    tmp.replace(out)
    print(
        json.dumps(
            {"ok": True, "picks": len(picks), "picks_file": str(out), "upload_allowed": upload_ok},
            ensure_ascii=False,
        )
    )
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="picks.py")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("resolve", help="resolve picks.md into resolved/picks.jsonl")
    r.add_argument("batch_dir", type=Path)
    r.add_argument("--roots", default="", help="comma-separated roots to index jobs.jsonl under")
    args = p.parse_args(argv)

    batch_dir = args.batch_dir.resolve()
    if not batch_dir.is_dir():
        print(f"picks.py: not a directory: {batch_dir}", file=sys.stderr)
        return 2

    if args.roots:
        roots = [Path(part).resolve() for part in args.roots.split(",") if part.strip()]
    else:
        roots = []
        probe = batch_dir
        for parent in [batch_dir, *batch_dir.parents]:
            if parent.name == "user_picks":
                probe = parent.parent
                break
        roots = [probe]
    return resolve(batch_dir, roots)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
