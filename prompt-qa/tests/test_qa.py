# SPDX-License-Identifier: Apache-2.0
import contextlib
import html
import io
import json
import re
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "skills" / "image-qa" / "scripts"))

import qa  # noqa: E402
from comfykit import png  # noqa: E402
from comfykit.report import shell_quote  # noqa: E402


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = qa.main(["--json", *argv])
    return code, json.loads(out.getvalue())


def lines(report, level):
    return [f["text"] for f in report["findings"] if f["level"] == level]


def picture(path: Path, width=200, height=300, flat=False, workflow=None):
    rows = [bytes(128 for _ in range(width * 3)) if flat else bytes((x * 7 + y * 3) % 256 for x in range(width * 3))
            for y in range(height)]
    png.write_rgb(path, width, height, rows)
    if workflow is not None:
        data = path.read_bytes()
        body = b"prompt\x00" + json.dumps(workflow).encode()
        chunk = struct.pack(">I", len(body)) + b"tEXt" + body + struct.pack(">I", zlib.crc32(b"tEXt" + body) & 0xFFFFFFFF)
        end = data.rindex(b"IEND") - 4
        path.write_bytes(data[:end] + chunk + data[end:])
    return path


WORKFLOW = {"1": {"class_type": "SaveImage", "inputs": {}}}


class SheetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        # qa.py prints resolved paths; on Windows the temporary folder can come as an 8.3 short name.
        self.dir = Path(self.tmp.name).resolve()
        self.out = self.dir / "qa"

    def tearDown(self):
        self.tmp.cleanup()

    def sheet(self):
        return (self.out / "sheet.html").read_text(encoding="utf-8")

    def test_quarters_stay_inside_the_picture(self):
        boxes = qa.quarters(832, 1216)
        self.assertEqual(len(boxes), 4)
        for x0, y0, x1, y1 in boxes.values():
            self.assertTrue(0 <= x0 < x1 <= 832 and 0 <= y0 < y1 <= 1216)
        self.assertEqual(boxes["br"][2:], (832, 1216))

    def test_prepare_puts_pictures_on_the_sheet_in_input_order(self):
        picture(self.dir / "zebra.png", workflow=WORKFLOW)
        picture(self.dir / "apple.png", workflow=WORKFLOW)
        code, report = run("prepare", str(self.dir / "zebra.png"), str(self.dir / "apple.png"), "--out", str(self.out))
        self.assertEqual(code, 0)
        page = self.sheet()
        self.assertLess(page.index("zebra.png"), page.index("apple.png"))
        self.assertEqual(len(list((self.out / "zebra").glob("view_*.png"))), 4)
        self.assertEqual(png.dimensions(self.out / "zebra" / "view_tl.png"), (120, 180))
        self.assertTrue(any("-m webbrowser -t file://" in n for n in report["next"]))
        self.assertTrue(any("stop and wait" in n for n in report["next"]))
        self.assertFalse(any(" notes " in n for n in report["next"]))
        self.assertNotIn("pass", " ".join(lines(report, "ok")))

    def test_sheet_links_survive_url_characters_in_file_names(self):
        name = "shot #1 100% \u96ea.png"
        picture(self.dir / name, workflow=WORKFLOW)
        run("prepare", str(self.dir / name), "--out", str(self.out))
        page = self.sheet()
        self.assertIn('src="../shot%20%231%20100%25%20%E9%9B%AA.png"', page)
        self.assertIn('href="../shot%20%231%20100%25%20%E9%9B%AA.png"', page)
        self.assertIn(f">{name}<", page)

    def test_sheet_commands_repaint_with_comfy_fix(self):
        picture(self.dir / "shot.png", workflow=WORKFLOW)
        run("prepare", str(self.dir / "shot.png"), "--out", str(self.out), "--url", "http://127.0.0.1:8000")
        commands = [html.unescape(c) for c in re.findall(r'data-cmd="([^"]+)"', self.sheet())]
        self.assertEqual(len(commands), 1)
        comfy = shell_quote(str(qa.SCRIPTS / "comfy.py"))
        self.assertIn(f"{comfy} --url http://127.0.0.1:8000 fix ", commands[0])
        self.assertIn("shot.png", commands[0].rsplit(" fix ", 1)[1])
        self.assertIn('data-sx="0.9600" data-sy="0.6400"', self.sheet())
        self.assertIn("--at ${x.toFixed(2)},${y.toFixed(2)}", self.sheet())
        run("sheet", str(self.out))
        self.assertIn("--url http://127.0.0.1:8000 fix", html.unescape(self.sheet()))

    def test_pictures_that_cannot_be_repainted_have_no_click_grid(self):
        picture(self.dir / "plain.png")
        picture(self.dir / "black.png", flat=True)
        code, report = run("prepare", str(self.dir / "plain.png"), str(self.dir / "black.png"), "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertTrue(any("broken render" in t for t in lines(report, "fail")))
        page = self.sheet()
        self.assertNotIn('data-cmd="', page)
        self.assertIn("cannot be repainted", page)
        self.assertIn("a broken render", page)
        self.assertEqual(list((self.out / "black").glob("view_*.png")), [])

    def test_next_after_unreadable_files_holds_no_placeholder(self):
        (self.dir / "broken.png").write_bytes(b"not a picture")
        for argv in (("prepare", str(self.dir / "broken.png"), "--out", str(self.out)),
                     ("sheet", str(self.out)), ("notes", str(self.out))):
            with self.subTest(command=argv[0]):
                code, report = run(*argv)
                self.assertNotEqual(code, 0)
                self.assertTrue(report["next"])
                for text in report["next"]:
                    self.assertNotRegex(text, r"IMAGE|[\[\]]|\.\.\.")

    def test_notes_are_shown_but_decide_nothing(self):
        picture(self.dir / "a.png", workflow=WORKFLOW)
        picture(self.dir / "b.png", workflow=WORKFLOW)
        run("prepare", str(self.dir / "a.png"), str(self.dir / "b.png"), "--out", str(self.out))
        code, report = run("notes", str(self.out))
        self.assertEqual(code, 0)
        self.assertTrue(any(str(self.out / "a" / "notes.json") in n and "view_tl.png" in n for n in report["next"]))
        (self.out / "a" / "notes.json").write_text('Here:\n{"problems": ["six fingers on the raised hand"], '
                                                   '"verdict": "defect", "where": "top"}')
        (self.out / "b" / "notes.json").write_text('{"hands": ["unclear: blurred"], "problems": [], "verdict": "clean"}')
        code, report = run("sheet", str(self.out))
        page = self.sheet()
        self.assertIn("Model notes: six fingers on the raised hand", page)
        self.assertIn("could not check: unclear: blurred", page)
        self.assertEqual(page.count('data-cmd="'), 2)
        self.assertNotIn(" fix ", " ".join(report["next"]))

    def test_unreadable_notes_are_reported_and_left_out(self):
        picture(self.dir / "a.png", workflow=WORKFLOW)
        run("prepare", str(self.dir / "a.png"), "--out", str(self.out))
        (self.out / "a" / "notes.json").write_text("The hands look fine to me.")
        code, report = run("sheet", str(self.out))
        self.assertTrue(any("no JSON object" in t for t in lines(report, "warn")))
        self.assertNotIn("Model notes", self.sheet())

    def test_preparing_more_pictures_adds_them_to_the_sheet(self):
        picture(self.dir / "a.png", workflow=WORKFLOW)
        run("prepare", str(self.dir / "a.png"), "--out", str(self.out))
        second = self.dir / "fixed"
        second.mkdir()
        picture(second / "a.png", workflow=WORKFLOW)
        run("prepare", str(second / "a.png"), "--out", str(self.out))
        self.assertEqual(self.sheet().count("<figure"), 2)
        self.assertTrue((self.out / "a_" / "image.json").is_file())

    def test_empty_folder_says_to_prepare(self):
        code, report = run("sheet", str(self.dir / "nothing"))
        self.assertEqual(code, 2)
        self.assertTrue(any(" prepare " in n for n in report["next"]))
        code, report = run("notes", str(self.dir / "nothing"))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
