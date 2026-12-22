"""The ``doc-links`` step of ``./check changed``: files and headings that relative links name.

Calls release_check directly; test_check_changed.py covers the step from the command line.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import release_check  # noqa: E402


class HeadingSlugTests(unittest.TestCase):
    def test_slugs_follow_github(self) -> None:
        for heading, slug in (
            ("Install in Claude Code", "install-in-claude-code"),
            ("`check` & release: what's new?", "check--release-whats-new"),
            ("在 Claude Code 里安装", "在-claude-code-里安装"),
            ("万一泄露了？", "万一泄露了"),
            ("[Install](a.md#b) now", "install-now"),
            ("![logo](a.svg) Title", "title"),
            ("snake_case and _emphasis_", "snake_case-and-emphasis"),
            ("**Bold** <b>text</b>", "bold-text"),
            ("`--vary <name>`", "--vary-name"),
            ("Fast &amp; loose", "fast--loose"),
            ("1.2 GB", "12-gb"),
        ):
            with self.subTest(heading=heading):
                self.assertEqual(release_check.heading_slug(heading), slug)


class HeadingAnchorTests(unittest.TestCase):
    def test_repeated_headings_are_numbered(self) -> None:
        self.assertEqual(release_check.heading_anchors("# Run\n\n## Run\n\n### Run #\n"), {"run", "run-1", "run-2"})

    def test_code_blocks_hold_no_headings(self) -> None:
        text = "# Real\n\n```sh\n# not a heading\n```\n\n- item\n\n  ~~~~\n  # nor this\n  ~~~\n  # still code\n  ~~~~\n\n## After\n"
        self.assertEqual(release_check.heading_anchors(text), {"real", "after"})

    def test_a_line_that_only_starts_with_a_hash_is_not_a_heading(self) -> None:
        self.assertEqual(release_check.heading_anchors("#hashtag\n\n####### seven\n"), set())

    def test_underlined_and_quoted_headings_and_explicit_ids_count(self) -> None:
        text = 'Title\n=====\n\nPart\n----\n\n> ## Quoted\n\n<a id="here"></a> and <a class="x" name="there"></a>\n'
        self.assertEqual(release_check.heading_anchors(text), {"title", "part", "quoted", "here", "there"})


class RelativeLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "guide.md").write_text("# Guide\n\n## 安装\n", encoding="utf-8")
        (self.root / "script.py").write_text("pass\n", encoding="utf-8")

    def broken(self, text: str) -> list[str]:
        (self.root / "README.md").write_text(text, encoding="utf-8")
        return release_check.check_relative_links(self.root, ["README.md"])

    def test_links_that_resolve(self) -> None:
        for link in (
            "[a](docs/guide.md)", "[a](docs/guide.md#guide)", "[a](docs/guide.md#安装)",
            "[a](docs/guide.md#%E5%AE%89%E8%A3%85)", "[a](#here)", '<a href="docs/guide.md#guide">a</a>',
            "[a](docs/)", "[a](script.py#L1)", "[a](docs/guide.md?plain=1#L3)",
            "[a](https://example.com/x.md#gone)", '[a](docs/guide.md#guide "a title")',
        ):
            with self.subTest(link=link):
                self.assertEqual(self.broken(f"# Here\n\n{link}\n"), [])

    def test_a_missing_heading_is_named_with_its_file_and_target(self) -> None:
        for link, target in (
            ("[a](docs/guide.md#install)", "docs/guide.md#install"),
            ("[a](#gone)", "#gone"),
            ('<a href="docs/guide.md#install">a</a>', "docs/guide.md#install"),
        ):
            with self.subTest(link=link):
                self.assertEqual(self.broken(f"# Here\n\n{link}\n"), [f"README.md: no such heading -> {target}"])

    def test_a_missing_file_is_reported_once(self) -> None:
        self.assertEqual(self.broken("[a](docs/gone.md#x)\n"), ["README.md: broken relative link -> docs/gone.md"])

    def test_links_in_code_blocks_are_not_checked(self) -> None:
        self.assertEqual(self.broken("```md\n[a](docs/gone.md)\n```\n"), [])


if __name__ == "__main__":
    unittest.main()
