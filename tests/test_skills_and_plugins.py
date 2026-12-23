"""What an agent program loads: each skill under a name of its own, the desk first, nothing twice."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(
    path
    for path in ROOT.glob("*/**/skills/*/SKILL.md")
    if not {".git", "node_modules"} & set(path.parts)
)


def head(path: Path) -> dict[str, str]:
    top = path.read_text(encoding="utf-8").split("---\n")[1]
    pairs = (line.split(": ", 1) for line in top.splitlines() if ": " in line)
    return {name: json.loads(value) if value.startswith('"') else value for name, value in pairs}


def brought(plugin: dict) -> list[str]:
    """The names of the skills a plugin of the marketplace loads."""
    root = ROOT / plugin["source"]
    manifest = json.loads((root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    folders = {root / "skills", *(root / path for path in manifest.get("skills", []))}
    return sorted(head(page)["name"] for folder in folders for page in folder.glob("*/SKILL.md"))


class SkillTests(unittest.TestCase):
    def test_every_skill_has_a_name_of_its_own(self) -> None:
        self.assertGreaterEqual(len(SKILLS), 10)
        names = [head(path)["name"] for path in SKILLS]
        self.assertEqual(sorted(names), sorted(set(names)))
        self.assertEqual(names, [path.parent.name for path in SKILLS])

    def test_descriptions_fit_what_programs_read(self) -> None:
        for path in SKILLS:
            self.assertLessEqual(len(head(path)["description"]), 1024, path)

    def test_the_skills_people_could_mix_up_say_when_they_are_not_the_one(self) -> None:
        for path in SKILLS:
            name, told = (head(path)[key] for key in ("name", "description"))
            if name in {"underlight", "comfyui", "model-picker", "prompt-check", "image-qa", "agent-genops"}:
                self.assertRegex(told, r"\bNot (for|when|in)\b", name)

    def test_a_skill_named_in_a_description_exists(self) -> None:
        names = {head(path)["name"] for path in SKILLS}
        for path in SKILLS:
            for named in re.findall(r"\(([a-z][a-z-]+) skill\)", path.read_text(encoding="utf-8")):
                self.assertIn(named, names, path)


class PluginTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plugins = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))["plugins"]

    def test_the_desk_comes_first(self) -> None:
        self.assertEqual(self.plugins[0]["name"], "underlight-sketchiii")
        self.assertEqual(brought(self.plugins[0]), ["lora-training", "picture-prompt", "underlight"])

    def test_desk_and_toolbox_bring_no_skill_twice(self) -> None:
        desk, toolbox = (brought(plugin) for plugin in self.plugins[:2])
        self.assertEqual(set(desk) & set(toolbox), set())
        self.assertEqual(toolbox, ["agent-genops", "comfyui", "image-qa", "model-picker", "prompt-check"])

    def test_the_manifests_carry_the_names_of_the_marketplace(self) -> None:
        for plugin in self.plugins:
            manifest = json.loads((ROOT / plugin["source"] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], plugin["name"])
            self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
