"""What the tests of an add-on stand on: a desk in a folder of its own, with one add-on switched on."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from ..cards import pretend, shelf
from ..hub import jobs, operations, places, requests, sheets, texts
from ..hub.call import Call
from . import desk, loading

LIMITS = {"name": 16, "line": 70}


class Desk(unittest.TestCase):
    addon = ""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(self._quiet)
        at_once = mock.patch.object(loading, "A_MOMENT", 0)
        at_once.start()
        self.addCleanup(at_once.stop)
        requests._asked.clear()
        if self.addon:
            self.addCleanup(loading.turn_off, self.addon)
            self.do("switch_addon", addon=self.addon, on=True)

    def _quiet(self) -> None:
        for job in jobs.everywhere():
            jobs.wait(job.sheet, 20)

    def call(self, door: str = "page", language: str = "en", **more: Any) -> Call:
        root = self.root
        return Call(language, door, places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), pretend.comfy(), patience=0, **more)

    def try_to(self, name: str, door: str = "page", language: str = "en", **given: Any) -> dict[str, Any]:
        return operations.run(name, given, self.call(door, language))

    def do(self, name: str, door: str = "page", language: str = "en", **given: Any) -> dict[str, Any]:
        answer = self.try_to(name, door, language, **given)
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def trouble(self, name: str, door: str = "page", **given: Any) -> dict[str, Any]:
        answer = self.try_to(name, door, **given)
        self.assertFalse(answer["ok"], answer)
        return answer["trouble"]

    def top(self, sheet: str) -> sheets.Version:
        return sheets.read(self.call(), sheet).version()

    def finished(self, sheet: str) -> sheets.Version:
        self.assertIsNone(jobs.wait(sheet, 20))
        return self.top(sheet)

    def everything_on_disk(self) -> bytes:
        return b"\n".join(path.read_bytes() for path in self.root.rglob("*") if path.is_file())


def check_words(test: unittest.TestCase, folder: Path) -> None:
    """Every text in every language, with the same gaps, and nothing longer than its place."""
    known = {language: json.loads((folder / "words" / f"{language}.json").read_text(encoding="utf-8")) for language in texts.LANGUAGES}
    for language, said in known.items():
        test.assertEqual(said.keys(), known["en"].keys(), language)
        for key, text in said.items():
            test.assertEqual(_gaps(text), _gaps(known["en"][key]), f"{language} {key}")
            test.assertNotIn("!", text.replace("!=", ""), f"{language} {key}")
            if key.startswith("card.") and (most := LIMITS.get(key.rpartition(".")[2])):
                test.assertLessEqual(len(text), most, f"{language} {key}")
        test.assertFalse(said.keys() & texts.load(language).keys(), language)


def _gaps(text: str) -> set[str]:
    import string

    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


__all__ = ["Desk", "check_words", "desk", "shelf"]
