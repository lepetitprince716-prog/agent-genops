import json
from unittest import mock

from underlight import words
from underlight.cards import drawing, foreign, from_editor, shelf, trying, turning
from underlight.cards.pretend import with_cards
from underlight.cards.test_cards import Desk
from underlight.desk import drawing as _  # noqa: F401  the page draws with it
from underlight.hub import Trouble, jobs, operations, sheets
from underlight.machine import Computer
from underlight.models import choosing
from underlight.words.arriving import arrived

SENTENCE, ENGLISH = "雨夜的橘猫", "An orange cat on a rainy night"


class Foreign(Desk):
    def drawn(self, idea=SENTENCE, **given):
        made = drawing.make(self.call("page"), idea, **{"model": "anima", **given}).result
        return made["sheet"], self.started.call_args.args

    def node(self, graph, kind):
        return next(((id, node["inputs"]) for id, node in graph.items() if node["class_type"] == kind), (None, None))

    def test_one_press_draws_what_the_model_cannot_read(self):
        sheet, (_, graph, *_) = self.drawn()
        _, asked = self.node(graph, words.NODE)
        self.assertEqual((asked["sentence"], graph[asked["clip"][0]]["class_type"]), (SENTENCE, "CLIPLoader"))
        self.assertEqual(self.node(graph, words.PLAIN), (None, None))

    def test_a_sentence_the_model_reads_goes_as_it_is(self):
        for idea, model in (("an orange cat", "anima"), (SENTENCE, "moss"), (SENTENCE, "krea2"), ('a sign with "早安"', "anima")):
            self.assertEqual(self.node(self.drawn(idea, model=model)[1][1], words.NODE), (None, None), (idea, model))

    def test_every_card_with_a_model_that_reads_only_english_has_a_place_for_it(self):
        asked = [(card, choice) for card in shelf.ours().values() for choice in card.choices if choice.reads]
        self.assertGreaterEqual({card.id for card, _ in asked}, {id for id in ("text_to_picture", "draft_wall", "circle_it", "flat_colours", "set_the_stage") if shelf.there(id)})
        for card, choice in asked:
            graph = card.graph(choice, {"prompt": SENTENCE, "seed": 1})
            _, its = self.node(foreign.in_english(graph, SENTENCE), words.NODE)
            self.assertEqual(graph[its["clip"][0]]["class_type"], "CLIPLoader", card.id)

    def running(self, sheet):
        """The job as `jobs.start` would have begun it."""
        _, graph, _, version, expected, canvas, facts, saves = self.started.call_args.args
        jobs.keep(self.call("page"), graph, sheet, version, expected, canvas, facts, saves)
        job = jobs.Job("p1", self.call("page"), sheet, version, graph, facts=tuple(facts))
        patched = mock.patch.dict(jobs._running, {"p1": job})
        patched.start()
        self.addCleanup(patched.stop)
        return self.node(graph, words.NODE)[0]

    def test_the_sheet_holds_the_english_while_it_is_drawn_and_what_is_kept_has_no_node_of_ours(self):
        sheet, _ = self.drawn()
        node = self.running(sheet)
        arrived("p1", {f"safe, {SENTENCE}": f"safe, {ENGLISH}"}, node)
        its = sheets.read(self.call("page"), sheet).version()
        self.assertEqual((its.idea, its.prompt, its.written_by), (SENTENCE, f"safe, {ENGLISH}", words.BY))
        kept = json.loads(jobs._kept(self.call("page"), sheet, its.id).read_text(encoding="utf-8"))
        self.assertNotIn(words.NODE, json.dumps(kept))
        self.assertEqual(kept["graph"][node]["class_type"], words.PLAIN)
        said = json.dumps(kept, ensure_ascii=False).replace(json.dumps({"idea": SENTENCE}, ensure_ascii=False)[1:-1], "")
        self.assertNotIn(SENTENCE, said)
        self.assertEqual(kept["canvas"]["extra"]["underlight"]["written_by"], words.BY)

    def test_the_words_of_an_ai_count_over_those_of_this_computer(self):
        sheet, _ = self.drawn()
        sheets.change(self.call("page"), sheet, "v1", prompt=f"safe, {ENGLISH}", written_by=words.BY)
        turning.turn_values(self.call("chat"), prompt="1cat, orange fur, wet street, neon", sheet=sheet, written_by="Claude")
        operations.run("draw", {"idea": SENTENCE, "sheet": sheet}, self.call("page"))
        its = sheets.read(self.call("page"), sheet).version()
        self.assertEqual((its.idea, its.prompt, its.written_by), (SENTENCE, "1cat, orange fur, wet street, neon", "Claude"))

    def test_a_wall_tells_the_english_of_every_draft(self):
        sheet, _ = self.drawn(card="draft_wall", settings={"count": 4})
        node = self.running(sheet)
        self.assertEqual(self.started.call_args.args[1][node]["inputs"]["sentence"], SENTENCE)
        lines = sheets.read(self.call("page"), sheet).version().prompt.splitlines()
        arrived("p1", {line: line.replace(SENTENCE, ENGLISH) for line in lines}, node)
        told = [fact["prompt"] for fact in jobs._running["p1"].facts]
        self.assertEqual((told[0], told[2]), (f"safe, {ENGLISH}",) * 2)
        self.assertTrue(all(one.startswith(f"safe, {ENGLISH}, ") for one in (told[1], told[3])), told)

    def test_a_sentence_nobody_understood_is_drawn_and_the_sheet_knows_it(self):
        sheet, _ = self.drawn()
        node = self.running(sheet)
        arrived("p1", {f"safe, {SENTENCE}": f"safe, {SENTENCE}"}, node)
        its = sheets.read(self.call("page"), sheet).version()
        self.assertEqual((its.prompt, its.written_by), (f"safe, {SENTENCE}", words.BY))
        self.assertTrue(words.unread(its.prompt, its.idea))

    def test_any_other_language_goes_the_same_way(self):
        for idea in ("рыжая лиса спит в снегу", "un gato negro duerme en el tejado", "แมวสีดำนอนบนหลังคา"):
            self.assertEqual(self.node(self.drawn(idea)[1][1], words.NODE)[1]["sentence"], idea)
        self.assertEqual(self.node(self.drawn("un gato negro duerme en el tejado", model="moss-turbo")[1][1], words.NODE), (None, None))

    def test_what_an_ai_wrote_in_latin_letters_is_never_doubted(self):
        drawing.make(self.call("chat"), "x", prompt="safe, hatsune miku, twintails, detached sleeves", model="anima", written_by="Claude")
        self.assertEqual(self.node(self.started.call_args.args[1], words.NODE), (None, None))

    def choice(self, idea, *here, sheet="", **given):
        def missing(call, model, known=None):
            return [] if model in here else [{"name": model, "bytes": 13_000_000_000}]

        with mock.patch.object(drawing, "missing", side_effect=missing), mock.patch.object(foreign, "missing", side_effect=missing), mock.patch.object(choosing, "missing", side_effect=missing), \
                mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64)):
            made = drawing.make(self.call("page"), idea, sheet=sheet, **given).result
        return sheets.read(self.call("page"), made["sheet"]).version().choice

    def test_a_sign_goes_to_a_model_that_writes_letters_when_one_is_here(self):
        for idea, here, choice in (
            ('a fox beside a sign, "NO ENTRY"', ("anima-turbo", "moss-turbo"), "moss-turbo"), ('a fox beside a sign, "NO ENTRY"', ("anima-turbo", "moss"), "moss"), ('a fox beside a sign, "NO ENTRY"', ("anima-turbo",), "anima"),
            ("a fox beside a sign", ("anima-turbo", "moss-turbo"), "anima"), ('a cat below a sign, "꽃집"', ("anima-turbo", "moss-turbo"), "anima"), ('a sign in the fog, "猫バス停"', ("anima-turbo", "moss-turbo"), "anima"), ("木牌上写着「小心恐龙」", ("anima-turbo", "krea2-turbo"), "krea2"), ("木牌上写着「小心恐龙」", ("anima-turbo", "krea2-turbo", "moss-turbo"), "moss-turbo"),
        ):
            self.assertEqual(self.choice(idea, *here), choice, (idea, here))
        self.assertEqual(self.choice('a sign, "NO ENTRY"', "anima-turbo", "moss-turbo", model="anima"), "anima", "who chose a model keeps it")

    def test_a_model_that_reads_the_language_goes_first_when_it_is_here_whatever_the_letters(self):
        for idea in ("Paco pinta la pared y su hermana le echa agua", "Вася чинит мопед", SENTENCE):
            self.assertEqual(self.choice(idea, "anima-turbo", "moss-turbo"), "moss-turbo", idea)
            self.assertEqual(self.choice(idea, "anima-turbo"), "anima", idea)
        for idea in ("kirby inhaling waddle dee", "a cat on a roof"):
            self.assertEqual(self.choice(idea, "anima-turbo", "moss-turbo"), "anima", idea)

    def test_without_the_card_that_sets_letters_the_picture_is_drawn_and_the_signs_are_told(self):
        there = {id: card for id, card in shelf.cards().items() if id != "lettering"}
        with mock.patch.object(shelf, "cards", lambda: there):
            made = drawing.make(self.call("chat"), "x", prompt='a wooden sign with the words "꽃집", ferns', model="moss-turbo").result
        self.assertEqual(made["letters_likely_wrong"], {"signs": ["꽃집"]})

    @with_cards("lettering")
    def test_an_ai_hears_that_the_letters_will_not_be_right(self):
        def told(letters, model):
            with mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64)):
                return drawing.make(self.call("chat"), "x", prompt=f'a wooden sign with the words "{letters}", ferns', model=model).result.get("letters_likely_wrong")

        self.assertEqual(told("小心恐龙", "anima"), {"signs": ["小心恐龙"], "written_right_by": {"model": "moss-turbo"}})
        self.assertEqual(told("꽃집", "anima"), {"signs": ["꽃집"], "written_right_by": {"card": "lettering"}})
        self.assertEqual(told("꽃집", "moss-turbo"), {"signs": ["꽃집"], "written_right_by": {"card": "lettering"}})
        self.assertIsNone(told("小心恐龙", "moss-turbo"))

    def test_nobodys_clothes_are_left_to_a_model_that_leaves_them_out(self):
        for idea, sent in {
            "a woman waits for the bus in the rain": "safe, a woman waits for the bus in the rain, fully clothed, closed raincoat, long trousers, rubber boots",
            "an old man in a blue sweater, brown trousers and shoes": "safe, an old man in a blue sweater, brown trousers and shoes",
        }.items():
            sheet, _ = self.drawn(idea)
            self.assertEqual(sheets.read(self.call("page"), sheet).version().prompt, sent)
        self.assertTrue(self.node(self.drawn("雨夜的老人")[1][1], words.NODE)[1]["clothes"])

    def test_a_child_nobody_dressed_goes_to_another_model_or_to_the_ai(self):
        for idea in ("two children feed ducks", "两个孩子在喂鸭子", "公園で子どもが遊ぶ", "아이가 웃는다", "dos niños en el parque", "a family at breakfast", "a girl reads", "people swimming in a lake", "a woman takes a bath"):
            self.assertEqual(self.choice(idea, "anima-turbo", "moss-turbo"), "moss-turbo", idea)
            with self.assertRaises(Trouble) as raised:
                self.drawn(idea)
            self.assertEqual((raised.exception.code, [repair.do for repair in raised.exception.repairs], raised.exception.repairs[-1].given["model"] != "anima"), ("clothes_not_named", ["write_letter", "make"], True), idea)
        for prompt, goes in {"safe, two children feed ducks": False, "two children, red coats, long trousers": False, "safe, two children, red coats, long trousers, boots": True}.items():
            made = lambda: drawing.make(self.call("chat"), "x", prompt=prompt, model="anima", written_by="Claude")
            if goes:
                made()
            else:
                with self.assertRaises(Trouble):
                    made()

    def test_swimming_without_people_or_with_swimwear_named_is_drawn(self):
        for idea in ("a duck swimming on a lake", "an empty swimming pool", "a woman in a red swimsuit swimming in a lake"):
            self.drawn(idea)

    def test_no_picture_of_several_has_its_words_for_a_child_disturbed(self):
        said = "safe, two children in red coats, long trousers and boots"
        for prompt, disturbed in {"safe, an old man in a coat, long trousers and boots": True, said: False}.items():
            _, (_, graph, *_) = self.drawn("x", prompt=prompt, written_by="Claude", settings={"count": 4, "variety": 100})
            self.assertEqual(any(node["class_type"] == "UnderlightVariety" for node in graph.values()), disturbed, prompt)
        with self.assertRaises(Trouble):
            drawing.make(self.call("chat"), "x", prompt="safe, an old man in a coat, long trousers and boots", views=["two children play"], model="anima", settings={"count": 2, "variety": 40})

    def test_values_are_tried_with_words_that_name_the_clothes(self):
        sheet, _ = self.drawn("a cat")
        sheets.change(self.call("page"), sheet, "v1", state="done", picture="a.png", width=64, height=64)
        for idea, code in (("an old man reads", ""), ("a boy reads", "clothes_not_named"), (SENTENCE, "words_need_ai")):
            turning.turn_by_hand(self.call("page"), sheet=sheet, settings={"idea": idea})
            try:
                with mock.patch.object(trying, "missing", return_value=[]):
                    trying.try_values(self.call("page"), "cfg", sheet=sheet)
                self.assertIn("fully clothed", sheets.read(self.call("page"), sheet).version().prompt)
                self.assertEqual(code, "")
                sheets.update(self.call("page"), sheet, lambda its: sheets.on_top(its, "v1"))
            except Trouble as trouble:
                self.assertEqual(trouble.code, code)

    def test_the_editor_names_clothes_for_the_sentence_that_stands_there_now(self):
        _, (_, graph, *_, canvas, _, _) = self.drawn("a cat")
        mark = canvas["extra"]["underlight"]
        words_in = next(id for id, name in mark["parts"].items() if name == "words")
        typed = lambda said: {**graph, words_in: {**graph[words_in], "inputs": {"value": f"safe, {said}, no humans"}}}
        mark |= {"idea": "an old man reads", "prompt": "safe, an old man reads, no humans"}
        now = from_editor._dressed(typed("an old man reads"), {"extra": {"underlight": mark}}, mark)
        self.assertEqual((mark["prompt"], mark["written_by"]), (now[words_in]["inputs"]["value"], ""))
        self.assertEqual(now[words_in]["inputs"]["value"], "safe, an old man reads, fully clothed, knitted sweater, long trousers, shoes")
        refused = from_editor._undressed(self.call("page"), typed("a boy reads"), {**mark, "idea": "a boy reads"})
        self.assertEqual(self.node(refused, words.PLAIN)[1]["words"], foreign.REFUSED + self.call("page").say("trouble.clothes_not_named"))

    def test_a_run_from_the_editor_goes_the_same_way(self):
        _, (_, graph, *_, canvas, _, _) = self.drawn("a cat")
        mark = canvas["extra"]["underlight"]
        words_in = next(id for id, name in mark["parts"].items() if name == "words")
        said = {**graph, words_in: {**graph[words_in], "inputs": {"value": f"safe, {SENTENCE}"}}}
        self.assertEqual(self.node(from_editor._understood(said, mark), words.NODE)[1]["sentence"], SENTENCE)
        self.assertIs(from_editor._understood(graph, mark), graph)
        self.assertIs(from_editor._understood(said, {**mark, "choice": "moss"}), said)
        rebuilt = {id: node for id, node in said.items() if node["class_type"] != words.PLAIN}
        self.assertIs(from_editor._understood(rebuilt, mark), rebuilt)

    def test_foreign_words_the_person_wrote_into_the_prompt_are_put_into_english_too(self):
        _, (_, graph, *_) = self.drawn("a cat", prompt=f"safe, {SENTENCE}")
        self.assertEqual(self.node(graph, words.NODE)[1]["sentence"], SENTENCE)
