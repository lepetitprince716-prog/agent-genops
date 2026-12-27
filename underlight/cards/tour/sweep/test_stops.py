"""Somebody presses stop, or the computer goes out, at any moment of any work: nothing the person gave is lost and nothing lies about that no list knows."""
from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from PIL import Image

from underlight.cards.tour.sweep.sweep import Stand
from underlight.cards.tour.sweep.test_walk import Walker

PICTURES = 5


def post(stand: Stand, path: str) -> None:
    with urlopen(Request(f"{stand.address}{path}", b""), timeout=30):
        pass


def known(user: Path) -> set[str]:
    """Every record, and every version of a sheet and picture of a training in it. One that does not read is not there."""
    found = set()
    for file in user.rglob("*.json"):
        name = file.relative_to(user).as_posix()
        try:
            its = json.loads(file.read_text(encoding="utf-8"))
        except ValueError:
            continue
        found.add(name)
        if isinstance(its, dict):
            found |= {f"{name} {kind} {one.get('id') or one.get('file')}" for kind in ("versions", "pictures") if isinstance(its.get(kind), list) for one in its[kind] if isinstance(one, dict)}
    return found


class Stops(unittest.TestCase):
    def stand(self, base: Path | None = None) -> Stand:
        stand = Stand(base=base)
        self.addCleanup(stand.close)
        return stand

    def give(self, stand: Stand) -> None:
        """Pictures the page has copied here. The person has thrown the slip away, so these copies are the only ones."""
        batch = self.trainings(stand) / "incoming" / "ab12"
        shutil.rmtree(batch, ignore_errors=True)
        batch.mkdir(parents=True)
        for number in range(PICTURES):
            Image.linear_gradient("L").rotate(number * 31).convert("RGB").save(batch / f"{number}.png")

    def trainings(self, stand: Stand) -> Path:
        return stand.base / "user" / "underlight" / "training"

    def tasks(self, stand: Stand) -> list[dict[str, Any]]:
        told: list[dict[str, Any]] = stand.do("list_tasks")["result"]["tasks"]
        return told

    def ended(self, stand: Stand) -> list[dict[str, Any]]:
        for task in self.tasks(stand):
            stand.do("wait", _door="shell", id=task["id"])
        return self.tasks(stand)

    def agrees(self, stand: Stand, given: int) -> None:
        """Each picture lies in one place: still handed over, or taken in and on the list."""
        for training in self.trainings(stand).glob("*/job.json"):
            job = json.loads(training.read_text(encoding="utf-8"))
            listed, lying = [picture["file"] for picture in job["pictures"]], {path.name for path in (training.parent / "pictures").glob("*.*")}
            self.assertEqual(len(listed), len({*listed}), "two pictures have one file")
            self.assertLessEqual({*listed}, lying, "a listed picture is gone")
            waiting = [path.name for path in (self.trainings(stand) / "incoming").rglob("*.png")]
            self.assertGreaterEqual(len(listed) + len(waiting), given, "a picture is neither on the list nor where it was handed over")
            self.assertEqual({Path(picture["source"]).name for picture in job["pictures"]} | {*waiting}, {f"{number}.png" for number in range(given)})

    def test_a_stop_at_every_report(self) -> None:
        for after in range(1, PICTURES + 3):
            stand = self.stand()
            self.give(stand)
            post(stand, f"/stand/stop/{after}")
            begun = stand.do("train_dropped", batch="ab12", name="Dots")
            self.assertTrue(begun["ok"], begun)
            with self.subTest(after=after):
                ended = self.ended(stand)
                self.assertIn(ended[0]["state"], ("stopped", "done"))
                self.assertEqual(stand.faults(), [])
                self.agrees(stand, PICTURES)
                job = json.loads(next(self.trainings(stand).glob("*/job.json")).read_text(encoding="utf-8"))
                lying = {path.name for path in next(self.trainings(stand).glob("*/pictures")).iterdir()}
                self.assertEqual({picture["file"] for picture in job["pictures"]}, lying, "a file no list knows is written over by the next one")

    def test_the_computer_goes_out_at_every_change(self) -> None:
        """Before each change an operation makes on the disk, what lies there is whole: nothing is missing that was there before and is there afterwards."""
        stand = self.stand()
        stand.lay()
        self.give(stand)
        stand.do("train_dropped", batch="ab12", name="Dots")
        self.ended(stand)
        walker, seen = Walker(stand, 1), 0
        for name, schema in walker.operations.items():
            if name not in self.writing(stand):
                continue
            papers = walker.sheets()
            given = {one: walker.fits(one, its, papers[0]) for one, its in schema["properties"].items() if one in schema["required"]}
            before = known(stand.base / "user")
            post(stand, f"/stand/cuts/{name}")
            stand.do(name, **given)
            for task in self.tasks(stand):
                stand.do("stop", id=task["id"])
            self.ended(stand)
            stand.done(papers[0]["id"])
            with urlopen(Request(f"{stand.address}/stand/cuts/", b""), timeout=30) as answer:
                in_place = json.load(answer)
            stay = before & known(stand.base / "user")
            with self.subTest(operation=name):
                self.assertEqual(in_place, [], "written in place: whoever reads it now, or finds it after the computer went out, has half a file")
                for cut in sorted((stand.base / "cuts" / name).glob("*")):
                    seen += 1
                    self.assertEqual(stay - known(cut), set(), f"gone before change {cut.name}")
        self.assertGreater(seen, 60)

    def writing(self, stand: Stand) -> set[str]:
        with urlopen(f"{stand.address}/stand/writing", timeout=30) as answer:
            return {*json.load(answer)}


if __name__ == "__main__":
    unittest.main()
