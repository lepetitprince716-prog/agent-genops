"""The tests that go over a whole register (all texts, cards, letters, pages, layers) and take seconds. They are run here as well, so that a missing word or letter is seen before a commit and not twenty minutes after it."""
import os
import re
import subprocess
import sys
from pathlib import Path

ALL = {
    "underlight.fonts.test_fonts": [],
    "underlight.setup.test_layers": [],
    "underlight.skills.test_skills": [],
    "underlight.hub.test_hub": ["test_every_language_says_the_same_things", "test_no_word_is_written_twice", "test_every_trouble_and_repair_in_the_code_has_words"],
    "underlight.editor.test_hand": ["test_every_word_the_editor_says"],
    "underlight.editor.test_look": ["test_every_skin_has_every_colour", "test_the_style_sheets_use_only_names", "test_every_rule_names_something"],
    "underlight.desk.test_desk": ["test_every_word_the_page_asks_for_exists", "test_every_text_a_tool_of_the_page_says", "test_every_name_a_script_imports_is_there", "test_every_script_can_be_read", "test_no_part_dresses_what_another_one_lays", "test_every_card_lies_in_its_envelope"],
    "underlight.desk.test_themes": ["test_every_theme_and_every_question_has_its_words", "test_every_word_can_be_read_and_every_control_be_seen"],
    "underlight.cards.test_cards": ["test_every_card_has_a_name", "test_every_value_that_can_be_turned_has_a_name", "test_every_choice_tells_how_to_write_for_it", "test_no_two_cards_have_one_name", "test_every_setting_of_our_nodes"],
    "underlight.cards.test_wishes": ["test_every_card_knows_everyday_words"],
    "underlight.doctor.test_doctor": ["test_everything_the_doctor_can_say_has_words", "test_every_word_is_used", "test_the_messages_the_toolbox_knows"],
    "tests.test_two_halves": [],
}


def found(root: Path) -> list[tuple[str, int, str]]:
    import aiohttp  # noqa: F401 - what the desk itself needs, and a computer without the tools may lack
    import scipy  # noqa: F401

    words = [*ALL, *(part for names in ALL.values() for name in names for part in ("-k", name))]
    for module, names in ALL.items():
        if not names:
            words += ["-k", module.rsplit(".", 1)[1]]
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", *words], cwd=root, capture_output=True, encoding="utf-8", errors="replace", timeout=240, env={**os.environ, "PYTHONUTF8": "1"}, check=False)
    if not (ran := re.search(r"^Ran (\d+) tests", done.stderr, re.M)) or int(ran[1]) < sum(len(names) or 1 for names in ALL.values()):
        return [("tools/guards/scans/sweeps.py", 1, "a test that is named here has gone: " + done.stderr[-600:])]
    wrong = []
    for part in done.stderr.split("=" * 70)[1:]:
        head = re.search(r"(?:FAIL|ERROR): (\w+) \(([\w.]+)\)", part)
        said = [line for line in part.split("-" * 70)[1].splitlines() if line and not line.startswith(" ")] if head else []
        module = head[2].split(".test_")[0] + ".test_" + head[2].split(".test_")[1].split(".")[0] if head and ".test_" in head[2] else "tests"
        wrong.append((module.replace(".", "/") + ".py", 1, f"{head[1] if head else part[:80]}: {' '.join(said[1:4])[:400]}"))
    return wrong
