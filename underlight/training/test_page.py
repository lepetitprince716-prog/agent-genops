import importlib.util
import json
import os
import re
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from PIL import Image

from underlight.hub import requests, tasks, texts
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.training import card, checking, choosing, comparison_sheet, connecting, describing, keeping, measured, on_the_page, running, standing, state, trying, tuning, ways
from underlight.training.practice import painting
from underlight.training.test_training import Home, drawing
from underlight.training.trainers import about

HERE = Path(__file__).parent
SHEETS = HERE.parent / "desk" / "page" / "training"


class Page(Home):
    def setUp(self):
        super().setUp()
        self.page = Call("en", "page", self.call.places, None)
        self.chat = Call("en", "chat", self.call.places, None)
        there = mock.patch.object(card, "memory", lambda: card.Memory(16384, 15000))
        there.start()
        self.addCleanup(there.stop)

    def dropped(self, *images: Image.Image, batch="ab12") -> state.Training:
        folder = state.home(self.page) / choosing.INCOMING / batch
        folder.mkdir(parents=True)
        for number, image in enumerate(images, 1):
            image.save(folder / f"{number}.png")
        begun = on_the_page.train_dropped(self.page, batch, "Dots").result
        self.assertEqual(tasks.wait(begun["task"], 60).state, "done")
        return state.read(self.page, begun["training"])

    def shown(self, job, call=None):
        return on_the_page.open_training(call or self.page, job.id).result

    def test_a_dropped_copy_is_pointed_out_and_stays_in_until_it_is_taken_out(self):
        job = self.dropped(drawing(1), drawing(2), drawing(1))
        told = self.shown(job)
        self.assertEqual([(d["number"], d["code"], d["like"]) for d in told["doubts"] if d["like"]], [(3, "copy", 1)])
        self.assertEqual((told["kept"], told["stage"]), (3, "check"))
        checking.train_check(self.page, job.id, leave_out=[3])
        self.assertEqual(self.shown(job)["kept"], 2)
        checking.train_check(self.page, job.id, keep=[3], done=True)
        self.assertEqual((self.shown(job)["kept"], self.shown(job)["stage"]), (3, "describe"))
        self.assertFalse(list((state.home(self.page) / choosing.INCOMING).rglob("*.png")))

    def test_what_was_taken_in_before_a_stop_is_kept(self):
        """A picture that no list names would be written over by the next one that comes in."""
        folder = state.home(self.page) / choosing.INCOMING / "cd34"
        folder.mkdir(parents=True)
        for number in (1, 2, 3):
            drawing(number).save(folder / f"{number}.png")
        at = tasks.Progress.at

        def stops(progress, done, *rest, **facts):
            if done == 2:
                raise tasks.Stopped
            return at(progress, done, *rest, **facts)

        with mock.patch.object(tasks.Progress, "at", stops):
            begun = on_the_page.train_dropped(self.page, "cd34", "Dots").result
            tasks.wait(begun["task"], 60)
        job = state.read(self.page, begun["training"])
        lying = {path.name for path in (state.home(self.page) / job.id / "pictures").iterdir()}
        self.assertEqual({picture.file for picture in job.pictures}, lying)
        self.assertEqual(len(lying), 2)
        self.assertEqual([path.name for path in folder.iterdir()], ["3.png"])

    def test_the_training_page_loads_nothing_that_needs_the_desk(self):
        needed, seen = [SHEETS / "school.js"], set()
        while needed:
            script = needed.pop()
            if script not in seen:
                seen.add(script)
                needed += [(script.parent / name).resolve() for name in re.findall(r"^import .*?'(\.[^']+)'", script.read_text(encoding="utf-8"), re.M)]
        self.assertEqual({script.name for script in seen if script.parent.name != SHEETS.name}, {"dom.js", "server.js", "ruler.js", "places.js", "pencil.js"})

    def test_a_download_that_failed_is_told_on_the_training_that_waits_for_it(self):
        job = self.dropped(drawing(1), drawing(2))

        def fail(progress):
            raise Trouble("training_download_failed", file="sd-scripts.zip", address="https://example.org/x.zip", folder="D:/there")

        for kind, facts in (("training_trainer", {"name": next(name for name, told in about.everyone().items() if job.recipe["base"] in told.bases)}), ("download", {"models": ["other", job.recipe["bundle"]]})):
            tasks.wait(tasks.start(self.page, kind, fail, **facts).id, 10)
            told = self.shown(job)["trouble"]
            self.assertIn("https://example.org/x.zip", told["say"])
            tasks.wait(tasks.start(self.page, kind, lambda progress: None, **facts).id, 10)
            self.assertIsNone(self.shown(job)["trouble"], "a later try that went well ends it")
        tasks.wait(tasks.start(self.page, "training_trainer", fail, name="another").id, 10)
        self.assertIsNone(self.shown(job)["trouble"])

    def test_only_what_the_page_handed_over_is_taken(self):
        with self.assertRaises(Trouble):
            on_the_page.train_dropped(self.page, "../../pictures", "x")

    def test_a_record_that_cannot_be_read_is_named_and_the_others_stay(self):
        job = self.job()
        record = state.folder(self.page, job.id) / "job.json"
        newer = json.loads(record.read_text("utf-8"))
        newer["of_a_later_version"] = newer["pictures"][0]["of_a_later_version"] = 1
        record.write_text(json.dumps(newer), encoding="utf-8")
        spoilt = {"cut": '{"id": "cu', "sort": json.dumps({**newer, "pictures": "none"}), "short": "{}"}
        for name, text in spoilt.items():
            (state.home(self.page) / name).mkdir()
            (state.home(self.page) / name / "job.json").write_text(text, encoding="utf-8")
        self.assertEqual([one.id for one in state.recent(self.page)], [job.id])
        for blank in (False, True):
            told = on_the_page.open_training(self.page, blank=blank).result
            self.assertEqual((told["trouble"]["code"], [one["id"] for one in told["others"]]), ("training_damaged", [job.id]))
        with self.assertRaises(Trouble) as said:
            state.read(self.page, "cut")
        self.assertEqual(said.exception.code, "training_damaged")
        self.assertEqual({name: (state.home(self.page) / name / "job.json").read_text("utf-8") for name in spoilt}, spoilt)

    def test_nothing_new_is_told_in_one_word(self):
        job = self.job()
        mark = self.shown(job)["mark"]
        self.assertEqual(on_the_page.open_training(self.page, job.id, known=mark).result, {"same": True})
        checking.train_check(self.page, job.id, leave_out=[1])
        self.assertNotIn("same", on_the_page.open_training(self.page, job.id, known=mark).result)

    def test_the_ai_sees_nothing_before_the_person_was_asked(self):
        job = self.dropped(drawing(1), drawing(2))
        checking.train_check(self.page, job.id, done=True)
        self.assertEqual(describing._asks(self.chat, job.id), {"name": "Dots", "count": 2})
        self.assertNotIn("pictures", describing.train_words(self.chat, job.id).result)
        on_the_page.train_let_see(self.page, job.id, False)
        self.assertIsNone(describing._asks(self.chat, job.id))
        self.assertNotIn("pictures", describing.train_words(self.chat, job.id).result)
        on_the_page.train_let_see(self.page, job.id, True)
        self.assertEqual(len(describing.train_words(self.chat, job.id).result["pictures"]), 2)

    def test_a_correction_in_the_persons_language_waits_for_their_ai(self):
        job = self.job()
        before = job.picture(2).words
        on_the_page.change_words(self.page, job.id, 2, "船是红色的")
        waiting = state.read(self.page, job.id).picture(2)
        self.assertEqual((waiting.wish, waiting.words), ("船是红色的", before))
        told = describing.train_words(self.chat, job.id).result
        self.assertEqual(told["to_correct"], [{"number": 2, "the_person_says": "船是红色的", "it_was": before}])
        describing.train_words(self.chat, job.id, write={"2": "no humans, red boat, sea, day"}, means={"2": "红色的船", "shared": "粗墨线"}, shared="thick ink lines", written_by="An AI")
        after = state.read(self.page, job.id).picture(2)
        self.assertEqual((self.shown(job)["shared"], self.shown(job)["shared_means"]), ("thick ink lines", "粗墨线"))
        self.assertEqual((after.wish, after.words, after.means), ("", "no humans, red boat, sea, day", "红色的船"))

    def test_an_ai_that_may_not_see_the_pictures_can_still_put_corrections_into_english(self):
        job = self.job()
        on_the_page.train_let_see(self.page, job.id, False)
        on_the_page.change_words(self.page, job.id, 2, "船是红色的")
        told = describing.train_words(self.chat, job.id)
        self.assertNotIn("pictures", told.result)
        self.assertEqual((told.next.do, told.next.given["write"]), ("train_words", {"2": "..."}))

    def test_a_name_counts_at_once_and_an_empty_one_does_not(self):
        job = self.job()
        self.assertEqual(on_the_page.train_call(self.page, job.id, " My \n dots ").result, {"name": "My dots"})
        self.assertEqual(on_the_page.train_call(self.page, job.id, "  ").result, {"name": "My dots"})
        self.assertEqual(state.read(self.page, job.id).name, "My dots")

    def test_the_question_about_the_pictures_can_be_told_in_another_language(self):
        folder = self.base / "mine"
        folder.mkdir()
        drawing(1).save(folder / "1.png")
        asked = requests.file(self.chat, "train_pictures", {"folder": str(folder)}, choosing._asks(self.chat, str(folder), "Dots"))
        self.addCleanup(requests.answer, asked.id, False, self.fail)
        self.assertIn(texts.say("ja", "training.seeing.yes"), asked.told(replace(self.page, language="ja"))["question"])

    def test_copies_nobody_came_back_for_go_and_todays_stay(self):
        incoming = self.base / "incoming"
        for batch in ("old", "new"):
            (incoming / batch).mkdir(parents=True)
            (incoming / batch / "a.png").write_bytes(b"")
        os.utime(incoming / "old", (1, 1))
        choosing.clear_away(incoming)
        self.assertEqual([path.name for path in incoming.iterdir()], ["new"])

    def test_a_rehearsal_has_a_describer_that_needs_nothing(self):
        job = self.dropped(drawing(1), drawing(2))
        checking.train_check(self.page, job.id, done=True)
        with mock.patch.dict(os.environ, {"UNDERLIGHT_PRACTICE": "1"}):
            describing.train_words(self.chat, job.id, describer=True)
        self.assertTrue(all("rehearsal" in p.words for p in state.read(self.page, job.id).pictures))

    def test_english_from_the_person_is_what_the_model_reads(self):
        job = self.job()
        on_the_page.change_words(self.page, job.id, 1, "Red_boat, sea")
        told = self.shown(job)["pictures"][0]
        self.assertEqual((told["words"], told["by"]), ("red boat, sea", "person"))
        self.assertTrue(told["notes"])

    def test_another_attempt_keeps_pictures_and_words_and_leaves_the_first_alone(self):
        job = self.finished()
        for change in (lambda: on_the_page.change_words(self.page, job.id, 1, "a boat"), lambda: checking.train_check(self.page, job.id, leave_out=[1]), lambda: tuning.train_recipe(self.page, job.id, {"looks": 20})):
            with self.assertRaises(Trouble) as raised:
                change()
            self.assertEqual(raised.exception.repairs[0].do, "train_again")
        again = on_the_page.train_again(self.chat, job.id)
        made = state.read(self.page, again.result["training"])
        self.assertEqual((made.name, made.stage, made.run), ("Ink: dots? 2", "check", None))
        self.assertEqual(again.result["pictures"], len(job.pictures))
        third = on_the_page.train_again(self.chat, made.id).result
        self.assertEqual(third["name"], "Ink: dots? 3", "numbers do not pile up")
        self.assertEqual([p.words for p in made.pictures], [p.words for p in job.pictures])
        self.assertTrue(all((state.folder(self.page, made.id) / "pictures" / p.file).is_file() for p in made.pictures))
        self.assertEqual(state.read(self.page, job.id).run.state, "done")

    def test_after_words_that_did_not_teach_the_next_attempt_asks_who_writes(self):
        job = self.finished()
        columns = ({"id": "without", "version": "", "strength": 0}, {"id": "v1", "version": "v1", "strength": 1})
        by = [replace(p, written_by="describer" if p.number > 1 else "person") for p in job.pictures]
        recipe = {**job.recipe, "pictures": {**job.recipe["pictures"], "enough": 1}}
        for liked, blank in (([], len(by) - 1), (["v1"], 0)):
            state.save(state.folder(self.call, job.id), replace(job, recipe=recipe, pictures=tuple(by), may_be_seen=False, comparison=state.Comparison(columns, ({"id": "face", "label": ""},), {}, {"face": liked})))
            made = state.read(self.page, on_the_page.train_again(self.chat, job.id).result["training"])
            self.assertEqual((sum(not p.words for p in made.pictures), made.may_be_seen), (blank, None if blank else False))

    def test_a_setting_can_be_changed_within_what_was_tried_and_given_back(self):
        job = self.job(10)
        told = tuning.train_recipe(self.page, job.id, {"looks": 10, "resolution": 700}).result
        rows = {row["name"]: row for row in told["rows"]}
        self.assertEqual((rows["looks"]["value"], rows["looks"]["shipped"], rows["resolution"]["value"], told["steps"]), (10, 24, 704, 100))
        tuning.train_recipe(self.page, job.id, {"looks": 24})
        for wrong in ({"looks": 4000}, {"optimizer": "SGD"}, {"learning_rate": "fast"}, {"learning_rate": float("nan")}):
            with self.assertRaises(Trouble):
                tuning.train_recipe(self.page, job.id, wrong)
        self.assertEqual({r["name"]: r["value"] for r in tuning.train_recipe(self.page, job.id).result["rows"]}["looks"], 24)

    def test_a_trainer_the_person_has_is_taken_with_its_folder_and_given_back(self):
        job, mine = self.job(), self.base / "mine"
        for file in ("anima_train_network.py", "train_network.py", "library/train_util.py", "networks/lora.py", "venv/Scripts/python.exe", "venv/bin/python"):
            (mine / file).parent.mkdir(parents=True, exist_ok=True)
            (mine / file).write_text("")
        told = tuning.train_recipe(self.chat, job.id, folder=str(mine)).result
        self.assertEqual((told["folder"], told["chosen"]), (str(mine), True))
        way = ways.chosen(self.chat, state.read(self.chat, job.id))
        self.assertEqual((way.copy.folder, way.tested, way.seconds, way.bytes), (mine, "read", 0, 0), "nobody trained with this version")
        (mine / "README.md").write_text("Version 0.13.1")
        self.assertEqual(ways.chosen(self.chat, state.read(self.chat, job.id)).tested, "whole")
        self.assertIn(str(mine), [way["folder"] for way in ways.train_ways(self.chat, job.id).result["ways"]], "it is remembered")
        mine.rename(self.base / "gone")
        with self.assertRaises(Trouble) as raised:
            ways.chosen(self.chat, state.read(self.chat, job.id))
        self.assertEqual(raised.exception.code, "training_trainer_gone")
        self.assertFalse(tuning.train_recipe(self.chat, job.id, trainer="auto").result["chosen"])
        (self.base / "gone").rename(mine)
        for given, folder in (("SD-Scripts", str(mine)), ("SD-Scripts", "")):
            self.assertEqual(tuning.train_recipe(self.chat, job.id, trainer=given, folder=folder).result["trainer"], "sd-scripts")
        with self.assertRaises(Trouble):
            tuning.train_recipe(self.chat, job.id, trainer="nobody")

    def test_a_value_the_trainer_has_no_name_for_is_told_wherever_it_is_set(self):
        job = self.job()
        self.assertEqual(tuning.train_recipe(self.chat, job.id, trainer="sd-scripts").result["goes_without"], "")
        told = tuning.train_recipe(self.chat, job.id, {"optimizer": "came", "average": 0.99}).result
        for part in ("sd-scripts 0.13.1", "optimizer = came", "average = 0.99"):
            self.assertIn(part, told["goes_without"])
        rows = {row["name"]: row["why"] for row in told["rows"]}
        self.assertIn("optimizer = came", rows["optimizer"])
        self.assertNotIn("sd-scripts", rows["rank"])
        self.assertIn(told["goes_without"], [way["goes_without"] for way in ways.train_ways(self.chat, job.id).result["ways"]])
        with mock.patch.dict(os.environ, {"UNDERLIGHT_PRACTICE": "1"}), mock.patch.object(running, "launch"), mock.patch.object(running, "until", lambda place, ready, seconds: state.load(place)):
            self.assertIn("optimizer = came", running.train_run(self.chat, job.id).result["say"])

    def test_the_sentence_over_the_rulers_counts_what_the_trainer_will_do(self):
        job = self.job(47)
        said = lambda **more: tuning.train_recipe(self.page, job.id, more).result["sum"]
        self.assertEqual(said(looks=24, save_after_looks=4), self.page.say("training.sum", pictures=47, looks=24, apart=4, steps=1128, save_every=188))
        self.assertEqual(said(looks=18), self.page.say("training.sum", pictures=47, looks=18, apart=4.5, steps=848, save_every=212) + self.page.say("training.sum.rounded"))
        self.assertTrue(said(looks=200).endswith(self.page.say("training.sum.most", most=4000)))

    def test_the_seven_rulers_carry_the_word_of_the_trainer(self):
        rows = [row for row in tuning.train_recipe(self.page, self.job().id).result["rows"] if row["ruler"]]
        self.assertEqual({row["name"]: row["called"] for row in rows}, {
            "looks": "max_train_epochs", "save_after_looks": "save_every_n_epochs", "resolution": "resolution", "batch": "batch_size", "rank": "network_dim", "alpha": "network_alpha", "learning_rate": "learning_rate"})
        again = tuning.train_recipe(self.page, self.job().id, {row["called"]: row["value"] for row in rows}).result["rows"]
        self.assertEqual({row["name"]: row["value"] for row in again if row["ruler"]}, {row["name"]: row["value"] for row in rows})

    def test_whoever_counts_in_steps_gets_exactly_so_many(self):
        for pictures in (40, 47):
            for name, gap in (("steps", {}), ("max_train_steps", {}), ("steps", {"save_every": 250})):
                told = tuning.train_recipe(self.page, self.job(pictures).id, {name: 1500, **gap}).result
                self.assertEqual((told["steps"], 1500 % told["save_every"]), (1500, 0), (pictures, name))
                self.assertEqual(told["save_every"], gap.get("save_every", told["save_every"]))
                self.assertEqual("1500".join(told["sum_around_steps"]), told["sum"])
        job = self.job(40)
        tuning.train_recipe(self.page, job.id, {"steps": 1500, "batch": 2})
        rows = {row["name"]: row for row in tuning.train_recipe(self.page, job.id).result["rows"]}
        self.assertEqual((rows["steps"]["value"], rows["looks"]["value"], rows["batch"]["value"]), (1500, 75, 2))
        rows = {row["name"]: row for row in tuning.train_recipe(self.page, job.id, {"steps": None, "batch": None}).result["rows"]}
        self.assertEqual((rows["steps"]["value"], rows["looks"]["value"], rows["save_after_looks"]["value"]), (960, 24, 4))
        for wrong in ({"steps": 0.5}, {"steps": 90000}, {"steps": "many"}, {"save_every": -3}):
            with self.assertRaises(Trouble) as raised:
                tuning.train_recipe(self.page, job.id, wrong)
            self.assertEqual(raised.exception.code, "training_setting_range", wrong)

    def test_yellow_is_what_the_person_turned(self):
        job = self.job(40)
        yellow = lambda call, **change: {row["name"] for row in tuning.train_recipe(call, job.id, change).result["rows"] if row["yours"]}
        self.assertEqual(yellow(self.page, rank=16), {"rank"}, "alpha only goes with it")
        self.assertEqual(yellow(self.page, steps=1500), {"rank", "steps"})
        self.assertEqual(yellow(self.page, looks=20), {"rank", "looks"})
        self.assertEqual(yellow(self.chat, rank=8), {"looks"}, "an AI has set it anew")
        self.assertEqual(yellow(self.page, looks=None), set())

    def test_only_what_the_trainer_takes_for_this_model_is_offered(self):
        told = tuning.train_recipe(self.page, self.job().id).result
        self.assertLessEqual({"min_snr", "noise_offset"}, set(told["not_here"]))
        self.assertFalse(set(told["not_here"]) & set(told["more"]))
        self.assertIn("leave_out_words", told["more"])
        rows = {row["name"]: row for row in told["rows"]}
        self.assertNotIn("dora", rows["network"]["choices"])
        self.assertNotIn("came", rows["optimizer"]["choices"])

    def test_a_settings_file_is_handed_over_on_the_page(self):
        job = self.job(40)
        mine = """network_module = "networks.lora_anima"\nnetwork_dim = 16\nnetwork_alpha = 8\nmax_train_steps = 1500\nsave_every_n_steps = 250\ntrain_batch_size = 2\nresolution = "512,768"\nclip_skip = 2\nkeep_tokens = 1\ndataset_config = "D:/x/list.toml"\n"""
        told = on_the_page.train_like(self.page, job.id, {"mine.toml": mine}).result
        rows = {row["name"]: row for row in told["rows"]}
        self.assertEqual((told["steps"], told["save_every"], rows["rank"]["value"], rows["alpha"]["value"], rows["rank"]["yours"]), (1500, 250, 16, 8, True))
        said = "\n".join(told["said"])
        for words in ("mine.toml", "clip_skip, keep_tokens", "list.toml", "resolution 512, 768 → 640"):
            self.assertIn(words, said)
        self.assertFalse([path for path in state.home(self.page).iterdir() if path.name.startswith("like-")])
        listed = "[[datasets]]\nbatch_size = 4\n[[datasets.subsets]]\nimage_dir = 'D:/x'\nnum_repeats = 1\n"
        both = on_the_page.train_like(self.page, job.id, {"list.toml": listed, "mine.toml": mine}).result
        self.assertNotIn("list.toml", "\n".join(both["said"]))
        for files, code in (({"list.toml": listed}, "training_settings_pictures"), ({"a.toml": "colour = 2"}, "training_settings_unknown"), ({"a.toml": "= ="}, "training_settings_unreadable")):
            with self.assertRaises(Trouble) as raised:
                on_the_page.train_like(self.page, job.id, files)
            self.assertEqual(raised.exception.code, code)
            self.assertNotIn(str(self.base), raised.exception.told("en")["say"])

    def test_only_what_the_person_took_is_theirs(self):
        job = self.job()
        for call, theirs in ((self.chat, False), (self.page, True)):
            tuning.train_recipe(call, job.id, trainer="sd-scripts")
            self.assertEqual(on_the_page._before(self.page, state.read(self.page, job.id))["who"]["yours"], theirs)

    def test_after_a_failure_that_kept_nothing_values_may_change_again(self):
        job = self.job()
        state.save(state.folder(self.call, job.id), replace(job, run=state.Run(100, 50, 16, state="failed", part=2)))
        self.assertEqual(tuning.train_recipe(self.chat, job.id, {"resolution": 768}).result["can_change"], True)
        self.assertIsNone(state.read(self.chat, job.id).run)

    def test_an_ai_connects_a_trainer_with_data_alone_and_the_person_sees_the_program(self):
        example = connecting.train_connect(self.chat).result
        self.assertIsNone(connecting._asks(self.chat))
        mine = self.base / "other"
        (mine / "src").mkdir(parents=True)
        (mine / "src" / "teach.py").write_text("parser.add_argument('--rank')\nparser.add_argument('--steps')\n")
        told = {"name": "Other", "home": "https://example.org", "licence": "MIT", "systems": ["windows", "linux"], "houses": [{"name": "Other", "marks": ["src/teach.py"], "pythons": ["venv"]}],
                "bases": {"anima": {"program": "src/teach.py", "files": {"dit": "--dit"}}}, "knows": {"--": [{"argparse": ["{program}"]}]}, "writes": {}, "runs": [{"does": "train", "words": ["{python}", "{program}", "--steps", "{steps}"]}],
                "words": {"rank": "--rank"}, "reports": {"last": "style.safetensors"}}
        self.assertLessEqual(set(told), set(example["example"]) | {"folder", "stops", "goes_on", "needs"})
        self.assertEqual(connecting._asks(self.chat, told, str(mine)), {"name": "Other", "programs": "src/teach.py", "folder": str(mine), "python": {"text": "training.connect.no_python"}})
        self.assertEqual(connecting.train_connect(self.chat, told, str(mine)).result["bases"], ["anima"])
        said = ways.train_ways(self.chat, self.job().id).result
        self.assertTrue([one for one in said["cannot"] if "Other" in one["why"]], "it has no Python yet")
        known = next(iter(about.everyone()))
        for more, code in (({"name": known}, "known"), ({"runs": [{"does": "train", "words": ["{python}", "-c", "x"]}]}, "unfit"), ({"runs": [{"does": "train", "words": ["{python}", "../x.py"]}]}, "unfit"), ({"fetch": {"url": "x"}}, "unfit"), ({"x": 1}, "unfit"),
                           ({"bases": {}}, "unfit"), ({"bases": {"sdxl": {"program": "src/teach.py"}}}, "unfit"), ({"bases": {"anima": {"program": "src/teach.py", "files": {"model": "--dit"}}}}, "unfit"),
                           ({"words": {"colour": "--rank"}}, "unfit"), ({"words": {"optimizer": {"to": "--opt", "as": {"adam": "Adam"}}}}, "unfit"), ({"houses": [{"name": "Other", "marks": ["src/teach.py"], "pythons": ["../elsewhere"]}]}, "unfit")):
            with self.assertRaises(Trouble) as raised:
                connecting.train_connect(self.chat, {**told, **more}, str(mine))
            self.assertEqual(raised.exception.code, f"training_connection_{code}")

    def test_a_python_outside_the_folder_is_named_in_the_question_or_refused(self):
        mine, outside = self.base / "other", self.base / "elsewhere" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        mine.mkdir()
        (mine / "teach.py").write_text("")
        told = {**json.loads((HERE / "trainers" / "example.json").read_text(encoding="utf-8")), "name": "Other", "houses": [{"name": "Other", "marks": ["teach.py"], "pythons": ["../elsewhere", "venv"]}]}
        told["bases"] = {"anima": {**told["bases"]["anima"], "program": "teach.py"}}
        with self.assertRaises(Trouble) as raised:
            connecting._asks(self.chat, told, str(mine))
        self.assertIn("../elsewhere", raised.exception.facts["detail"])
        outside.parent.mkdir(parents=True)
        outside.write_text("")
        asked = connecting._asks(self.chat, told, str(mine))
        self.assertIn(str(outside), self.chat.say("ask.train_connect", **asked))
        told["houses"][0]["pythons"].append("../../third")
        with self.assertRaises(Trouble):
            connecting._asks(self.chat, told, str(mine))

    def test_the_example_says_all_an_ai_would_have_to_guess(self):
        told = connecting.train_connect(self.chat).result
        self.assertEqual(connecting.unfit(about.parse(told["example"])), "")
        self.assertEqual(told["bases"]["anima"], ["dit", "folder", "text_encoder", "vae"])
        self.assertEqual(set(about.fields_of(about.GoesOn)), {"with", "counts_from", "hands"})
        for word in ("zero", "there", "by_itself", "touch", "{step}", "--flag"):
            self.assertIn(word, json.dumps(told["parts"]), word)

    def test_every_setting_has_its_reason(self):
        from underlight.training.recipes import recipes

        for name, recipe in recipes().items():
            job = state.new(self.call, name, recipe.aim, recipe.told(), "@x")
            for row in tuning.train_recipe(self.page, job.id).result["rows"]:
                self.assertFalse(row["why"].startswith("training."), f"{name} {row['name']}")

    def test_the_time_comes_from_this_computer_once_it_has_trained(self):
        job = self.job()
        with mock.patch.object(ways, "card_name", lambda: "RTX 5080"):
            first = ways.chosen(self.page, job)
            self.assertEqual((first.copy, first.tested), (None, "whole"))
            self.assertGreater(first.seconds, 0)
            self.assertIn("RTX 5080", on_the_page._before(self.page, job)["say"])
            with mock.patch.object(ways.copies, "installed", lambda call, told: ways.copies.Copy(told, told.name, self.base, self.base, self.base / "python", "1") if told is first.about else None), mock.patch.object(ways.copies.Copy, "can", lambda copy, base: base in copy.about.bases):
                measured.remember(state.home(self.call), {"trainer": first.about.name, "version": "1", "house": first.about.name, "base": "anima", "card": "RTX 5080", "gb": 16, **measured.shape(ways.values_of(job, first.about.name)), "steps": 100, "seconds": 2.5, "mib": 5000, "whole": True, "date": "2026-01-01"})
                now = ways.chosen(self.page, job)
                self.assertEqual((now.seconds, now.tested, now.about), (2.5, "here", first.about))
        with mock.patch.object(ways, "card_name", lambda: "Another card"):
            self.assertEqual(ways.chosen(self.page, job).seconds, 0)

    def test_who_can_and_who_cannot_is_told_with_reasons(self):
        job = self.job()
        told = ways.train_ways(self.chat, job.id).result
        offered = [(way["here"], way["tested"]) for way in told["ways"]]
        self.assertEqual((offered[0], set(offered[1:]) <= {(False, "whole"), (False, "short")}), ((False, "whole"), True), "only what ran on a card is offered to be fetched, and a whole training counts most")
        self.assertGreater(told["ways"][0]["bytes"], 1e9)
        self.assertTrue(told["cannot"] and any("anima" in one["why"] for one in told["cannot"]) and all(one["why"] for one in told["cannot"]))
        with self.assertRaises(Trouble) as raised:
            ways.train_ways(self.chat, job.id, look=str(self.base))
        self.assertEqual(raised.exception.code, "training_no_trainer_there")

    def test_a_rehearsal_says_so_everywhere_and_leaves_nothing_in_the_styles_folder(self):
        job = self.finished()
        run = replace(job.run, rehearsal=True, seconds_per_step=0.01)
        columns = ({"id": "without", "version": "", "strength": 0}, {"id": "v1", "version": "v1", "strength": 1})
        state.save(state.folder(self.call, job.id), replace(job, run=run, comparison=state.Comparison(columns, ({"id": "face", "label": ""},), {}, {"face": ["v1"]})))
        kept = keeping.train_keep(self.chat, job.id)
        self.assertEqual((kept.result["kept"], kept.next), (False, None))
        self.assertFalse(list(self.base.rglob("loras/**/*.safetensors")))
        said = [kept.result, standing.train_status(self.chat, job.id).result, self.shown(job), running.standing(self.chat, state.read(self.chat, job.id)).result]
        self.assertEqual({told["rehearsal"] for told in said}, {self.call.say("training.rehearsal")})
        state.save(state.folder(self.call, job.id), replace(job, run=replace(run, state="paused"), comparison=None))
        with self.assertRaises(Trouble) as raised:
            running.train_run(self.page, job.id)
        self.assertEqual(raised.exception.code, "training_was_rehearsal")
        with mock.patch.dict(os.environ, {"UNDERLIGHT_PRACTICE": "1"}):
            self.assertEqual(ways.card_name(), "")
            self.assertIn("rehearsal", self.shown(self.job()))


class Judged(unittest.TestCase):
    def test_a_style_that_only_changes_the_lines_is_seen(self):
        with tempfile.TemporaryDirectory() as folder:
            files = [Path(folder) / f"{ink}.png" for ink in (0, 1)]
            for ink, file in enumerate(files):
                painting.paint("1girl, solo, portrait", 3, 512, 512, ink).save(file)
            self.assertLess(comparison_sheet._difference(files[0], files[0]), comparison_sheet._THE_SAME)
            self.assertGreater(comparison_sheet._difference(*files), comparison_sheet._THE_SAME)

    def test_what_the_person_saw_is_not_talked_away(self):
        with mock.patch.object(comparison_sheet, "_difference", lambda one, other: 0.0), mock.patch.object(comparison_sheet, "read_json", lambda path: {}), mock.patch.object(state, "load", lambda place: mock.Mock(kept_pictures=[])), \
                mock.patch.object(comparison_sheet.looking_over, "nearest", lambda one, others: (0, 0)), mock.patch.object(comparison_sheet.imaging, "traits", lambda path: None):
            columns = ({"id": "without", "version": "", "strength": 0}, {"id": "v1", "version": "v1", "strength": 1})
            rows = tuple({"id": row} for row in "abc")
            cells = {f"{row}/{column}": "x.webp" for row in "abc" for column in ("without", "v1")}
            for answers, count in (({}, 1), ({row: [] for row in "abc"}, 1), ({row: ["v1"] for row in "abc"}, 0)):
                told = comparison_sheet.notes(Call("en", "page", None, None), Path("."), state.Comparison(columns, rows, cells, answers))
                self.assertEqual(len(told), count, answers)


class Said(unittest.TestCase):
    def test_every_word_on_the_page_is_written(self):
        known = json.loads((HERE / "texts" / "en.json").read_text(encoding="utf-8"))
        missing = []
        for script in SHEETS.glob("*.js"):
            for key in re.findall(r"""['"`](training\.[a-z][\w.${}? ':<]*?)['"`]""", script.read_text(encoding="utf-8")):
                begins = key.split("${")[0]
                if not (key in known if begins == key else any(name.startswith(begins) for name in known)):
                    missing.append(f"{script.name}: {key}")
        self.assertEqual(missing, [])

    def test_practice_words_are_true_and_drawings_grow_ink(self):
        seen = painting.paint("1girl, solo, portrait", 3, 256, 256, 1), painting.paint("1girl, solo, portrait", 3, 256, 256, 0)
        dark = [sum(value < 60 for value in image.convert("L").tobytes()) for image in seen]
        self.assertGreater(dark[0], dark[1])


@unittest.skipUnless(importlib.util.find_spec("aiohttp"), "aiohttp comes with ComfyUI and is not here")
class Door(Home):
    def test_pictures_come_in_only_from_the_page_and_go_out_only_from_a_training(self):
        import asyncio

        from aiohttp import web
        from aiohttp.test_utils import TestClient, TestServer

        from underlight.training.door import open_door

        job, home = self.job(1), state.home(self.call)
        async def visit():
            routes = web.RouteTableDef()
            open_door(mock.Mock(routes=routes), home)
            app = web.Application()
            app.add_routes(routes)
            async with TestClient(TestServer(app)) as page:
                async def send(name="a.png", batch="b1", **headers):
                    return (await page.post(f"/underlight/training/incoming/{batch}", params={"name": name}, data=b"abc", headers=headers)).status
                good = {"X-Underlight": "1"}
                answers = {
                    "in": await send(**good), "twice": await send(**good), "no mark": await send(), "other site": await send(**good, Origin="https://example.com"), "program": await send("a.exe", **good),
                    "climbs": await send("..\\..\\a.png" if os.name == "nt" else "../../a.png", batch="b2", **good),
                    "picture": (await page.get(f"/underlight/training/{job.id}/picture/0001.png?width=128")).status, "job": (await page.get(f"/underlight/training/{job.id}/shown/..%2Fjob.json")).status,
                    "seen from elsewhere": (await page.get(f"/underlight/training/{job.id}/picture/0001.png", headers={"Host": "example.com"})).status,
                }
            return answers
        answers = asyncio.run(visit())
        self.assertEqual(answers, {"in": 200, "twice": 200, "no mark": 403, "other site": 403, "program": 403, "climbs": 200, "picture": 200, "job": 404, "seen from elsewhere": 403})
        self.assertEqual({path.relative_to(home / "incoming").as_posix() for path in (home / "incoming").rglob("*.png")}, {"b1/a.png", "b1/a 2.png", "b2/a.png"})


if __name__ == "__main__":
    unittest.main()
