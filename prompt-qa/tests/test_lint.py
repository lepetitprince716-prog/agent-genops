# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "image-prompt" / "scripts"))

import prompt_lint  # noqa: E402


def lint(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = prompt_lint.main([*argv, "--json"])
    report = json.loads(out.getvalue())
    return code, report


def levels(report, level):
    return [f["text"] for f in report["findings"] if f["level"] == level]


class FamilyRuleTests(unittest.TestCase):
    def test_anima_rejects_quality_tags(self):
        code, report = lint("masterpiece, best quality, 1girl, long_hair, smile", "--model", "anima-turbo-v1.2.safetensors")
        self.assertEqual(code, 1)
        self.assertEqual(report["data"]["family"], "anima-turbo")
        self.assertTrue(any("masterpiece" in t for t in levels(report, "fail")))
        self.assertTrue(any("long hair" in t for t in levels(report, "warn")))
        self.assertTrue(any("eye colour" in t for t in levels(report, "warn")))

    def test_weights_are_plain_text_for_language_model_encoders(self):
        code, report = lint("(red scarf:1.3), a woman walking in the rain", "--model", "qwen_image_fp8_e4m3fn.safetensors")
        self.assertEqual(code, 1)
        fails = levels(report, "fail")
        self.assertEqual(len(fails), 1)
        self.assertIn("reach the model as text", fails[0])
        self.assertEqual(fails[0].count("(red scarf:1.3)"), 1)

    def test_weights_stay_quiet_where_comfyui_applies_them(self):
        code, report = lint("A woman in a (red scarf:1.2) waits at a bus stop at dusk, lamp light from the left.",
                            "--model", "flux1-dev-fp8.safetensors")
        self.assertEqual(code, 0)
        self.assertFalse(levels(report, "fail"))

    def test_bracketed_tag_names_need_backslashes(self):
        _, report = lint("artoria pendragon (fate), 1girl, solo, standing, sword", "--model",
                         "noobaiXLNAIXL_vPred10Version.safetensors")
        self.assertEqual(report["data"]["family"], "noobai-vpred")
        self.assertTrue(any("artoria pendragon \\(fate\\)" in t for t in levels(report, "warn")))
        _, report = lint("artoria pendragon \\(fate\\), 1girl, solo, standing, sword", "--model",
                         "noobaiXLNAIXL_vPred10Version.safetensors")
        self.assertFalse(any("backslashes" in t for t in levels(report, "warn")))

    def test_square_brackets_are_not_weights(self):
        _, report = lint("1girl, [blue sky], standing, field, wind, skirt", "--model", "sd_xl_base_1.0.safetensors")
        self.assertTrue(any("[blue sky]" in t for t in levels(report, "warn")))

    def test_count_tags_must_agree(self):
        code, report = lint("1girl, 2girls, solo, standing, park", "--model", "noobaiXLNAIXL_epsilonPred11Version.safetensors")
        self.assertEqual(code, 1)
        fails = " ".join(levels(report, "fail"))
        self.assertIn("different numbers of girls", fails)
        self.assertIn("solo", fails)

    def test_negative_prompt_at_cfg_one(self):
        _, report = lint("A man reads a newspaper on a bench under a plane tree, morning sun from the right.",
                         "--model", "z_image_turbo_bf16.safetensors", "--negative", "blurry")
        self.assertTrue(any("cfg 1" in t for t in levels(report, "warn")))
        _, report = lint("A man reads a book on a bench under a plane tree, morning sun from the right.",
                         "--model", "qwen_image_fp8_e4m3fn.safetensors", "--negative", "blurry")
        self.assertFalse(any("cfg 1" in t for t in levels(report, "warn")))

    def test_tag_list_for_a_sentence_family(self):
        _, report = lint("1girl, long_hair, smile, outdoors, sky, tree, standing", "--model", "z_image_turbo_bf16.safetensors")
        self.assertTrue(any("tag list" in t for t in levels(report, "warn")))

    def test_pony_wants_its_score_prefix(self):
        _, report = lint("1girl, solo, smile, beach, sunset", "--model", "ponyDiffusionV6XL_v6StartWithThisOne.safetensors")
        self.assertEqual(report["data"]["family"], "pony-v6")
        self.assertTrue(any("score_9" in t for t in levels(report, "warn")))

    def test_score_tags_outside_pony(self):
        _, report = lint("score_9, score_8_up, 1girl, smile, beach", "--model", "illustriousXL_v01.safetensors")
        self.assertTrue(any("Pony" in t for t in levels(report, "warn")))


class GeneralRuleTests(unittest.TestCase):
    def test_negation_and_look_words(self):
        _, report = lint("a woman with no hat, bokeh, lens flare, standing by the sea at dusk")
        warns = " ".join(levels(report, "warn"))
        self.assertIn("no hat", warns)
        self.assertIn("bokeh", warns)

    def test_clean_sentence_prompt_passes_and_prints_the_render_command(self):
        code, report = lint("A woman in a yellow raincoat waits at a bus stop at dusk, rain on the glass, "
                            "street lamp light from the left, 35mm film photo.",
                            "--model", "qwen_image_fp8_e4m3fn.safetensors", "--workflow", "my flow.json")
        self.assertEqual(code, 0)
        self.assertFalse(levels(report, "warn"))
        self.assertTrue(report["next"][0].endswith('--count 1'))
        self.assertIn('run "my flow.json"', report["next"][0])

    def test_unknown_family_is_a_usage_error(self):
        code, report = lint("a cat", "--family", "no-such-family")
        self.assertEqual(code, 2)
        self.assertIn("preset --list", report["next"][0])

    def test_unknown_family_next_is_only_the_command(self):
        code, report = lint("a cat", "--family", "no-such-family")
        self.assertTrue(report["next"][0].endswith("preset --list"))

    def test_unknown_model_name_still_checks_general_rules(self):
        code, report = lint("a cat with no tail sitting on a wall", "--model", "my_merge_v3.safetensors")
        self.assertIsNone(report["data"]["family"])
        self.assertTrue(any("no tail" in t for t in levels(report, "warn")))

    def test_the_lint_names_the_form_that_the_skills_table_is_keyed_by(self):
        skill = Path(prompt_lint.__file__).parents[1] / "SKILL.md"
        listed = set(re.findall(r"^\| form (\w+)", skill.read_text(encoding="utf-8"), re.M))
        known = {name: family["prompt"]["form"] for name, family in prompt_lint.presets.families().items()}
        self.assertEqual(listed, set(known.values()))
        for name, form in known.items():
            _, report = lint("a red scarf", "--family", name)
            self.assertTrue(any(line.startswith(f"family {name}: form {form};") for line in levels(report, "info")), name)


if __name__ == "__main__":
    unittest.main()
