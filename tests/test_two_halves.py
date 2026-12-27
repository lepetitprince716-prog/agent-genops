"""The toolbox and Underlight Sketchiii are maintained apart: each is whole by itself, and neither loads a file of the other."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLBOX = ("comfyui", "prompt-qa", "hardware", "midjourney", "lab", "workflows")
DESK = ("underlight", "addons")
CODE = {".py", ".js", ".mjs", ".ts", ".rs", ".sh", ".ps1", ".bat", ".toml", ".json"}
SKIPPED = {"node_modules", "target", "__pycache__", "captured"}
# Run by hand to bring the toolbox's error patterns over. The desk never runs it.
SYNC = {"underlight/doctor/copy_known.py"}

SKILLS = {
    "agent-genops": ["agent-genops", "comfyui", "image-prompt", "image-qa", "lora-training", "model-picker"],
    "genops-comfyui": ["comfyui"],
    "underlight-sketchiii": ["picture-prompt", "train-a-style", "underlight"],
}
TOOLS = (
    "comfyui/skills/comfyui/scripts/comfy.py",
    "comfyui/workbench/build_workbench.py",
    "comfyui/workbench/dist/omni_ubisoft_workbench.ui.json",
    "comfyui/canvas-turbo/nodes.py",
    "comfyui/canvas-turbo/web/canvas_turbo.js",
    "prompt-qa/skills/image-prompt/scripts/prompt_lint.py",
    "prompt-qa/visual-2afc-eye/README.md",
    "hardware/skills/model-picker/scripts/pick.py",
    "midjourney/scripts/mj.ts",
    "lab/cwc/src/cwc/__init__.py",
    "lab/artfetch/Cargo.toml",
    "lab/rdbg/Cargo.toml",
    "lab/gpt-curator/gpt_curator/__init__.py",
    "lab/training/pretrain_gate.py",
    "lab/skills/lora-training/references/practice.md",
)


def code_of(folders):
    for folder in folders:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.suffix in CODE and path.is_file() and not SKIPPED & set(path.parts):
                yield path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8", errors="replace")


def named(page: Path) -> str:
    return re.search(r"^name: (\S+)$", page.read_text(encoding="utf-8"), re.M).group(1)


class TwoHalvesTests(unittest.TestCase):
    def test_the_toolbox_still_has_every_tool(self) -> None:
        self.assertEqual([path for path in TOOLS if not (ROOT / path).is_file()], [])

    def test_each_plugin_brings_its_own_skills_and_no_two_halves_share_a_name(self) -> None:
        plugins = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))["plugins"]
        brought = {}
        for plugin in plugins:
            root = ROOT / plugin["source"]
            manifest = json.loads((root / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], plugin["name"])
            folders = {(root / path).resolve() for path in ("skills", *manifest.get("skills", []))}
            brought[plugin["name"]] = sorted(named(page) for folder in folders for page in folder.glob("*/SKILL.md"))
        self.assertEqual(brought, SKILLS)
        self.assertEqual(set(SKILLS["underlight-sketchiii"]) & set(SKILLS["agent-genops"]), set())

    def test_the_toolbox_does_not_know_the_desk(self) -> None:
        self.assertEqual([path for path, text in code_of(TOOLBOX) if "underlight" in text.lower()], [])

    def test_the_desk_loads_nothing_from_the_toolbox(self) -> None:
        inside = re.compile(
            r"(?<![\w/.-])(?:\.\./)*(?:prompt-qa|hardware/(?:skills|tests)|lab/(?:cwc|skills|training|rdbg|artfetch|perf)"
            r"|comfyui/(?:skills|workbench|canvas-turbo|tests))\b"
            r"|[\"']comfyui[\"'] */ *[\"']skills[\"']"
        )
        found = [path for path, text in code_of(DESK) if inside.search(text) and path not in SYNC]
        self.assertEqual(found, [])

    def test_the_one_script_that_reads_across_still_does(self) -> None:
        for path in SYNC:
            self.assertRegex((ROOT / path).read_text(encoding="utf-8"), r'"comfyui" / "skills"')


if __name__ == "__main__":
    unittest.main()
