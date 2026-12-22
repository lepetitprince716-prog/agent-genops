"""Which suites ``./check changed`` selects for one changed path.

Calls release_check.select_test_suites directly. Tools that moved into a module folder keep the
checks they had at the root: their own suite where they have one, the guard tests where they do not.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import release_check  # noqa: E402


class SuiteSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def selected(self, path: str) -> set[str]:
        suites = release_check.select_test_suites(self.root, [path])
        return {name for name, (run, _reason) in suites.items() if run}

    def test_a_tool_with_its_own_suite_runs_only_that_suite(self) -> None:
        for path, suite in (
            ("midjourney/scripts/mj.ts", "midjourney-tests"),
            ("lab/rdbg/Cargo.toml", "rdbg-tests"),
            ("lab/artfetch/src/decision.rs", "artfetch-tests"),
            ("comfyui/workbench/build_workbench.py", "workbench-tests"),
            ("comfyui/canvas-turbo/nodes.py", "canvas-turbo-tests"),
            ("underlight/hub/operations.py", "underlight-tests"),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.selected(path), {suite})

    def test_the_compiler_runs_its_own_suite_and_the_pack_that_uses_it(self) -> None:
        self.assertEqual(self.selected("underlight/canvas/cwc/__init__.py"), {"cwc-tests", "underlight-tests"})

    def test_a_tool_without_a_suite_runs_the_guard_tests(self) -> None:
        for path in (
            "lab/gpt-curator/gpt_curator/__init__.py",
            "lab/benchmarks/style-lora-speed-20261205/lora_muon.py",
            "prompt-qa/visual-2afc-eye/catalog.py",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.selected(path), {"guard-tests"})

    def test_the_comfyui_skill_runs_the_suites_that_read_it(self) -> None:
        self.assertEqual(
            self.selected("comfyui/skills/comfyui/scripts/comfy.py"),
            {"comfyui-tests", "prompt-qa-tests", "hardware-tests"},
        )

    def test_a_prompt_qa_skill_runs_only_its_module_suite(self) -> None:
        self.assertEqual(self.selected("prompt-qa/skills/image-qa/scripts/qa.py"), {"prompt-qa-tests"})

    def test_a_document_runs_only_the_link_check(self) -> None:
        self.assertEqual(self.selected("lab/README.md"), {"doc-links"})


if __name__ == "__main__":
    unittest.main()
