import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from PIL import Image

from underlight.addons import trying
from underlight.cards import loadable
from underlight.hub import requests, sheets

HERE = Path(__file__).parents[1]
WORKSHOP = HERE.parents[1] / "midjourney" / "scripts" / "mj.ts"
CAPTURED = json.loads((HERE / "tests" / "mj_lint.json").read_text(encoding="utf-8"))
"""What `mj lint --json` said about each prompt. The live comparison below runs wherever Bun is."""


def as_the_workshop_says(prompt):
    from underlight.addons.midjourney import rules

    wrong, remarks = rules.workshop(prompt)
    lower = re.sub(r"--version\b", "--v", prompt.lower())
    said = {
        "speed": "prompt requires exactly one of --relax or --fast: {lower}", "turbo": "--turbo is not allowed: {lower}", "no_weights": 'multi-prompt "::" is unsupported on {model}', "not_with": "{parameter} is unsupported on {model}",
        "empty_praise": "Replace quality tag with a visible detail: {word}", "ambiguous": "Possible moderation ambiguity: {word} → {other}", "no_splits": "--no can split words and negate clothing separately", "weird_faces": "--w above 100 may distort faces",
    }
    error = said[wrong.code].format(lower=lower, **wrong.facts) if wrong else ""
    if wrong and wrong.facts.get("model") in ("Niji 8", "Niji 7 and earlier") and wrong.facts.get("parameter") != "--stop":
        error += f": {lower}"
    return {"error": error, "warnings": [said[one.code].format(**one.facts) for one in remarks]}


class Rules(trying.Desk):
    addon = "midjourney"

    def test_both_checks_say_the_same_about_the_same_prompts(self):
        self.assertGreater(len(CAPTURED), 200)
        for told in CAPTURED:
            self.assertEqual(as_the_workshop_says(told["prompt"]), {name: told[name] for name in ("error", "warnings")}, told["prompt"])

    @unittest.skipUnless(shutil.which("bun") and WORKSHOP.is_file(), "Bun is not here")
    def test_what_was_captured_is_what_the_workshop_says_today(self):
        for told in CAPTURED[::9]:
            said = json.loads(subprocess.run(["bun", str(WORKSHOP), "lint", told["prompt"], "--json"], capture_output=True, encoding="utf-8").stdout)
            self.assertEqual({name: said[name] for name in ("status", "error", "warnings")}, {name: told[name] for name in ("status", "error", "warnings")})

    def found(self, prompt):
        from underlight.addons.midjourney import rules

        return {one.code: one for one in rules.check(prompt)}

    def test_what_does_not_exist_or_cannot_be_is_named_and_can_be_mended(self):
        mended = {
            "fog --q 2 --v 9": ("not_with", "fog --v 9"),
            "fog --quality=2 --v 9 --ar 3:2": ("not_with", "fog --v 9 --ar 3:2"),
            "fog --turbo --v 9": ("not_with", "fog --v 9"),
            "fog --cinematic --ar 3:2": ("unknown", "fog --ar 3:2"),
            "fog —ar 3:2": ("long_dash", "fog --ar 3:2"),
            "fog --ar 3:2 over a lake": ("words_behind", "fog over a lake --ar 3:2"),
            "fog --fast --relax": ("two_speeds", "fog --relax"),
            "a door knob --v 9": ("ambiguous", "a door fader --v 9"),
        }
        for prompt, (code, better) in mended.items():
            with self.subTest(prompt):
                self.assertEqual(self.found(prompt)[code].better, better)
                self.assertNotIn(code, self.found(better))
        for prompt, code in {"fog --ar 1.5:1": "bad_shape", "fog --ar wide": "bad_shape", "fog --s 2000": "out_of_reach", "fog --c": "no_value"}.items():
            self.assertIn(code, self.found(prompt), prompt)
        for fine in ("fog over a lake --ar 3:2 --s 250 --v 9", "fog --no fruit, apple, pear --v 9", "fog --niji 8 --raw --hd", "fog --v 7 --turbo", "fog::2 --v 6.1", "a well-known pier, 1920-style --v 9", "fog --sref 123 456 --sw 150 --p abc def --v 9", "fog"):
            self.assertEqual(self.found(fine), {}, fine)


class OnTheDesk(trying.Desk):
    addon = "midjourney"

    def lay(self, door="page", **more):
        return self.do("make", door, **{"card": "midjourney", "idea": "a lighthouse keeper", "prompt": "A lighthouse keeper polishes the lamp", "written_by": "Claude", **more})

    def picture(self, name="from there.png", size=(1456, 816)):
        path = self.root / "input" / "underlight" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", size, (90, 120, 130)).save(path)
        return f"underlight/{name}"

    def test_the_rulers_stand_in_the_prompt_and_the_prompt_moves_the_rulers(self):
        laid = self.lay(settings={"shape": "tall", "stylize": 250})
        self.assertEqual(self.top(laid["sheet"]).prompt, "A lighthouse keeper polishes the lamp --ar 2:3 --s 250 --v 9")
        laid = self.lay(prompt="A keeper, storm --no text, logo --niji 8 --c 12 --style raw --ar 16:9 --sref 77")
        its = self.top(laid["sheet"])
        self.assertEqual((its.choice, its.settings["chaos"], its.settings["raw"], its.settings["ar"]), ("niji8", 12, True, "16:9"))
        self.assertEqual(its.prompt, "A keeper, storm --ar 16:9 --c 12 --raw --niji 8 --no text, logo --sref 77")

    def test_what_the_person_holds_stands_against_the_words_of_an_ai(self):
        laid = self.do("draw", idea="a lighthouse keeper", card="midjourney", settings={"stylize": 40})
        self.lay("chat", sheet=laid["sheet"], prompt="A keeper --s 900 --c 5", idea="")
        its = self.top(laid["sheet"])
        self.assertEqual((its.id, its.settings["stylize"], its.settings["chaos"]), ("v1", 40, 5))
        self.assertIn("--s 40", its.prompt)

    def test_the_page_reads_while_somebody_writes(self):
        told = self.do("midjourney_reads", prompt="fog --q 2 --s 300", settings={"stylize": 100})
        self.assertEqual((told["prompt"], told["settings"]["stylize"]), ("fog --ar 3:2 --s 300 --v 9 --q 2", 300))
        self.assertEqual([(one["say"], one["better"]) for one in told["found"]], [("--q does not go with V9.", "fog --ar 3:2 --s 300 --v 9")])
        self.assertEqual(self.do("midjourney_reads", prompt="fog --s 300", settings={"stylize": 120}, held=["stylize"])["prompt"], "fog --ar 3:2 --s 120 --v 9")

    def test_an_ai_lays_it_out_and_hears_when_the_picture_is_there(self):
        laid = self.lay("chat", prompt="A keeper --turbo")
        self.assertIn("--turbo does not go with V9.", laid["look_at"])
        self.assertIn("allows no program", laid["whose_turn"])
        self.assertEqual(requests.waiting(), [])
        waiting = self.do("wait", "chat", id=laid["sheet"])
        self.assertEqual((waiting["state"], "whose_turn" in waiting), ("yours", True))
        self.do("midjourney_take_in", sheet=laid["sheet"], version=laid["version"], file=self.picture())
        self.assertEqual(self.do("wait", "chat", id=laid["sheet"])["state"], "done")
        self.assertEqual(self.do("look", "chat", sheet=laid["sheet"])["settings"].count("copied_at"), 0)
        for name in ("midjourney_take_in", "midjourney_copied", "midjourney_reads"):
            self.assertEqual(self.trouble(name, "chat")["code"], "unknown_operation")

    def test_it_waits_as_long_as_it_takes_and_knows_when_the_prompt_left(self):
        laid = self.lay()
        self.do("midjourney_copied", sheet=laid["sheet"], version=laid["version"])
        its = self.top(laid["sheet"])
        self.assertEqual((its.state, its.trouble), ("yours", None))
        self.assertRegex(its.settings["copied_at"], r"^\d{4}-\d\d-\d\dT")
        self.lay("chat", sheet=laid["sheet"], prompt="Another keeper")
        self.assertNotIn("copied_at", self.top(laid["sheet"]).settings)

    def test_the_picture_lands_where_it_was_meant_and_goes_on_from_there(self):
        laid = self.lay()
        done = self.do("midjourney_take_in", sheet=laid["sheet"], version=laid["version"], file=self.picture())
        self.assertEqual(done, {"sheet": laid["sheet"], "version": laid["version"], "size": "1456x816"})
        second = self.do("midjourney_take_in", sheet=laid["sheet"], version=laid["version"], file=self.picture("two.png"))
        paper = sheets.read(self.call(), laid["sheet"])
        self.assertEqual([(its.id, its.state, its.prompt) for its in paper.versions], [("v1", "done", paper.versions[0].prompt), ("v2", "done", paper.versions[0].prompt)])
        self.assertEqual(paper.now, second["version"])
        self.assertTrue(all((self.root / "output" / its.picture).is_file() for its in paper.versions))
        self.assertEqual(loadable(self.call(), laid["sheet"], "v2"), f"underlight/{laid['sheet']}-v2.png [output]")
        self.do("switch_addon", addon="midjourney", on=False)
        self.assertEqual(self.do("look", "chat", sheet=laid["sheet"])["you_see"], "v2")
        self.do("open_page", sheet=laid["sheet"])

    def test_an_ai_that_was_given_the_file_puts_it_where_it_is_awaited(self):
        laid = self.lay("chat")
        file = str(self.root / "input" / self.picture())
        done = self.do("bring_picture", "shell", file=file, sheet=laid["sheet"])
        self.assertEqual((done["sheet"], done["version"], self.top(laid["sheet"]).state), (laid["sheet"], laid["version"], "done"))
        own = self.do("bring_picture", "shell", file=file)["sheet"]
        self.assertNotEqual(own, laid["sheet"])
        self.assertEqual(self.trouble("bring_picture", "shell", file=file, sheet=own)["code"], "waits_for_no_picture")

    def test_an_idea_alone_brings_back_how_to_write_it(self):
        for door in ("chat", "shell"):
            told = self.do("make", door, card="midjourney", idea="一只白鹭")
            self.assertEqual(told["drawn"], False)
            self.assertIn("Midjourney V9", told["writing"])

    def test_only_pictures_from_the_input_folder_and_only_on_its_own_sheets(self):
        laid = self.lay()
        (self.root / "secret.png").write_bytes(b"x")
        for file in ("../secret.png", "nothing.png"):
            self.assertEqual(self.trouble("midjourney_take_in", sheet=laid["sheet"], version=laid["version"], file=file)["code"], "not_a_picture")
        other = sheets.add(self.call(), laid["sheet"], card="", choice="", state="done")
        self.assertEqual(self.trouble("midjourney_take_in", sheet=laid["sheet"], version=other.id, file=self.picture())["code"], "midjourney_not_its_sheet")

    def test_a_sentence_in_chinese_goes_to_the_persons_ai_first(self):
        told = self.trouble("draw", card="midjourney", idea="守塔人擦着灯")
        self.assertEqual((told["code"], told["repairs"][0]["do"]), ("words_need_ai", "write_letter"))
        self.assertIn("Midjourney V9", self.do("write_letter", **told["repairs"][0]["with"])["letter"])

    def test_nothing_in_here_speaks_to_midjourney(self):
        for path in HERE.rglob("*.py"):
            if "tests" not in path.parts:
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"import (urllib|http|socket|requests|aiohttp|subprocess|webbrowser)")
        page = (HERE / "page" / "page.js").read_text(encoding="utf-8")
        self.assertNotRegex(page, r"fetch\(\s*['`\"]https?:|XMLHttpRequest|EventSource")

    def test_its_texts(self):
        trying.check_words(self, HERE)


if __name__ == "__main__":
    unittest.main()
