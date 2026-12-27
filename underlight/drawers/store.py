from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

log = logging.getLogger("underlight")
_SHAPE = 2
"""Since 2 a file also says whether it is a helper and no style. What was read of the files before that is read once more, the rest stays."""
_TABLES = """
create table if not exists files (path text primary key, kind text not null, stamp text not null, sizes text not null, facts text not null);
create table if not exists sizes (id text primary key, blocks text not null);
create table if not exists used (name text primary key, at real not null);
create table if not exists pictures (path text primary key, stamp text not null, made real not null, words text not null, facts text not null);
create index if not exists newest on pictures (made desc);
create table if not exists faces (key text primary key, at real not null, picture blob not null);
"""


class Store:
    """What was read from the files, so that it is read once. Everything in here can be read again, so a damaged one is set aside and begun anew."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self._path = folder / "seen.db"
        self._lock = threading.RLock()
        try:
            self._open()
        except sqlite3.DatabaseError as error:
            log.warning("the index of the drawers is damaged and is made anew: %s", error)
            os.replace(self._path, self._path.with_name(f"seen-damaged-{int(time.time())}.db"))
            self._open()

    def _open(self) -> None:
        self._known = sqlite3.connect(self._path, check_same_thread=False, timeout=10)
        try:
            before = self._known.execute("pragma user_version").fetchone()[0]
            if before not in (0, 1, _SHAPE):
                raise sqlite3.DatabaseError("written by another version")
            self._known.execute("pragma journal_mode = wal")
            self._known.execute("pragma synchronous = normal")
            self._known.executescript(_TABLES)
            if before == 1:
                with self._known:
                    self._known.execute("delete from files where kind = 'style'")
            self._known.execute(f"pragma user_version = {_SHAPE}")
            self._known.execute("select count(*) from files").fetchone()
        except sqlite3.DatabaseError:
            self._known.close()
            raise

    def close(self) -> None:
        with self._lock:
            self._known.close()

    def ask(self, question: str, *given: Any) -> list[tuple[Any, ...]]:
        with self._lock:
            return self._known.execute(question, given).fetchall()

    def keep(self, table: str, rows: Iterable[tuple[Any, ...]]) -> None:
        rows = list(rows)
        if rows:
            with self._lock, self._known:
                self._known.executemany(f"insert or replace into {table} values ({', '.join('?' * len(rows[0]))})", rows)

    def forget(self, table: str, column: str, values: Iterable[Any]) -> None:
        with self._lock, self._known:
            self._known.executemany(f"delete from {table} where {column} = ?", [(value,) for value in values])


def text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
