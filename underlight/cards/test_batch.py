import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from underlight.cards import batch, drawing, knobs, pretend, shelf, trying, turning
from underlight.hub import jobs, operations, pictures, places, settings, sheets
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble

CARD = shelf.card("text_to_picture")
MODELS = [choice.id for choice in CARD.choices]


class Desk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.comfy = pretend.comfy()
        for of, name, value in ((drawing, "missing", []), (drawing, "elsewhere", {}), (trying, "missing", [])):
            there = mock.patch.object(of, name, return_value=value)
            there.start()
            self.addCleanup(there.stop)
        self.started = mock.patch.object(jobs, "start").start()
        self.addCleanup(mock.patch.stopall)

    def call(self, door="chat"):
        root = self.root
        return Call("en", door, places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), self.comfy)

    def make(self, door="chat", **given):
        return drawing.make(self.call(door), **{"idea": "a cat", "prompt": "safe, a cat on a wall", "written_by": "Claude", **given}).result

    def again(self, sheet, **given):
        return drawing.make(self.call(), sheet=sheet, **given).result

    def top(self, sheet):
        return sheets.read(self.call(), sheet).version()

    @property
    def sent(self):
        """The graph, the facts of its pictures and the nodes that save them."""
        its = self.started.call_args.args
        return its[1], list(its[6]), its[7]

    def drawn(self, sheet, arrived=4):
        """The pictures of the version on top are there, as many as arrived."""
        _, facts, _ = self.sent
        version = self.top(sheet)
        (self.root / "output").mkdir(exist_ok=True)
        pieces = []
        for number, fact in enumerate(facts, 1):
            name = f"{version.id}-{number}.png"
            Image.new("RGB", (32, 24)).save(self.root / "output" / name)
            pieces.append(sheets.Piece(name if number <= arrived else "", facts=fact))
        sheets.change(self.call(), sheet, version.id, state="done" if arrived == len(facts) else "stopped", **jobs.standing(self.call(), tuple(pieces)))
        return version.id


def plain(graph, end):
    """A graph from the node that saves backwards, without the names of its nodes."""
    return {"class": graph[end]["class_type"], "inputs": {port: plain(graph, value[0]) | {"out": value[1]} if isinstance(value, list) and len(value) == 2 and value[0] in graph else value for port, value in graph[end]["inputs"].items()}}


class WrittenBefore(Desk):
    def draws(self, idea, like, **given):
        operations.run("draw", {"idea": idea, "like": like, **given}, self.call("page"))
        its = sheets.recent(self.call(), 1)[0].version()
        return its.prompt, its.written_by, its.batch.get("views", [])

    def test_words_an_ai_wrote_are_used_again_for_the_same_idea_with_other_settings(self):
        views = ["safe, a cat from above", "safe, a cat asleep", "safe, a cat far away"]
        sheet = self.make(model="moss-turbo", settings={"variety": 90}, views=views)["sheet"]
        wrote = self.top(sheet).prompt
        self.assertEqual(self.draws("a cat", f"{sheet}/v1", model="moss-turbo", settings={"variety": 95}), (wrote, "Claude", views))
        self.assertNotEqual(sheets.recent(self.call(), 1)[0].id, sheet)
        self.assertNotEqual(self.draws("a dog", f"{sheet}/v1", model="moss-turbo")[1], "Claude")
        self.assertNotEqual(self.draws("a cat", f"{sheet}/v1", model="anima")[1], "Claude")

    def test_a_blank_at_the_end_of_an_ais_sentence_takes_nothing_away(self):
        sheet = self.make(model="moss-turbo")["sheet"]
        sheets.change(self.call(), sheet, "v1", idea="a cat\n")
        self.assertEqual(self.draws("a cat", f"{sheet}/v1", model="moss-turbo")[1], "Claude")

    def test_the_words_of_drafts_are_used_again_for_finished_pictures(self):
        views = ["safe, a cat from above", "safe, a cat asleep", "safe, a cat far away"]
        sheet = self.make(model="moss-turbo", settings={"quality": "draft", "variety": 100, "count": 12}, views=views)["sheet"]
        lines = self.top(sheet).prompt.split("\n")
        self.assertGreater(len(lines), 1)
        self.assertEqual(self.draws("a cat", f"{sheet}/v1", model="moss-turbo", settings={"quality": "standard", "count": 4}), (lines[0], "Claude", views))


class Several(Desk):
    def test_four_come_without_a_word_and_one_when_an_ai_wants_one(self):
        self.make()
        self.assertEqual([fact["seed"] - self.sent[1][0]["seed"] for fact in self.sent[1]], [0, 1, 2, 3])
        self.make(settings={"count": 1})
        self.assertEqual(self.sent[1], [])

    def test_the_first_picture_is_the_one_of_today_on_every_model(self):
        for model in MODELS:
            self.make(model=model, settings={"count": 1, "seed": 7})
            graph, _, _ = self.sent
            alone = plain(graph, next(name for name, node in graph.items() if "filename_prefix" in node["inputs"]))
            self.make(model=model, settings={"count": 4, "variety": 60, "seed": 7})
            graph, facts, saves = self.sent
            self.assertEqual(plain(graph, saves[0]), alone, model)
            self.assertEqual(facts, [{"seed": 7}, *({"seed": 7 + place, "variety": 60} for place in (1, 2, 3))])
            kinds = [node["class_type"] for node in graph.values()]
            self.assertEqual([kinds.count(kind) for kind in ("UNETLoader", "CLIPLoader", "VAELoader", "UnderlightVariety")], [1, 1, 1, 3], model)

    def test_a_press_while_another_is_being_drawn_waits_in_the_line(self):
        sheet = self.make()["sheet"]
        sheets.change(self.call(), sheet, self.top(sheet).id, state="drawing")
        answer = operations.run("draw", {"idea": "a cat", "sheet": sheet, "settings": {"variety": 80}}, self.call("page"))
        self.assertTrue(answer["ok"], answer)
        self.assertEqual((self.started.call_count, len(sheets.read(self.call(), sheet).versions)), (2, 2))

    def test_each_of_them_is_served_by_its_number_also_small(self):
        sheet = self.make()["sheet"]
        version = self.drawn(sheet)
        self.assertEqual(pictures.path_of(self.call(), sheet, version, 3).name, f"{version}-3.png")
        small, _ = pictures.shown(self.call(), sheet, version, width="16", number="3")
        self.assertEqual(Image.open(io.BytesIO(small)).width, 16)

    def test_the_dial_goes_farther_along_the_same_way(self):
        sheet = self.make(settings={"variety": 20})["sheet"]
        before = self.sent[0]
        self.again(sheet, settings={"variety": 80})
        for graph, share in ((before, 0.2), (self.sent[0], 0.8)):
            strengths = [node["inputs"]["strength"] for node in graph.values() if node["class_type"] == "UnderlightVariety"]
            whole = batch.recipe(CARD.choice(self.top(sheet).choice))["variety"]["strength"]
            self.assertEqual(strengths, [round(whole * share, 4)] * 3)
        self.assertEqual(*([node["inputs"]["seed"] for node in graph.values() if node["class_type"] == "UnderlightVariety"] for graph in (before, self.sent[0])))

    def test_words_that_dress_somebody_are_not_disturbed_beyond_what_the_model_still_reads(self):
        def strengths(prompt, model, **more):
            self.make(prompt=prompt, model=model, settings={"variety": 100}, **more)
            return [fact.get("variety") for fact in self.sent[1][1:]]

        man, written = "safe, an old man reads, fully clothed, knitted sweater, long trousers, shoes", "safe, an old man in a coat, long trousers and boots"
        most = batch.recipe(CARD.choice("anima"))["variety"]["with_people"]
        self.assertEqual(strengths(man, "anima"), [most] * 3)
        for free in (written, "safe, a cat, no humans", "safe, a cat"):
            self.assertEqual(strengths(free, "anima"), [100] * 3, free)
        self.assertEqual(strengths(man, "moss-turbo"), [100] * 3)

    def test_the_same_again_takes_new_seeds_and_keeps_words_and_number(self):
        sheet = self.make(settings={"count": 2, "variety": 50}, views=["safe, a cat from above"])["sheet"]
        _, first, _ = self.sent
        self.again(sheet)
        _, second, _ = self.sent
        self.assertEqual([fact.get("prompt") for fact in second], [None, "safe, a cat from above"])
        self.assertNotEqual(first[0]["seed"], second[0]["seed"])

    def test_views_are_the_words_of_the_others_unless_the_dial_stands_at_nothing(self):
        views = ["safe, a cat from above", "safe, a cat from behind"]
        self.make(views=views, settings={"variety": 50})
        graph, facts, saves = self.sent
        self.assertEqual([fact.get("prompt") for fact in facts], [None, *views, None])
        self.assertEqual([fact.get("variety") for fact in facts], [None, 25, 25, 50])
        self.assertIn(views[0], json.dumps(plain(graph, saves[1])))
        self.make(views=views, settings={"variety": 0})
        self.assertEqual([set(fact) for fact in self.sent[1]], [{"seed"}] * 4)

    def test_only_what_the_person_chose_is_remembered(self):
        self.make(settings={"count": 1})
        self.assertNotIn("batch", settings.read(self.call()))
        self.make(settings={"count": 2}, asked_for=["count"])
        self.make()
        self.assertEqual(len(self.sent[1]), 2)
        operations.run("draw", {"idea": "a kite", "model": "moss-turbo", "settings": {"count": 4, "variety": 10}}, self.call("page"))
        self.assertEqual(settings.read(self.call())["batch"], {"count": 4, "variety": 10})

    def test_the_writing_card_asks_for_views_only_where_they_are_used(self):
        for its, asked in (({}, True), ({"variety": 0}, False), ({"count": 1}, False)):
            answer = drawing.make(self.call(), "a cat", settings=its)
            self.assertEqual(("views" in answer.next.given, "`views`" in answer.result["writing"]), (asked, asked), its)
            self.assertEqual(answer.next.given.get("settings", {}), its)

    def test_a_drawing_that_does_not_begin_keeps_the_wish_in_its_repair(self):
        with mock.patch.object(drawing, "missing", return_value=[{"id": "x", "name": "x", "bytes": 5}]), self.assertRaises(Trouble) as caught:
            self.make(model="moss-turbo", settings={"count": 2})
        for repair in caught.exception.repairs:
            if repair.do == "make":
                self.assertEqual(repair.given["settings"]["count"], 2)


THREE = ["safe, a cat from above", "safe, a cat at night", "safe, a cat that jumps down"]


class Dial(Desk):
    """The dial does something at every place, with views and without."""

    def graphs(self, model, **given):
        for variety in (0, 10, 30, 60, 90):
            self.make(model=model, settings={"variety": variety, "seed": 7}, **given)
            graph, _, saves = self.sent
            yield [json.dumps(plain(graph, save)) for save in saves]

    def test_every_place_is_another_graph_and_the_first_picture_is_the_same_at_each(self):
        for model in MODELS:
            for given in ({}, {"views": THREE}):
                drawn = [*self.graphs(model, **given)]
                self.assertEqual((len({pictures[0] for pictures in drawn}), len({tuple(pictures[1:]) for pictures in drawn})), (1, 5), (model, given))

    def test_each_view_counts_from_its_own_place(self):
        for variety, used in ((0, 0), (9, 0), (10, 1), (20, 1), (30, 2), (40, 2), (59, 2), (60, 3), (100, 3)):
            self.make(views=THREE, settings={"variety": variety})
            _, facts, _ = self.sent
            self.assertEqual([fact.get("prompt") for fact in facts], [None, *THREE[:used], *[None] * (3 - used)], variety)
            self.assertEqual([fact.get("variety", 0) for fact in facts[used + 1 :]], [variety] * (3 - used))

    def test_pulled_by_the_person_alone_it_uses_the_views_that_are_there(self):
        sheet = self.make(views=THREE, settings={"variety": 0})["sheet"]
        self.drawn(sheet)
        for variety, used in ((60, 3), (10, 1), (40, 2)):
            answer = operations.run("draw", {"idea": "a cat", "sheet": sheet, "settings": {"variety": variety}}, self.call("page"))
            self.assertTrue(answer["ok"], answer)
            self.assertEqual([fact["prompt"] for fact in self.sent[1] if "prompt" in fact], THREE[:used])
            self.drawn(sheet)

    def test_the_ai_is_told_the_number_and_asked_for_all_three(self):
        for count in (2, 4):
            answer = drawing.make(self.call(), "a cat", settings={"variety": 20, "count": count})
            self.assertIn("variety stands at 20 of 100", answer.result["writing"])
            self.assertEqual(len(answer.next.given["views"]), 3)

    def drafts(self, door="page", **given):
        settings = {"quality": "draft", **given.pop("settings", {})}
        answer = operations.run("draw" if door == "page" else "make", {"idea": "a cat", **given, "settings": settings}, self.call(door))
        self.assertTrue(answer["ok"], answer)
        return answer["result"]["sheet"], [fact["prompt"] for fact in self.sent[1]]

    def test_drafts_go_round_through_the_plain_words_and_the_views_that_count(self):
        words = "safe, a cat on a wall"
        for variety, used in ((0, 0), (20, 1), (40, 2), (80, 3)):
            _, said = self.drafts("chat", prompt=words, views=THREE, written_by="Claude", settings={"variety": variety})
            self.assertEqual(said, [[words, *THREE][place % (used + 1)] for place in range(20)])

    def test_the_dial_is_pulled_on_a_wall_and_leads_back_to_four(self):
        words = "safe, a cat on a wall"
        sheet, _ = self.drafts("chat", prompt=words, views=THREE, written_by="Claude", settings={"variety": 20})
        self.drawn(sheet, arrived=20)
        seeds = [fact["seed"] for fact in self.sent[1]]
        for door in ("page", "chat"):
            for variety in (80, 0, 30):
                _, said = self.drafts(door, sheet=sheet, settings={"variety": variety})
                self.assertEqual(({*said}, len(said)), ({words, *THREE[: batch.how_many_count(variety)]}, 20))
                self.assertEqual([fact["seed"] for fact in self.sent[1]], seeds)
                self.drawn(sheet, arrived=20)
        self.again(sheet, settings={"variety": 90})
        self.assertEqual((self.top(sheet).card, {fact["prompt"] for fact in self.sent[1]}), ("draft_wall", {words, *THREE}))
        self.drawn(sheet, arrived=20)
        operations.run("draw", {"idea": "a cat", "sheet": sheet, "settings": {"quality": "standard", "variety": 60, "count": 4}}, self.call("page"))
        self.assertEqual((self.top(sheet).prompt, self.top(sheet).written_by, [fact.get("prompt") for fact in self.sent[1]]), (words, "Claude", [None, *THREE]))

    def test_drafts_after_four_have_their_words_and_views(self):
        sheet = self.make(views=THREE, settings={"variety": 60})["sheet"]
        self.drawn(sheet)
        for door in ("page", "chat"):
            _, said = self.drafts(door, sheet=sheet)
            self.assertEqual({*said}, {"safe, a cat on a wall", *THREE})

    def test_drafts_without_an_ai_follow_the_dial_too(self):
        shares = []
        for variety in (0, 10, 30, 60):
            _, said = self.drafts(idea="a kite over a red roof", model="moss-turbo", settings={"variety": variety})
            shares.append(sum(line == said[0] for line in said))
        self.assertEqual(shares, [20, 15, 10, 5])

    def test_drafts_of_words_without_views_follow_it_as_well(self):
        sheet = self.make(settings={"variety": 0})["sheet"]
        self.drawn(sheet)
        for variety, kinds in ((0, 1), (60, 5)):
            _, said = self.drafts(sheet=sheet, settings={"variety": variety})
            self.assertGreaterEqual(len({*said}), kinds)


class FromOne(Desk):
    def four(self, **given):
        sheet = self.make(settings={"count": 4, "variety": 60, "seed": 7}, **given)["sheet"]
        self.drawn(sheet)
        return sheet

    def test_a_number_picks_it_and_goes_on(self):
        sheet = self.four()
        self.again(sheet, number=3, prompt="safe, a cat at night", written_by="Claude")
        picked = sheets.read(self.call(), sheet).version("v2")
        self.assertEqual((picked.picture, picked.settings["seed"], picked.state), ("v1-3.png", 9, "done"))
        self.assertEqual(picked.settings["varied"]["strength"], batch.spread_of(CARD.choice(picked.choice), {"variety": 60})["varied"]["strength"])
        graph, facts, saves = self.sent
        self.assertEqual((facts[0]["seed"], len(facts)), (9, 4))
        self.assertIn("UnderlightVariety", json.dumps(plain(graph, saves[0])))

    def test_a_number_alone_is_that_one_once_more(self):
        sheet = self.four()
        self.again(sheet, number=2)
        self.assertEqual(self.sent[1], [])
        now = self.top(sheet)
        self.assertNotEqual(now.settings["seed"], 8)
        self.assertNotIn("varied", now.settings)
        self.assertEqual(now.batch["count"], 4)

    def test_one_with_words_of_its_own_goes_on_with_them(self):
        sheet = self.four(views=["safe, a cat from above"])
        self.again(sheet, number=2)
        self.assertEqual(self.top(sheet).prompt, "safe, a cat from above")

    def test_vary_begins_from_that_picture_with_the_last_of_the_usual_steps(self):
        for model in MODELS:
            sheet = self.four(model=model)
            for how, share in batch.recipe(CARD.choice(model))["vary"].items():
                self.again(sheet + "/v1", number=3, settings={"vary": how})
                graph, facts, _ = self.sent
                begins = self.top(sheet).settings["begins"]
                self.assertEqual((begins["version"], begins["numbers"], begins["denoise"]), ("v1", [3], share))
                self.assertEqual([set(fact) for fact in facts], [{"seed"}] * 4)
                drawing_nodes = [node["inputs"] for node in graph.values() if node["class_type"] == "KSamplerAdvanced"]
                for its in drawing_nodes:
                    self.assertEqual(its["steps"] - its["start_at_step"], round(its["steps"] * share))
                self.assertEqual(bool(drawing_nodes), model in ("anima", "krea2"))

    def test_the_page_says_the_same(self):
        sheet = self.four()
        page = self.call("page")
        answer = operations.run("draw", {"idea": "a cat", "sheet": sheet, "number": 3, "settings": {"vary": "slight"}}, page)
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(self.top(sheet).settings["begins"]["numbers"], [3])
        answer = operations.run("draw", {"idea": "a cat", "sheet": f"{sheet}/v1", "number": 3, "once_more": True}, page)
        self.assertTrue(answer["ok"], answer)
        self.assertEqual((self.sent[1], self.top(sheet).batch["count"]), ([], 4))

    @pretend.with_cards("enlarge")
    def test_another_card_takes_the_one_that_is_meant_or_asks(self):
        sheet = self.four()
        with self.assertRaises(Trouble) as caught:
            drawing.make(self.call(), card="enlarge", sheet=sheet)
        self.assertEqual(caught.exception.code, "one_of_them_first")
        known = json.loads((Path(shelf.__file__).parents[1] / "finish" / "captured" / "object_info.json").read_text(encoding="utf-8"))
        with mock.patch("underlight.finish.desk._material", return_value="drawing"), mock.patch.dict(pretend.NODES, known):
            drawing.make(self.call(), card="enlarge", sheet=sheet, number=3)
        self.assertEqual(self.top(sheet).source, "v2")

    def test_one_that_is_there_can_be_gone_on_from_and_one_that_is_not_cannot(self):
        sheet = self.make(settings={"count": 4})["sheet"]
        self.drawn(sheet, arrived=2)
        with self.assertRaises(Trouble) as caught:
            self.again(sheet, number=3)
        self.assertEqual(caught.exception.code, "unknown_picture")
        self.again(sheet, number=2)


    def test_another_composition_of_one_as_many_as_are_wanted(self):
        sheet = self.four(views=["safe, a cat from above"])
        self.page_draws(sheet, number=2, once_more=True, settings={"count": 4})
        _, facts, _ = self.sent
        self.assertEqual((len(facts), self.top(sheet).prompt), (4, "safe, a cat from above"))
        self.assertNotIn(8, [fact["seed"] for fact in facts])

    def page_draws(self, sheet, **given):
        answer = operations.run("draw", {"idea": "a cat", "sheet": sheet, **given}, self.call("page"))
        self.assertTrue(answer["ok"], answer)


class Turned(Desk):
    def test_the_dial_is_turned_like_a_value_of_the_card_and_draws_nothing_by_itself(self):
        sheet = self.make(settings={"count": 2, "variety": 20})["sheet"]
        self.drawn(sheet)
        seeds = [fact["seed"] for fact in self.sent[1]]
        with mock.patch.object(turning, "draw_soon") as soon:
            turning.turn_by_hand(self.call("page"), sheet, {"variety": 80, "count": 4})
        soon.assert_not_called()
        self.assertEqual({name: (its["was"], its["to"], its["held"]) for name, its in self.top(sheet).turned.items()}, {"variety": (20, 80, True), "count": (2, 4, True)})
        told = knobs.knobs_of(self.call("page"), sheet).result["batch"]
        self.assertEqual((told["count"]["now"], told["variety"]["now"]), (4, 80))
        self.again(sheet)
        _, facts, _ = self.sent
        self.assertEqual(([fact["seed"] for fact in facts][:2], len(facts), facts[1]["variety"]), (seeds, 4, 80))
        self.assertEqual((self.top(sheet).turned, self.top(sheet).batch), ({}, {"count": 4, "variety": 80, "quality": "standard"}))
        self.assertEqual(settings.read(self.call())["batch"], {"count": 4, "variety": 80})

    def test_it_is_given_back_like_one(self):
        sheet = self.make(settings={"variety": 20})["sheet"]
        turning.turn_by_hand(self.call("page"), sheet, {"variety": 80})
        turning.give_back(self.call("page"), ["variety"], sheet)
        self.assertEqual(self.top(sheet).turned, {})


@pretend.with_cards("enlarge")
class HighDefinition(Desk):
    def test_every_model_goes_on_from_the_picture_of_today(self):
        for model in MODELS:
            for count in (1, 2):
                self.make(model=model, settings={"count": 1, "seed": 7, "shape": "wide"})
                graph, _, _ = self.sent
                alone = plain(graph, next(name for name, node in graph.items() if "filename_prefix" in node["inputs"]))
                sheet = self.make(model=model, settings={"count": count, "quality": "hd", "seed": 7, "shape": "wide"})["sheet"]
                graph, facts, saves = self.sent
                early = self.started.call_args.kwargs["early"]
                self.assertEqual((len(facts), len(saves), len(early)), (count,) * 3)
                self.assertEqual(plain(graph, early[0]), alone, model)
                kinds = [node["class_type"] for node in graph.values()]
                self.assertEqual((kinds.count("UNETLoader") <= 2, kinds.count("CLIPLoader"), kinds.count("UnderlightKeepLarger")), (True, 1, count), model)
                for node in graph.values():
                    for value in node["inputs"].values():
                        self.assertTrue(not (isinstance(value, list) and len(value) == 2) or value[0] in graph, (model, node))
                its = self.top(sheet).settings
                (scale, *_) = [node["inputs"]["scale"] for node in graph.values() if node["class_type"] == "UnderlightToSize"]
                self.assertEqual(round(its["width"] * scale), 3840)

    def test_one_of_four_becomes_large_with_its_own_seed_and_words(self):
        sheet = self.make(settings={"count": 4, "variety": 60, "seed": 7})["sheet"]
        self.drawn(sheet)
        answer = operations.run("draw", {"idea": "a cat", "sheet": sheet, "number": 3, "settings": {"quality": "hd"}}, self.call("page"))
        self.assertTrue(answer["ok"], answer)
        now = self.top(sheet)
        self.assertEqual((self.sent[1], now.settings["seed"], now.source, now.batch["quality"]), ([{"seed": 9}], 9, "v2", "standard"))
        self.assertIn("UnderlightVariety", [node["class_type"] for node in self.sent[0].values()])

    def test_what_is_missing_is_asked_for_before_anything_is_drawn(self):
        its = shelf.card("enlarge").choice("photo").model
        with mock.patch.object(drawing, "missing", side_effect=lambda call, model: [{"id": "x", "name": "x", "bytes": 5}] if model == its else []), self.assertRaises(Trouble) as caught:
            self.make(model="moss-turbo", settings={"quality": "hd"})
        self.assertEqual([(repair.do, repair.given.get("model"), repair.given.get("settings", {}).get("quality")) for repair in caught.exception.repairs], [("get_ready", its, None), ("make", "moss-turbo", "standard")])
        self.started.assert_not_called()

    def test_a_press_that_waited_for_a_file_still_means_the_picture_it_was_made_under(self):
        sheet = self.make(model="moss-turbo", settings={"count": 4, "variety": 60, "seed": 7})["sheet"]
        self.drawn(sheet)
        its = shelf.card("enlarge").choice("photo").model
        press = {"idea": "a cat", "sheet": f"{sheet}/v1", "number": 3, "settings": {"quality": "hd"}}
        with mock.patch.object(drawing, "missing", side_effect=lambda call, model: [{"id": "x", "name": "x", "bytes": 5}] if model == its else []):
            self.assertFalse(operations.run("draw", press, self.call("page"))["ok"])
        answer = operations.run("draw", press, self.call("page"))
        self.assertTrue(answer["ok"], answer)
        paper = sheets.read(self.call(), sheet)
        self.assertEqual(([version.id for version in paper.versions], paper.version().source, paper.version().settings["seed"]), (["v1", "v2", "v3"], "v2", 9))

    def test_the_page_knows_what_each_quality_makes(self):
        with mock.patch.object(knobs, "missing", return_value=[]):
            told = knobs.knobs_of(self.call("page"), model="moss-turbo", settings={"width": 960, "height": 1440, "count": 2}).result
        self.assertNotIn("count", [knob["id"] for knob in told["knobs"]])
        self.assertEqual([(one["id"], one["count"], one["size"]) for one in told["batch"]["quality"]["tried"]], [
            ("draft", 20, {"width": 416, "height": 624}), ("standard", 2, {"width": 960, "height": 1440}), ("hd", 2, {"width": 2560, "height": 3840}),
        ])


class Drafts(Desk):
    def test_draft_is_the_wall_in_the_shape_that_was_asked_for(self):
        for model in MODELS:
            operations.run("draw", {"idea": "a kite over a red roof", "model": model, "settings": {"quality": "draft", "count": 4, "shape": "tall"}}, self.call("page"))
            _, facts, _ = self.sent
            version = sheets.recent(self.call(), 1)[0].version()
            its = version.settings
            self.assertEqual((version.card, len(facts), its["steps"]), ("draft_wall", 20, batch.recipe(CARD.choice(model))["draft"]["steps"]), model)
            self.assertAlmostEqual(its["width"] * its["height"], 512 * 512, delta=20000)
            self.assertLess(its["width"], its["height"])

    def test_a_larger_number_of_drafts_is_taken_as_it_is(self):
        for count, drawn in ((1, 20), (4, 20), (12, 12), (20, 20), (32, 32)):
            answer = operations.run("draw", {"idea": "a kite", "model": "anima", "settings": {"quality": "draft", "count": count}}, self.call("page"))
            self.assertTrue(answer["ok"], answer)
            self.assertEqual(len(self.sent[1]), drawn)

    def test_every_model_has_a_recipe(self):
        for model in MODELS:
            self.assertEqual({*batch.recipe(CARD.choice(model))}, {"draft", "variety", "vary", "hd"}, model)


if __name__ == "__main__":
    unittest.main()
