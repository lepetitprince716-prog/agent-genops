"""One part of the pack by itself in a ComfyUI that has nothing of ours."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from underlight.hub import Call, Repair, Trouble, operations, places
from underlight.models import told_size
from underlight.setup.layers import pack
from underlight.setup.taking import Piece

WHOLE = not (places.PACK / "piece.json").exists()


@unittest.skipUnless(WHOLE, "this is a piece already")
class Taking(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.comfy = Path(folder.name).resolve() / "ComfyUI"
        for name in ("custom_nodes", "models", "user", "input", "output"):
            (self.comfy / name).mkdir(parents=True)
        self.piece = self.comfy / "custom_nodes" / "underlight-piece"
        self.call = Call("en", "shell", places.Places(places.PACK, self.comfy, self.comfy / "user", self.comfy / "input", self.comfy / "output", {}), None)

    def take(self, *parts, **more):
        return operations.run("take", {"parts": list(parts), "into": str(self.comfy), **more}, self.call)

    def run_there(self, *words):
        done = subprocess.run([sys.executable, "-B", str(self.piece / "cli.py"), *words], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_one_part_starts_by_itself_and_offers_only_what_is_there(self):
        told = self.take("circle")["result"]
        size = sum(path.stat().st_size for path in self.piece.rglob("*") if path.is_file())
        self.assertIn(told_size(size), told["said"])
        self.assertEqual({path.parent.name for path in self.piece.glob("cards/*/card.json")}, {"circle_it", "text_to_picture"})
        said = self.run_there("help")
        self.assertIn("mark_place", said)
        for gone in ("set_stage", "train_run", "add_pack"):
            self.assertNotIn(gone, said)
        self.assertTrue((self.piece / "README.md").read_text("utf-8").startswith("# circle"))
        self.assertTrue((self.piece / "LICENSE").is_file())
        self.assertTrue((self.piece / "NOTICE").is_file())
        self.assertFalse([*self.piece.rglob("test_*")])

    def test_what_was_taken_earlier_stays(self):
        self.take("circle")
        self.take("light")
        self.assertEqual(json.loads((self.piece / "piece.json").read_text("utf-8"))["asked"], ["circle", "light"])
        self.assertTrue((self.piece / "cards" / "circle_it").is_dir() and (self.piece / "cards" / "light").is_dir())

    def test_nodes_of_others_get_no_button_from_a_part_nobody_asked_for(self):
        self.take("poster")
        self.assertFalse((self.piece / "editor" / "drawers.js").exists())
        self.take("drawers")
        self.assertTrue((self.piece / "editor" / "drawers.js").exists())

    def test_what_somebody_built_on_a_piece_comes_along_when_more_is_taken(self):
        self.take("moss", tests=True)
        (self.piece / "moss" / "mine").mkdir()
        (self.piece / "moss" / "mine" / "nodes.py").write_text("MINE = 1\n", encoding="utf-8")
        (self.piece / "moss" / "__pycache__").mkdir()
        (self.piece / "moss" / "__pycache__" / "x.pyc").write_bytes(b"x")
        (self.piece / "LICENSE").write_text("changed", encoding="utf-8")
        told = self.take("layers")["result"]
        self.assertEqual((self.piece / "moss" / "mine" / "nodes.py").read_text("utf-8"), "MINE = 1\n")
        self.assertIn("moss/mine/", told["yours"])
        self.assertFalse((self.piece / "moss" / "__pycache__").exists())
        self.assertIn("LICENSE", told["yours_not_taken_over"])
        self.assertIn(told["older_one"], told["yours_not_taken_over"])
        self.assertTrue([*(self.piece / "layers").glob("test_*.py")], "the tests stay, for they were asked for")
        again = self.take("moss")["result"]
        self.assertIn("moss/mine/", again["yours"])
        self.assertNotIn("yours_not_taken_over", again)

    def test_the_tests_run_in_the_folder_they_were_copied_to(self):
        self.take("layers", tests=True)
        done = subprocess.run([sys.executable, "-B", str(self.piece / "check.py"), "layers"], capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-3000:])

    def test_a_part_without_nodes_says_how_it_is_used(self):
        told = self.take("skills")["result"]["then"]
        self.assertIn(str(self.piece / "skills"), told)
        self.piece.rename(self.comfy / "skills-alone")
        told = self.take("trace")["result"]["then"]
        self.assertNotIn("Restart", told)
        lines = told.partition("\n")[2]
        self.assertIn(lines.splitlines()[-1], (self.piece / "README.md").read_text("utf-8"))
        subprocess.run([sys.executable, "-B", "-c", f"{lines}\ntrace.line_drawing"], check=True, cwd=self.comfy, timeout=60)

    def test_somebody_who_names_what_they_want_hears_which_part_does_it(self):
        trouble = self.take("titles")["trouble"]
        self.assertIn("poster (", trouble["say"])
        self.assertEqual(trouble["repairs"][0]["with"], {"parts": ["poster"], "into": str(self.comfy)})
        self.assertIn("circle (", self.take("xyzzy")["trouble"]["say"])

    def test_nodes_alone_come_without_the_page(self):
        told = self.take("moss")["result"]
        self.assertEqual({path.parent.name for path in self.piece.glob("*/__init__.py")}, {"moss"})
        self.assertNotIn("page", told["said"])

    def test_where_the_whole_pack_is_nothing_is_added(self):
        (self.comfy / "custom_nodes" / "underlight-sketchiii").mkdir()
        self.assertEqual(self.take("circle")["trouble"]["code"], "whole_pack_is_there")
        self.assertFalse(self.piece.exists())

    def test_an_unknown_part_is_told_with_those_there_are(self):
        self.assertIn("poster", self.take("posters")["trouble"]["say"])

    def test_a_piece_is_whole(self):
        """Whatever a part imports, and every node of its cards, comes along."""
        taken_by = {}
        for taken in pack().imports:
            taken_by.setdefault(taken.file.relative_to(places.PACK).as_posix(), []).append(taken)
        for part in sorted(pack().parts - {"dev"}):
            piece = Piece.of([part])
            files = {name.as_posix() for name in piece.files()}
            for file in files & taken_by.keys():
                for taken in taken_by[file]:
                    self.assertIn(taken.part, piece.parts, f"{part}: {taken}")
            for card in piece.cards:
                self.assertLessEqual(pack().cards[card]["needs"], piece.parts, f"{part}: {card}")

    def test_the_page_asks_only_for_folders_that_come_along(self):
        parts = Piece.of(["desk"]).parts
        asked = {folder for path in (places.PACK / "desk" / "page").rglob("*") if path.suffix in (".html", ".css", ".js") for folder in re.findall(r"/underlight/(\w+)/", path.read_text("utf-8")) if (places.PACK / folder).is_dir()}
        self.assertIn("fonts", asked)
        self.assertLessEqual(asked - {"training"}, parts)  # the page of training is only named where training is

    def test_the_end_of_a_readme_says_what_comes_along(self):
        desk = Piece.of(["desk"]).parts
        for path in sorted(places.PACK.glob("*/README.md")):
            part = path.parent.name
            if part in pack().parts:
                with self.subTest(part):
                    piece, (has, along, command) = Piece.of([part]), path.read_text("utf-8").rstrip().split("\n")[-3:]
                    self.assertTrue(has.startswith("This part alone "))
                    self.assertEqual({*re.findall(r"`(\w+)`", along)}, {*piece.parts} - {part} - (desk if piece.page else set()))
                    self.assertEqual("no page" in along, not piece.page)
                    self.assertEqual(command, f"`python cli.py take {part} --into <ComfyUI>`")

    def test_the_test_of_a_tool_that_stays_home_stays_home(self):
        self.take("setup", tests=True)
        there = {file.name for file in (self.piece / "setup").glob("*.py")}
        self.assertIn("test_setup.py", there)
        self.assertEqual([name for name in there if name.startswith("test_") and (places.PACK / "setup" / name[5:]).exists() and name[5:] not in there], [])

    def test_the_links_of_a_readme_lead_somewhere(self):
        self.take("hub", "addons", tests=True)
        links = re.findall(r"\]\((?!#)([^)#]+)", (self.piece / "README.md").read_text("utf-8"))
        self.assertIn("ARCHITECTURE.md", links)
        self.assertEqual([link for link in links if not link.startswith("https://") and not (self.piece / link).exists()], [])
        self.assertTrue([link for link in links if link.endswith("blob/main/addons/README.md")])


class Lacking(unittest.TestCase):
    def test_a_repair_or_a_next_step_that_is_not_here_is_not_offered(self):
        trouble = Trouble("comfy_not_running", Repair("open_desk"), Repair("fly_to_the_moon"))
        self.assertEqual([way["do"] for way in trouble.told("en")["repairs"]], ["open_desk"])
        self.assertFalse(operations.here("make", {"card": "no_such_card"}))


if __name__ == "__main__":
    unittest.main()
