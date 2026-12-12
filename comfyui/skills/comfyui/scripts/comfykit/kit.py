# SPDX-License-Identifier: Apache-2.0
"""Where the other skills of the kit sit on disk."""

from __future__ import annotations

from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]


def sibling(name: str, module: str) -> Path | None:
    """Another skill, if installed: next to this one in the kit, or in its module folder of the repository."""
    for skill in (SKILL.parent / name, SKILL.parents[2] / module / "skills" / name):
        if (skill / "SKILL.md").is_file():
            return skill
    return None
