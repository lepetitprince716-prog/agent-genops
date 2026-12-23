"""The running desk as the tour sees it: its cards, its queue, its graphics card, and the sheets that are the tour's own."""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from ...hub import jobs, places, sheets
from ...hub.call import Call
from ...hub.comfy import Comfy, Refused

_LOOKS = 0.25
_ARRIVES, _LONGEST = 60, 3600


class PersonDraws(Exception):
    """Somebody else has something in ComfyUI's queue."""


class Failed(Exception):
    """A step said no. `trouble` is what it said, in full."""

    def __init__(self, trouble: dict[str, Any]) -> None:
        super().__init__(trouble.get("say") or trouble.get("code"))
        self.trouble = trouble

    def wants(self, repair: str) -> bool:
        return any(one["do"] == repair for one in self.trouble.get("repairs", ()))


class Desk:
    def __init__(self, start: places.LastStart, out: Path) -> None:
        self.comfy, self.places, self.out = Comfy(start.url), start.places, out
        self.call = Call("en", "page", start.places, self.comfy)
        self._mine = out / "sheets.json"
        self.mine: set[str] = set(json.loads(self._mine.read_text("utf-8"))) if self._mine.is_file() else set()
        self._definitions: dict[str, Any] = {}
        self._most, self._ends = 0.0, threading.Event()
        device = (self.comfy.get("/system_stats").get("devices") or [{}])[0]
        self._has_card = device.get("type", "cpu") != "cpu"
        self.card = re.sub(r"^\w+:\d+ | : .*$", "", str(device.get("name", ""))) if self._has_card else ""
        self.card_gb = round(device.get("vram_total", 0) / 2**30) if self._has_card else 0

    def do(self, operation: str, **given: Any) -> dict[str, Any]:
        answer = self.comfy.post(f"/underlight/do/{operation}?language=en", given, timeout=90)
        if not answer["ok"]:
            raise Failed(answer["trouble"])
        return answer["result"]

    def definitions(self) -> dict[str, Any]:
        """Every node ComfyUI knows, asked for once."""
        self._definitions = self._definitions or self.comfy.get("/object_info", timeout=60)
        return self._definitions

    def cards(self) -> list[dict[str, Any]]:
        return [card for card in self.do("open_page", language="en")["cards"] if card["id"] != "own"]

    def sheet(self, id: str) -> dict[str, Any]:
        return self.do("read_sheet", sheet=id)

    def comes(self, sheet: str, before: set[str]) -> dict[str, Any]:
        """The version another door puts on a sheet, once it is drawn."""
        until, version = time.monotonic() + _LONGEST, None
        while time.monotonic() < until and (version is None or version["state"] in ("waiting", "drawing")):
            time.sleep(_LOOKS)
            version = next((one for one in reversed(self.sheet(sheet)["versions"]) if one["id"] not in before), None)
            if version is None and time.monotonic() > until - _LONGEST + _ARRIVES:
                break
        if version is None or version["state"] != "done":
            raise Failed((version or {}).get("trouble") or {"code": "not_drawn", "say": "It was sent and never drawn.", "sheet": sheet})
        return version

    def keep_apart(self, sheet: str) -> str:
        """Written down at once, so that a tour that was ended hard finds its sheets again."""
        self.mine.add(sheet)
        self._mine.write_text(json.dumps(sorted(self.mine)), encoding="utf-8")
        return sheet

    def standing(self) -> set[str]:
        return {path.stem for path in (self.places.data / "sheets").glob("*.json")}

    def twin(self, sheet: str) -> str:
        """A second sheet with the same things on it, for another door."""
        folder, id = self.places.data / "sheets", sheets.free_name(self.call)
        self.keep_apart(id)
        same = json.loads((folder / f"{sheet}.json").read_text("utf-8"))
        places.write(folder / f"{id}.json", json.dumps({**same, "id": id}, ensure_ascii=False))
        return id

    def heed(self) -> None:
        """Go on only while nobody else draws."""
        try:
            queue = self.comfy.get("/queue")
        except (OSError, ValueError):
            return
        if any(not self._ours(entry) for name in ("queue_running", "queue_pending") for entry in queue[name]):
            raise PersonDraws

    def _ours(self, entry: list[Any]) -> bool:
        extra = entry[3] if len(entry) > 3 else {}
        note = (((extra.get("extra_pnginfo") or {}).get("workflow") or {}).get("extra") or {}).get("underlight") or {}
        # What a card looks at before it draws has no sheet. It is asked for by the tour or by the open page.
        return note["sheet"] in self.mine if note.get("sheet") else extra.get("client_id") == jobs.CLIENT

    def __enter__(self) -> Desk:
        if self._has_card:
            threading.Thread(target=self._look, daemon=True).start()
        return self

    def __exit__(self, *_: Any) -> None:
        self._ends.set()

    def _look(self) -> None:
        while not self._ends.wait(_LOOKS):
            try:
                device = (self.comfy.get("/system_stats", timeout=5).get("devices") or [{}])[0]
                self._most = max(self._most, (device.get("vram_total", 0) - device.get("vram_free", 0)) / 2**30)
            except (OSError, ValueError, Refused):
                continue

    def most(self) -> float:
        """The most that was in use on the card since the last time somebody asked, in GB."""
        most, self._most = self._most, 0.0
        return round(most, 1)

    def pieces(self, version: dict[str, Any], name: str) -> list[str]:
        """The files of a version, copied beside the notes, by their names there."""
        folder = self.out / "pictures"
        folder.mkdir(parents=True, exist_ok=True)
        kept = []
        for number, piece in enumerate((piece for piece in version["pieces"] if piece["file"]), 1):
            path = self.places.output / piece["file"]
            if path.is_file():
                ending = "".join(path.suffixes[-2:]) if path.name.endswith(".clear.png") else path.suffix
                shutil.copyfile(path, folder / f"{name}-{number}{ending}")
                kept.append(f"pictures/{name}-{number}{ending}")
        return kept

    def put_away(self) -> None:
        """The sheets of the tour leave the desk, with their pictures and graphs. Nothing is deleted: they lie in the tour's folder."""
        for id in sorted(self.mine):
            its = self.places.data / "sheets" / f"{id}.json"
            if its.is_file():
                sheet = json.loads(its.read_text("utf-8"))
                self._quiet(id)
                for file in {piece["file"] for version in sheet["versions"] for piece in version["pieces"] if piece["file"]}:
                    self._move(self.places.output / file, "output")
                self._move(its, "sheets")
                self._move(its.with_name(its.name + ".before"), "sheets")
                self._move(self.places.data / "graphs" / id, "graphs")
        self.mine = set()
        self._mine.unlink(missing_ok=True)

    def _quiet(self, sheet: str) -> None:
        try:
            self.do("stop", id=sheet)
        except (Failed, OSError, Refused):
            pass

    def _move(self, path: Path, to: str) -> None:
        if path.exists():
            folder = self.out / "put away" / to
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / path.name
            if target.exists():
                target = folder / f"{time.time_ns()}-{path.name}"
            places.patiently(lambda: shutil.move(str(path), target))
