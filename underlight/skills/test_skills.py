import json
import re
import unittest
from pathlib import Path

import underlight  # noqa: F401  registers the operations of every part
from underlight.cards import batch, shelf
from underlight.hub import operations, places, toolbox
from underlight.models import catalogue

HERE = Path(__file__).resolve().parent
WRITING = shelf.HERE / "writing"
SKILLS = sorted(path.parent for path in HERE.glob("*/SKILL.md"))
PAGES = [page for skill in SKILLS for page in sorted(skill.rglob("*.md"))]
CALL = re.compile(r"`([a-z_]+)\(([^`]*)\)`")
NAME = re.compile(r"`([a-z]+(?:_[a-z]+)*)`")
NOT_OURS = {"custom_nodes", "guide", "compile", "ok", "ssh", "mcp"}
SCRIPTS = {"Chinese": r"[\u4e00-\u9fff]", "Traditional Chinese": r"[畫圖錯點動這個]", "Japanese": r"[\u3040-\u30ff]", "Korean": r"[\uac00-\ud7af]", "English": r"[a-z]{4}"}


def head(skill: Path) -> dict[str, str]:
    top = (skill / "SKILL.md").read_text("utf-8").split("---\n")[1]
    pairs = (line.split(": ", 1) for line in top.splitlines())
    return {name: json.loads(value) if value.startswith('"') else value for name, value in pairs}


def offered() -> dict[str, operations.Operation]:
    return {op.name: op for op in (*toolbox.tools(), *operations.offered("chat"), *operations.offered("shell"))}


class Folders(unittest.TestCase):
    def test_the_head_is_what_ai_programs_read(self):
        for skill in SKILLS:
            told = head(skill)
            self.assertEqual(told["name"], skill.name)
            self.assertLessEqual(len(told["description"]), 1024, skill.name)
            for language, letters in SCRIPTS.items():
                self.assertRegex(told["description"], letters, f"{skill.name}: no trigger words in {language}")

    def test_the_first_page_stays_short(self):
        for skill in SKILLS:
            self.assertLessEqual(len((skill / "SKILL.md").read_text("utf-8").splitlines()), 115, skill.name)

    def test_a_copied_folder_lacks_nothing(self):
        for page in PAGES:
            skill = next(s for s in SKILLS if page.is_relative_to(s))
            for link in re.findall(r"\]\(([^)#:]+)(?:#[^)]*)?\)", page.read_text("utf-8")):
                target = (page.parent / link).resolve()
                self.assertTrue(target.is_file() and target.is_relative_to(skill), f"{page.name} -> {link}")

    def test_every_page_is_reached_from_the_first(self):
        for skill in SKILLS:
            linked = {(page.parent / link).resolve() for page in skill.rglob("*.md") for link in re.findall(r"\]\(([^)#:]+)", page.read_text("utf-8"))}
            self.assertEqual({p for p in skill.rglob("*.md") if p.name != "SKILL.md"} - linked, set(), skill.name)


class Names(unittest.TestCase):
    """A tool, an argument or a card that a page names has to exist, or an AI asks for something that is not there."""

    def test_calls_name_tools_and_their_arguments(self):
        for page in PAGES:
            for name, given in CALL.findall(page.read_text("utf-8")):
                self.assertIn(name, offered(), page.name)
                for argument in re.findall(r"(\w+)=", given):
                    self.assertIn(argument, offered()[name].schema["properties"], f"{page.name}: {name}")

    @unittest.skipIf((places.PACK / "piece.json").exists(), "the pages speak of the whole pack")
    def test_single_words_in_code_are_tools_arguments_or_ids(self):
        known = set(offered()) | {field for op in offered().values() for field in op.schema["properties"]} | {skill.name for skill in SKILLS}
        known |= {card.id for card in shelf.cards().values()} | set(catalogue()["bundles"]) | set(toolbox.JOBS) | {*batch.NAMES, *batch.QUALITIES, *batch.HOW_FAR} | NOT_OURS
        for page in PAGES:
            if page.is_relative_to(HERE / "underlight"):
                self.assertEqual(set(NAME.findall(page.read_text("utf-8"))) - known, set(), page.name)

    def test_the_prompt_skill_needs_no_tools(self):
        for page in (HERE / "picture-prompt").rglob("*.md"):
            self.assertEqual(set(NAME.findall(page.read_text("utf-8"))) & set(offered()), set(), page.name)


class Cards(unittest.TestCase):
    def test_the_cards_are_the_ones_the_desk_hands_out(self):
        copies = {path.name: path.read_text("utf-8") for path in (HERE / "picture-prompt/models").glob("*.md")}
        ours = {path.name: path.read_text("utf-8") for path in WRITING.glob("*.md")}
        self.assertEqual(copies, ours, "run python underlight/skills/copy_cards.py")

    def test_the_skill_lists_every_card(self):
        text = (HERE / "picture-prompt/SKILL.md").read_text("utf-8")
        for path in WRITING.glob("*.md"):
            self.assertTrue(f"(models/{path.name})" in text, f"picture-prompt/SKILL.md has no line for the card {path.name}")


if __name__ == "__main__":
    unittest.main()
