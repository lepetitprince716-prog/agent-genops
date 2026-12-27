"""A hand that presses anything in any order, with anything in it: the desk stays whole and always says a sentence.

No operation is named here that the desk could not lose. What is asked for comes from the operations themselves, and what has to hold afterwards holds for every one of them."""
from __future__ import annotations

import io
import json
import os
import random
import re
import unittest
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from underlight.cards.tour.sweep.sweep import LACKS, LANGUAGES, Stand

STEPS = int(os.environ.get("UNDERLIGHT_STEPS", "150"))
SEEDS = range(int(os.environ.get("UNDERLIGHT_FROM", "1")), int(os.environ.get("UNDERLIGHT_FROM", "1")) + 3)
ODD: tuple[Any, ...] = ("", " ", "0", "-1", "nan", "../../x", "C:\\x", "//elsewhere/x", "一只蜗牛", "🐌" * 40, "a.b.c", "v1", "v999", 0, -1, 1e308, 0.5, True, None, [], {}, [[]], {"a": 1}, "x" * 5000)
KEY = re.compile(r"^[a-z_]+(\.[a-z_0-9]+)+$")
OWN_LETTERS = {"zh-Hans": r"[\u4e00-\u9fff]", "zh-Hant": r"[\u4e00-\u9fff]", "ja": r"[\u3040-\u30ff\u4e00-\u9fff]", "ko": r"[\uac00-\ud7a3]"}
EMPTY = {"id": "v1", "picture": "", "card": "text_to_picture", "choice": ""}
ENDS = {"close_comfyui", "restart_comfyui", "wait", "remove_underlight"}
"""These end the desk that is asked, or wait for something that will not come."""


def odd_files(folder: Path) -> list[Path]:
    """What people really hand over: pictures of every kind and shape, whole and cut off, and files that are something else than their name says."""
    folder.mkdir(parents=True, exist_ok=True)
    made: dict[str, bytes] = {"empty.png": b"", "zeros.png": bytes(4096), "words.png": b"not a picture", "list.json": b"[1, 2]", "number.json": b"7", "deep.json": b"[" * 3000, "nan.json": b'{"a": NaN}', "none.json": b"null",
                              "cut.json": b'{"nodes": [{"id": 1,', "odd.json": json.dumps({"nodes": [{"id": "a", "type": None}, 3], "links": [None], "version": "x"}).encode(), "empty.json": b"{}", "blank.safetensors": b"\xff" * 64, "short.safetensors": b"\x10\0\0\0\0\0\0\0{}",
                              "film.mp4": b"\0\0\0\x18ftypmp42", "letters.txt": "一只蜗牛".encode("gbk"), "cube.cube": b"LUT_3D_SIZE 0\n", "archive.zip": b"PK\x05\x06" + bytes(18)}
    whole = Image.linear_gradient("L")
    kinds = {
        "tiny.png": whole.resize((1, 1)), "strip.png": whole.resize((20, 900)).convert("RGB"), "grey.png": whole, "sixteen.png": Image.fromarray((np.asarray(whole).astype(np.uint16) * 257)), "bit.png": whole.convert("1"),
        "cutout.png": Image.merge("RGBA", (whole, whole, whole, whole)), "greycut.png": Image.merge("LA", (whole, whole)), "ink.jpg": whole.convert("CMYK"), "web.webp": whole.convert("RGB"), "moves.gif": whole.convert("P"),
    }
    for name, picture in kinds.items():
        held = io.BytesIO()
        picture.save(held, "JPEG" if name.endswith("jpg") else None if "." not in name else name.rpartition(".")[2].upper())
        made[name] = held.getvalue()
        made[f"half-{name}"] = held.getvalue()[: len(held.getvalue()) // 2]
    clear = whole.convert("P")
    held = io.BytesIO()
    clear.save(held, "PNG", transparency=0)
    made["clear.png"] = held.getvalue()
    turned = Image.Exif()
    turned[0x0112] = 6
    held = io.BytesIO()
    whole.resize((320, 200)).convert("RGB").save(held, "JPEG", exif=turned)
    made["upright.jpg"] = held.getvalue()
    for name, what in made.items():
        (folder / name).write_bytes(what)
    return [folder / name for name in made] + [folder, folder / "nothing.png"]


class Walker:
    def __init__(self, stand: Stand, seed: int) -> None:
        self.stand, self.chance, self.log = stand, random.Random(seed), []  # type: ignore[var-annotated]
        self.operations = {one["name"]: one["schema"] for one in stand.ask("/underlight/operations") if one["name"] not in ENDS}
        self.typed = {one["name"] for one in stand.ask("/underlight/operations", headers={"X-Underlight-Door": "shell"})}
        self.writing = {*stand.ask("/stand/writing")}
        self.moved: set[str] = set()

    def world(self) -> None:
        """What happens around the desk meanwhile: somebody tidies up a picture or a model, or ComfyUI takes nothing for a while."""
        match self.chance.randrange(4):
            case 0:
                if pictures := sorted((self.stand.base / "output").rglob("*.png")):
                    gone = self.chance.choice(pictures)
                    self.moved.add(gone.relative_to(self.stand.base / "output").as_posix())
                    gone.rename(self.stand.base / f"moved-{len(self.moved)}.png")
                    self.log.append(f"{gone.name} is moved away")
            case 1:
                if models := sorted((self.stand.base / "models").rglob("*.safetensors")):
                    gone = self.chance.choice(models)
                    gone.rename(self.stand.base / gone.name)
                    self.log.append(f"{gone.name} is moved away")
            case number:
                self.stand.hold("refuse" if number == 2 else "go")
                self.log.append("ComfyUI takes nothing" if number == 2 else "ComfyUI takes pictures again")

    def sheets(self) -> list[dict[str, Any]]:
        return self.stand.do("list_sheets")["result"]["sheets"]

    def fits(self, name: str, schema: dict[str, Any], paper: dict[str, Any]) -> Any:
        """Something the argument is meant for."""
        version = self.chance.choice(paper["versions"] or [EMPTY])
        known = {
            "sheet": paper["id"], "version": version["id"], "id": paper["id"], "idea": "a cat on a roof", "words": "a dog on a boat", "file": version["picture"], "picture": version["picture"], "number": 1,
            "card": version["card"], "model": version["choice"], "settings": {}, "title": "boats",
        }
        if "enum" in schema:
            return self.chance.choice(schema["enum"])
        if name in known:
            return known[name]
        return {"string": "a", "integer": 1, "number": 1.0, "boolean": self.chance.random() < 0.5, "array": [], "object": {}}.get(schema.get("type", ""), "a")

    def step(self, odd: float) -> tuple[str, dict[str, Any], dict[str, Any]]:
        name = self.chance.choice([*self.operations])
        schema, paper = self.operations[name], self.chance.choice(self.sheets() or [{"id": "none", "versions": []}])
        given = {one: self.fits(one, its, paper) for one, its in schema["properties"].items() if one in schema["required"] or self.chance.random() < 0.4}
        for one in given:
            if self.chance.random() < odd:
                given[one] = self.chance.choice(ODD)
        self.log.append(f"{name} {json.dumps(given, ensure_ascii=False)[:160]}")
        self.language = self.chance.choice(LANGUAGES)
        asked = self.stand.do(name, _language=self.language, **given)
        return name, given, asked


class Walk(unittest.TestCase):
    def walk(self, odd: float) -> None:
        for seed in SEEDS:
            stand = Stand()
            self.addCleanup(stand.close)
            stand.lay()
            walker, papers = Walker(stand, seed), stand.do("list_sheets")["result"]["sheets"]
            for number in range(STEPS // len(SEEDS)):
                if number % 9 == 8:
                    walker.world()
                name, given, told = walker.step(odd)
                with self.subTest(seed=seed, last=walker.log[-3:]):
                    self.assertEqual(stand.faults(), [], "the desk ended in an error of Python")
                    self.says(told, walker, walker.language)
                    papers = self.whole(stand, walker, papers, name, given)
                if stand.faults():
                    break
            before = {one["id"]: one for one in walker.sheets()}
            again = Stand(stand.base)
            self.addCleanup(again.close)
            after = {one["id"]: one for one in again.do("list_sheets")["result"]["sheets"]}
            self.assertEqual({id: [version["id"] for version in one["versions"]] for id, one in after.items()}, {id: [version["id"] for version in one["versions"]] for id, one in before.items()}, "a restart changes nothing that was finished")

    def says(self, told: dict[str, Any], walker: Walker, language: str = "en") -> None:
        """An answer is a result, or a sentence with ways out that are there."""
        if told["ok"]:
            following = [told["next"]] if told.get("next") else []
        else:
            say = told["trouble"]["say"]
            if LACKS.search(say):
                return
            self.assertFalse(KEY.match(say) or re.search(r"\{\w+\}|\bNone\b|Traceback|<class ", say), say)
            self.assertNotEqual(told["trouble"]["code"], "our_fault", say)
            self.assertFalse(re.search(r"(?<![A-Za-z\d.])\d+\.0(?![\d.])|\d\.\d{5}", say), f"no person writes a number so: {say}")
            if language in OWN_LETTERS and re.search(r"[a-z]+ (?:[a-z]+ ){3}", say):
                self.assertRegex(say, OWN_LETTERS[language])
            following = told["trouble"]["repairs"]
        for one in following:
            self.assertFalse(KEY.match(one["say"]) or re.search(r"\{\w+\}", one["say"]), one["say"])
            if one["do"] in walker.operations:
                self.assertLessEqual({*one["with"]}, {*walker.operations[one["do"]]["properties"]}, one)

    def whole(self, stand: Stand, walker: Walker, before: list[dict[str, Any]], name: str, given: dict[str, Any]) -> list[dict[str, Any]]:
        now: list[dict[str, Any]] = stand.do("list_sheets")["result"]["sheets"]
        was = {paper["id"]: {version["id"]: version for version in paper["versions"]} for paper in before}
        for paper in now:
            if paper["id"] in was and name not in walker.writing:
                self.assertLessEqual({*was[paper["id"]]}, {version["id"] for version in paper["versions"]}, f"{name} only reads")
            for version in paper["versions"] if paper["id"] in was else ():
                source = was[paper["id"]].get(version["source"])
                if source and version["id"] not in was[paper["id"]] and (source["card"], source["choice"]) == (version["card"], version["choice"]):
                    held = {one: source["settings"].get(one) for one in source["touched"] if one not in {**given, **(asked if isinstance(asked := given.get("settings"), dict) else {}), **source["given_back"], **source["turned"]}}
                    self.assertEqual({one: version["settings"].get(one) for one in held}, held, f"{name} changes what the person holds")
        for paper in now:
            names = [version["id"] for version in paper["versions"]]
            self.assertEqual(len(names), len({*names}), "two versions have one name")
            self.assertIn(paper["now"], [*names, ""], "what lies on top is there")
            for version in paper["versions"]:
                self.assertIn(version["source"].split("/")[-1], [*names, "", *([version["source"].split("/")[-1]] if "/" in version["source"] else [])])
                for piece in version["pieces"] if version["state"] == "done" else ():
                    if piece["file"] and piece["file"] not in walker.moved:
                        self.assertTrue((stand.base / "output" / piece["file"]).is_file() or (stand.base / "input" / piece["file"]).is_file(), f"{paper['id']}/{version['id']} has lost {piece['file']}")
        for file in Path(stand.base / "user").rglob("*.json"):
            json.loads(file.read_text(encoding="utf-8"))
        return now

    def test_every_operation_with_every_file(self) -> None:
        """Whoever takes a file is handed each of them, also those that were cut off on the way."""
        stand = Stand()
        self.addCleanup(stand.close)
        stand.lay()
        walker, files = Walker(stand, 1), odd_files(stand.base / "output" / "handed")
        for name, schema in walker.operations.items():
            for one, its in schema["properties"].items():
                if its.get("type") != "string" or "enum" in its or not re.search(r"\bfile|\bpath|picture|workflow|\bdrawing", f"{one} {its.get('description', '')}", re.I):
                    continue
                for file in files:
                    given = {other: walker.fits(other, what, walker.sheets()[0]) for other, what in schema["properties"].items() if other in schema["required"]} | {one: str(file)}
                    with self.subTest(operation=name, argument=one, file=file.name):
                        told = stand.do(name, _door="shell" if name in walker.typed else "page", **given)
                        self.assertEqual(stand.faults(fresh=True), [])
                        self.says(told, walker)
        self.whole(stand, walker, [], "", {})

    def test_with_what_was_meant(self) -> None:
        self.walk(0)

    def test_with_anything(self) -> None:
        self.walk(0.4)


if __name__ == "__main__":
    unittest.main()
