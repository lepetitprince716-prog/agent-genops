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
from underlight.training import card, checking, choosing, comparison_sheet, describing, keeping, on_the_page, running, standing, state
from underlight.training.practice import painting
from underlight.training.recipes import Recipe
from underlight.training.test_training import Home, drawing
from underlight.training.trainers import sd_scripts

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

    def test_the_training_page_loads_nothing_that_needs_the_desk(self):
        needed, seen = [SHEETS / "school.js"], set()
        while needed:
            script = needed.pop()
            if script not in seen:
                seen.add(script)
                needed += [(script.parent / name).resolve() for name in re.findall(r"^import .*?'(\.[^']+)'", script.read_text(encoding="utf-8"), re.M)]
        self.assertEqual({script.name for script in seen if script.parent.name != SHEETS.name}, {"dom.js", "server.js"})

    def test_a_download_that_failed_is_told_on_the_training_that_waits_for_it(self):
        job = self.dropped(drawing(1), drawing(2))

        def fail(progress):
            raise Trouble("training_download_failed", file="sd-scripts.zip", address="https://example.org/x.zip", folder="D:/there")

        for kind, facts in (("training_trainer", {"name": job.recipe["trainer"]}), ("download", {"models": ["other", job.recipe["bundle"]]})):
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
        for change in (lambda: on_the_page.change_words(self.page, job.id, 1, "a boat"), lambda: checking.train_check(self.page, job.id, leave_out=[1]), lambda: on_the_page.train_recipe(self.page, job.id, {"looks": 20})):
            with self.assertRaises(Trouble) as raised:
                change()
            self.assertEqual(raised.exception.repairs[0].do, "train_again")
        made = state.read(self.page, on_the_page.train_again(self.chat, job.id).result["training"])
        self.assertEqual((made.name, made.stage, made.run), ("Ink: dots? 2", "check", None))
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
        told = on_the_page.train_recipe(self.page, job.id, {"looks": 10, "resolution": 700}).result
        rows = {row["name"]: row for row in told["rows"]}
        self.assertEqual((rows["looks"]["value"], rows["looks"]["shipped"], rows["resolution"]["value"], told["steps"]), (10, 24, 704, 100))
        on_the_page.train_recipe(self.page, job.id, {"looks": 24})
        for wrong in ({"looks": 4000}, {"optimizer_type": "SGD"}, {"learning_rate": "fast"}, {"learning_rate": float("nan")}):
            with self.assertRaises(Trouble):
                on_the_page.train_recipe(self.page, job.id, wrong)
        self.assertEqual({r["name"]: r["value"] for r in on_the_page.train_recipe(self.page, job.id).result["rows"]}["looks"], 24)

    def test_every_setting_has_its_reason(self):
        from underlight.training.recipes import recipes

        for name, recipe in recipes().items():
            job = state.new(self.call, name, recipe.aim, recipe.told(), "@x")
            for row in on_the_page.train_recipe(self.page, job.id).result["rows"]:
                self.assertFalse(row["why"].startswith("training."), f"{name} {row['name']}")

    def test_the_time_comes_from_this_computer_once_it_has_trained(self):
        job = self.job()
        recipe = Recipe(**job.recipe)
        with mock.patch.object(running, "card_name", lambda: "GeForce RTX 5080"):
            self.assertEqual(running.seconds_per_step(self.page, recipe, 16), (recipe.cards["16"]["seconds"]["RTX 5080"], False))
            state.save(state.folder(self.call, job.id), replace(job, run=state.Run(100, 50, 16, state="done", step=100, seconds_per_step=2.5, card="GeForce RTX 5080")))
            self.assertEqual(running.seconds_per_step(self.page, recipe, 16), (2.5, True))
        with mock.patch.object(running, "card_name", lambda: "Another card"):
            self.assertEqual(running.seconds_per_step(self.page, recipe, 16), (0, False))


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
        self.assertFalse(running.seconds_per_step(self.page, Recipe(**job.recipe), 16)[1])
        state.save(state.folder(self.call, job.id), replace(job, run=replace(run, state="paused"), comparison=None))
        with self.assertRaises(Trouble) as raised:
            running.train_run(self.page, job.id)
        self.assertEqual(raised.exception.code, "training_was_rehearsal")
        with mock.patch.dict(os.environ, {"UNDERLIGHT_PRACTICE": "1"}):
            self.assertEqual(running.card_name(), "")
            self.assertIn("rehearsal", self.shown(self.job()))


class Tried(Home):
    def test_the_trainer_is_asked_for_pictures_on_the_way_and_they_are_found(self):
        place = self.base / "job"
        recipe = self.job().recipe
        shows = running._shows(Recipe(**recipe), "style", 16, "@dots7")
        self.assertEqual(running._shows(Recipe(**recipe), "style", 8, "@dots7"), [])
        plan = running.trainers.Plan(recipe=recipe, python="python", source=str(self.base), files={}, title="t", total=100, save_every=50, settings=recipe["settings"], resolution=1024, shows=shows, device="cpu")
        for part, resume, first in ((1, "", True), (2, "C:/state", False)):
            command = sd_scripts.command(plan, place, part, resume, 50 if resume else 0)
            told = dict(line.split(" = ", 1) for line in Path(command.words[-1]).read_text(encoding="utf-8").splitlines() if line)
            self.assertEqual((json.loads(told["sample_every_n_steps"]), json.loads(told["sample_at_first"])), (50, first))
            self.assertIn("@dots7", json.loads(Path(json.loads(told["sample_prompts"])).read_text(encoding="utf-8"))[0]["prompt"])
        here = place / "run" / "part1"
        (here / "style_run").mkdir(parents=True)
        for file, text in json.loads((HERE / "captured" / "sd_scripts_stopped.json").read_text(encoding="utf-8")).items():
            (here / "style_run" / file).write_text(text.replace("{here}", json.dumps(str(here))[1:-1]).replace("\\\\", json.dumps(os.sep)[1:-1]) if os.name != "nt" else text.replace("{here}", json.dumps(str(here), ensure_ascii=False)[1:-1]), encoding="utf-8")
        (here / "sample").mkdir()
        for name in ("style_000050_00_20260101000000_7.png", "style_000000_00_20260101000000_7.png", "other.png"):
            (here / "sample" / name).write_bytes(b"")
        seen = sd_scripts.seen(None, place, 1)
        self.assertEqual([step for step, _ in seen.samples], [0, 50])
        self.assertGreater(seen.loss, 0)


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
