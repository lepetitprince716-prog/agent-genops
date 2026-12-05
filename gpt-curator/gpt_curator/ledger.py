"""SQLite verdict cache and content-addressed quarantine."""

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from .schemas import VERDICTS

_DDL = """
CREATE TABLE IF NOT EXISTS verdicts (
    image_sha256 TEXT NOT NULL, rubric_hash TEXT NOT NULL, stage TEXT NOT NULL,
    model TEXT NOT NULL, verdict TEXT NOT NULL CHECK (verdict IN ('KEEP','BORDERLINE','REJECT')),
    craft_score INTEGER, style_cohesion INTEGER, defects_json TEXT NOT NULL,
    lighting_pole TEXT, shot_type TEXT, reason TEXT NOT NULL, source_path TEXT,
    updated_utc TEXT NOT NULL, PRIMARY KEY (image_sha256, rubric_hash, stage)
);
CREATE INDEX IF NOT EXISTS verdicts_by_rubric ON verdicts (rubric_hash, stage, image_sha256);
CREATE TABLE IF NOT EXISTS quarantine (
    image_sha256 TEXT PRIMARY KEY NOT NULL, reason TEXT NOT NULL, defects_json TEXT NOT NULL,
    model TEXT NOT NULL, quarantined_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY NOT NULL, pool_name TEXT NOT NULL, task_type TEXT NOT NULL,
    rubric_hash TEXT NOT NULL, model TEXT NOT NULL, stats_json TEXT NOT NULL, created_utc TEXT NOT NULL
);
"""

_ORDER = "CASE stage WHEN 'deep' THEN 0 WHEN 'screen' THEN 1 ELSE 2 END, updated_utc DESC, stage"
_QUARANTINE = "INSERT INTO quarantine VALUES (?, ?, ?, ?, ?) ON CONFLICT(image_sha256) DO NOTHING"


def _now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


class Ledger:
    def __init__(self, path="verdicts.sqlite"):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL").fetchone()
            db.executescript(_DDL)

    @contextmanager
    def _connect(self):
        with closing(sqlite3.connect(self.path, timeout=30)) as db:
            db.execute("PRAGMA busy_timeout=30000")
            db.row_factory = sqlite3.Row
            with db:
                yield db

    def record_verdict(
        self, image_sha256, rubric_hash, stage, model, verdict, *, craft_score=None,
        style_cohesion=None, defects=(), lighting_pole=None, shot_type=None,
        reason="", source_path=None,
    ):
        self.record_sheet(rubric_hash, stage, model, [{
            "image_sha256": image_sha256, "verdict": verdict, "craft_score": craft_score,
            "style_cohesion": style_cohesion, "defects": defects, "lighting_pole": lighting_pole,
            "shot_type": shot_type, "reason": reason, "source_path": source_path,
        }])

    def record_sheet(self, rubric_hash, stage, model, cells):
        now = _now()
        with self._connect() as db:
            for cell in cells:
                sha, verdict = cell["image_sha256"], cell["verdict"]
                if verdict not in VERDICTS:
                    raise ValueError(f"invalid verdict: {verdict}")
                defects = json.dumps(cell.get("defects", []))
                reason = cell.get("reason", "")
                source = cell.get("source_path")
                db.execute(
                    """INSERT INTO verdicts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(image_sha256, rubric_hash, stage) DO UPDATE SET
                         model=excluded.model, verdict=excluded.verdict, craft_score=excluded.craft_score,
                         style_cohesion=excluded.style_cohesion, defects_json=excluded.defects_json,
                         lighting_pole=excluded.lighting_pole, shot_type=excluded.shot_type,
                         reason=excluded.reason, source_path=excluded.source_path,
                         updated_utc=excluded.updated_utc""",
                    (sha, rubric_hash, stage, model, verdict, cell.get("craft_score"),
                     cell.get("style_cohesion"), defects, cell.get("lighting_pole"),
                     cell.get("shot_type"), reason, str(source) if source is not None else None, now),
                )
                if verdict == "REJECT":
                    db.execute(_QUARANTINE, (sha, reason, defects, model, now))

    def quarantine_sha(self, image_sha256, reason, defects=(), model="manual"):
        with self._connect() as db:
            db.execute(_QUARANTINE, (image_sha256, reason, json.dumps(defects), model, _now()))

    def unquarantine(self, image_sha256, *, force_reason):
        if not isinstance(force_reason, str) or not force_reason.strip():
            raise ValueError("unquarantine requires a nonempty force_reason")
        with self._connect() as db:
            removed = db.execute("DELETE FROM quarantine WHERE image_sha256=?", (image_sha256,))
            if removed.rowcount:
                db.execute(
                    "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (uuid4().hex, "", "unquarantine", "", "manual",
                     json.dumps({"image_sha256": image_sha256, "force_reason": force_reason}), _now()),
                )
            return bool(removed.rowcount)

    def is_quarantined(self, image_sha256):
        with self._connect() as db:
            return db.execute("SELECT 1 FROM quarantine WHERE image_sha256=?", (image_sha256,)).fetchone() is not None

    def quarantined_shas(self):
        with self._connect() as db:
            return {row[0] for row in db.execute("SELECT image_sha256 FROM quarantine")}

    def effective_verdict(self, image_sha256, rubric_hash):
        with self._connect() as db:
            return db.execute(
                f"""SELECT CASE WHEN EXISTS (SELECT 1 FROM quarantine WHERE image_sha256=?)
                           THEN 'REJECT' ELSE
                             (SELECT verdict FROM verdicts WHERE image_sha256=? AND rubric_hash=?
                              ORDER BY {_ORDER} LIMIT 1)
                           END""",
                (image_sha256, image_sha256, rubric_hash),
            ).fetchone()[0]

    def cached_stage(self, rubric_hash, stage):
        with self._connect() as db:
            return {row[0] for row in db.execute(
                "SELECT image_sha256 FROM verdicts WHERE rubric_hash=? AND stage=?", (rubric_hash, stage)
            )}

    @contextmanager
    def pool_snapshot(self, rubric_hash=None, *, publishing=False):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE" if publishing else "BEGIN")
            rows = db.execute(
                f"""SELECT v.*, q.image_sha256 IS NOT NULL AS quarantined
                    FROM verdicts v LEFT JOIN quarantine q USING (image_sha256)
                    WHERE (? IS NULL OR v.rubric_hash=?) ORDER BY {_ORDER}""",
                (rubric_hash, rubric_hash),
            )
            effective = {}
            for row in rows:
                effective.setdefault((row["rubric_hash"], row["image_sha256"]), dict(row))
            yield effective

    def record_run(self, pool_name, task_type, rubric_hash, model, stats):
        run_id = uuid4().hex
        with self._connect() as db:
            db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (run_id, pool_name, task_type, rubric_hash, model, json.dumps(stats), _now()))
        return run_id

    def stats(self):
        with self._connect() as db:
            db.execute("BEGIN")
            rows = db.execute("SELECT verdict, COUNT(*) FROM verdicts GROUP BY verdict")
            counts = dict(rows)
            return {
                "verdicts": {verdict: counts.get(verdict, 0) for verdict in VERDICTS},
                "quarantine": db.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0],
                "runs": db.execute("SELECT COUNT(*) FROM runs").fetchone()[0],
            }
