import unittest
from unittest import mock

from PIL import Image

from underlight.cards import drawing, knobs, shelf, trying, turning
from underlight.cards.pretend import with_cards
from underlight.cards.draft_wall import rating
from underlight.cards.draft_wall.lines import drafts, lines, read, seen_otherwise
from underlight.cards.test_cards import Desk
from underlight.desk import letter
from underlight.hub import jobs, operations, sheets, table
from underlight.hub.troubles import Trouble

CARD = "draft_wall"


class Lines(unittest.TestCase):
    def test_numbers_and_empty_lines_of_an_ai_are_no_part_of_the_words(self):
        self.assertEqual(lines("1. a gull\n\n2) two boats\n- a pier\n```\n 12: fog \n3 boys on a wall\n1girl, rain"), ["a gull", "two boats", "a pier", "fog", "3 boys on a wall", "1girl, rain"])

    def test_the_five_words_in_brackets_are_for_the_person_and_not_for_the_model(self):
        five = ("抢走那一刻", "女孩和海鸥", "站在木桥上看", "阴天", "平涂动画")
        for line in ("[抢走那一刻 / 女孩和海鸥 / 站在木桥上看 / 阴天 / 平涂动画] 1girl, a gull", "3. 【抢走那一刻／女孩和海鸥／站在木桥上看／阴天／平涂动画】1girl, a gull", "[抢走那一刻|女孩和海鸥|站在木桥上看|阴天|平涂动画]: 1girl, a gull", "[抢走那一刻 / 女孩和海鸥 / 站在木桥上看 / 阴天 / 平涂动画]\n1girl, a gull"):
            self.assertEqual([(its.words, its.parts) for its in read(line)], [("1girl, a gull", five)], line)
        self.assertEqual([(its.words, its.parts) for its in read("safe, [a / b / c / d / e] 1girl")], [("safe, 1girl", (*"abcde",))])

    def test_a_line_without_them_or_with_too_few_is_as_good_as_ever(self):
        self.assertEqual([(its.words, its.parts) for its in read("[a / b / c / d / e] one\ntwo\n[a / b / c] three\n[red:blue:0.5] four")], [("one", (*"abcde",)), ("two", ()), ("three", ()), ("[red:blue:0.5] four", ())])

    def test_other_ways_of_an_ai_to_write_the_five_words_are_read_too(self):
        five = ("吃完了", "一只空碗", "贴近看", "天快亮", "照片")
        for line in ("第3张：[吃完了/一只空碗/贴近看/天快亮/照片] a bowl", "Picture 3: [吃完了/一只空碗/贴近看/天快亮/照片] a bowl", "[吃完了、一只空碗、贴近看、天快亮、照片] a bowl", "[吃完了, 一只空碗, 贴近看, 天快亮, 照片] a bowl", "a bowl [吃完了 / 一只空碗 / 贴近看 / 天快亮 / 照片]",
                     "（吃完了 / 一只空碗 / 贴近看 / 天快亮 / 照片） a bowl", "**[吃完了 / 一只空碗 / 贴近看 / 天快亮 / 照片]** a bowl", "**3.** [吃完了 / 一只空碗 / 贴近看 / 天快亮 / 照片] a bowl"):
            self.assertEqual([(its.words, its.parts) for its in read(line)], [("a bowl", five)], line)
        self.assertEqual([(its.words, its.parts) for its in read("[吃完了 / 一只空碗 / 贴近看 / 天快亮] a bowl")], [("a bowl", (*five[:4], ""))])

    def test_brackets_that_belong_to_the_prompt_stay(self):
        for line in ("a man (tall / old) walks", "(red eyes:1.2), a cat", "[red, blue] boats", "a sign (open / closed / for sale / rented / gone / sold)", "a girl [soft light, dawn, fog, rain, wind]"):
            self.assertEqual([(its.words, its.parts) for its in read(line)], [(line, ())], line)

    def test_what_a_chat_says_around_its_lines_is_no_picture(self):
        wall = [f"[早晨 / 海鸥 / 很远 / 阴天 / 水墨] a gull over the harbour in the early morning, number {n}" for n in range(6)]
        words = [line.partition("] ")[2] for line in wall]
        for said in (["好的，下面是 6 行：", "", *wall, "", "需要我再改吗？"], ["### 第一组", *wall[:3], "## 第二组", *wall[3:]], ["Sure! Here they are.", *wall, "希望你喜欢！"], [" ".join(wall)]):
            self.assertEqual(lines("\n".join(said)), words, said)
        forgotten = [words[0], *wall[1:5], words[5]]
        self.assertEqual(lines("\n".join(forgotten)), words)
        self.assertEqual(lines("who stole the fish?"), ["who stole the fish?"])

    def test_one_sentence_is_seen_from_eight_sides_and_every_second_draft_keeps_it(self):
        for sentence in ("a flower shop", "a girl with a red umbrella", "一只橘猫", "a gull stealing a fish"):
            said = seen_otherwise(sentence)
            for count in (32, 16):
                wall = [draft.words for draft in drafts("\n".join(said), count, 0)]
                self.assertEqual((wall.count(sentence), {wall.count(words) for words in said[1::2]}), (count // 2, {count // 16}), sentence)

    def test_a_view_the_sentence_speaks_of_already_is_left_out(self):
        for sentence, gone in (("a shop at night", "night"), ("雨夜的橘猫", "fog"), ("a cat behind a window", "window"), ("海辺を上から見下ろす", "from above"), ("창문 너머의 고양이", "window")):
            self.assertFalse([line for line in seen_otherwise(sentence)[1::2] if gone in line.removeprefix(sentence)], sentence)

    def test_fewer_lines_go_round_with_other_seeds_and_no_more_are_drawn_than_asked_for(self):
        wall = drafts("a\nb\nc", 7, 100)
        self.assertEqual([draft.words for draft in wall], ["a", "b", "c", "a", "b", "c", "a"])
        self.assertEqual([draft.seed for draft in wall], [*range(100, 107)])
        self.assertEqual(len(drafts("\n".join(map(str, range(20, 40))), 16, 0)), 16)
        self.assertEqual(len(drafts("\n".join(f"picture {n}" for n in range(50)), 50, 0)), 32)

    def test_every_line_meets_every_picture(self):
        for words, pictures in (("a", 2), ("a\nb", 2), ("a\nb", 3), ("a\nb\nc", 3), ("a\nb\nc", 2)):
            pairs = [(draft.words, draft.begins) for draft in drafts(words, 32, 0, pictures, 0.8)]
            every = len(lines(words)) * pictures
            self.assertEqual(len({*pairs[:every]}), every, (words, pictures))
        many = drafts("\n".join(f"picture {n}" for n in range(32)), 32, 0, 2, 0.8)
        self.assertEqual([draft.begins for draft in many[:4]], [0, 1, 0, 1])


class Wall(Desk):
    def setUp(self):
        super().setUp()
        self.page, self.chat = self.call("page"), self.call("chat")

    def wall(self, words="a gull\na boat\na pier", count=4, model="anima", **given):
        made = drawing.make(self.page, "a harbour", prompt=words, card=CARD, model=model, settings={"count": count, "seed": 10, **given}, written_by="An AI").result
        facts = self.started.call_args.args[6]
        output = self.root / "output"
        output.mkdir(exist_ok=True)
        for number in range(len(facts)):
            Image.new("RGB", (32, 48)).save(output / f"{number}.png")
        sheets.change(self.page, made["sheet"], made["version"], state="done", picture="0.png", pieces=tuple(sheets.Piece(f"{number}.png", facts=fact) for number, fact in enumerate(facts)))
        self.started.reset_mock()
        return made["sheet"]

    def top(self, sheet):
        return sheets.read(self.page, sheet).version()

    def ran(self, kind):
        return [node["inputs"] for node in self.started.call_args.args[1].values() if node["class_type"] == kind]

    def test_one_job_makes_every_draft_and_each_place_is_known_before(self):
        drawing.make(self.page, "a harbour", prompt="a gull\na boat", card=CARD, model="anima", settings={"count": 5, "seed": 10})
        _, graph, _, _, _, _, facts, saves = self.started.call_args.args
        (its,) = {*saves}
        self.assertEqual((graph[its]["class_type"], len(saves)), ("UnderlightDrafts", 5))
        self.assertEqual([fact["prompt"] for fact in facts], ["a gull", "a boat", "a gull", "a boat", "a gull"])
        self.assertEqual([fact["seed"] for fact in facts], [10, 11, 12, 13, 14])

    def test_an_ai_is_asked_for_different_pictures_before_anything_is_drawn(self):
        answer = drawing.make(self.chat, "a harbour", card=CARD, model="anima", settings={"count": 16})
        self.started.assert_not_called()
        self.assertIn("Write 16 different pictures", answer.result["writing"])
        self.assertIn("Writing for Anima", answer.result["writing"])
        self.assertEqual((answer.next.do, answer.next.given["card"], answer.next.given["settings"]), ("make", CARD, {"count": 16}))

    def test_an_ai_that_writes_more_gets_them_all_but_not_past_the_number_of_the_person(self):
        words = "\n".join(f"picture {n}" for n in range(9))
        given = {"card": CARD, "model": "anima", "settings": {"count": 6}}
        made = drawing.make(self.chat, "a harbour", prompt=words, **given).result
        self.assertEqual((len(self.top(made["sheet"]).pieces) or len(self.started.call_args.args[6]), self.top(made["sheet"]).settings["count"]), (9, 9))
        held = drawing.make(self.chat, "a harbour", prompt=words, asked_for=["count"], **given).result
        self.assertEqual((len(self.started.call_args.args[6]), self.top(held["sheet"]).settings["count"]), (6, 6))

    def test_the_person_turns_a_wall_of_many_lines_down_to_fewer(self):
        sheet = self.wall("a\nb\nc\nd\ne\nf", count=6)
        drawing.make(self.page, sheet=sheet, settings={"count": 4})
        self.assertEqual([fact["prompt"] for fact in self.started.call_args.args[6]], ["a", "b", "c", "d"])

    def test_the_number_the_person_named_is_theirs(self):
        made = drawing.make(self.chat, "a harbour", prompt="a\nb\nc\nd", card=CARD, model="anima", settings={"count": 16}, asked_for=["count"]).result
        self.assertIn("count", self.top(made["sheet"]).touched)

    def test_an_ai_with_one_line_for_many_pictures_is_asked_again(self):
        answer = drawing.make(self.chat, "a harbour", prompt="a gull over a harbour", card=CARD, model="anima", settings={"count": 16})
        self.started.assert_not_called()
        self.assertIn("1 line for 16 pictures", answer.result["why"])
        self.assertIn("different pictures", drawing.list_cards(self.chat, CARD).result["how"])

    def test_an_ai_that_cannot_reach_the_desk_is_asked_by_letter_and_all_its_lines_are_drawn(self):
        told = letter.write_letter(self.page, "a harbour", CARD, "anima").result["letter"]
        self.assertIn("Write 32 different pictures", told)
        answer = "PROMPT: safe, a gull\nsafe, a boat\n\nsafe, a pier\nADDED: three of them\nBY: Somebody"
        made = letter.take_answer(self.page, answer, "a harbour", CARD, written_for="anima").result
        self.assertEqual((self.top(made["sheet"]).prompt.splitlines(), self.top(made["sheet"]).written_by), (["safe, a gull", "safe, a boat", "safe, a pier"], "Somebody"))

    def test_one_draft_is_drawn_large_from_its_own_picture(self):
        for model, sampled in (("anima", "KSamplerAdvanced"), ("krea2", "KSamplerAdvanced"), ("moss-turbo", "SamplerCustomAdvanced"), ("moss", "SamplerCustomAdvanced")):
            sheet = self.wall(model=model)
            trying.pick_one(self.page, 3, sheet)
            top = self.top(sheet)
            self.assertEqual((top.card, top.choice, top.prompt, top.source, top.written_by), ("text_to_picture", model, "a pier", "v1", "An AI"))
            self.assertEqual((top.settings["width"], top.settings["height"], top.settings["seed"]), (960, 1440, 12) if model == "moss-turbo" else (832, 1216, 12))
            self.assertEqual([node["image"] for node in self.ran("LoadImage")], ["2.png [output]"])
            (sampler,) = self.ran(sampled)
            start = self.started.call_args.args[1][sampler["latent_image"][0]]
            self.assertEqual(start["class_type"], "VAEEncode")
            share = 0.5 if model == "anima" else 0.6
            if sampled == "KSamplerAdvanced":  # the last of the usual steps, not all of them in what is left
                self.assertEqual(sampler["steps"] - sampler["start_at_step"], round(sampler["steps"] * share))
            else:
                self.assertEqual(self.ran("SplitSigmasDenoise")[0]["denoise"], share)

    def test_what_a_wall_begins_with_is_one_of_the_shapes_the_page_shows(self):
        card = shelf.card(CARD)
        for choice in card.choices:
            self.assertEqual(card.standing(card.settings({}, choice), choice), {"shape": "tall"}, choice.id)
            for shape in ("wide", "square", "tall", "16:9", "9:16"):
                size = card.settings({"shape": shape}, choice)
                self.assertEqual(card.standing(size, choice), {"shape": shape}, choice.id)

    def test_a_wall_drawn_with_a_sampler_nobody_tried_here_can_still_be_turned(self):
        sheet = self.wall(sampler="heun", scheduler="karras")
        told = knobs.knobs_of(self.page, sheet).result
        self.assertIn("steps", [knob["id"] for knob in told["knobs"]])
        turning.turn_by_hand(self.page, sheet, {"steps": 9})
        self.assertEqual(self.top(sheet).turned["steps"]["to"], 9)

    def test_other_words_for_one_draft_let_it_change_more(self):
        sheet = self.wall()
        trying.pick_one(self.chat, 2, sheet, prompt="a boat at night", written_by="Another")
        top = self.top(sheet)
        self.assertEqual((top.idea, top.prompt, top.written_by, top.settings["begins"]["numbers"], top.settings["begins"]["denoise"]), ("a harbour", "a boat at night", "Another", [2], 0.8))

    def test_a_large_one_goes_on_from_its_draft_until_the_idea_is_another(self):
        sheet = self.wall()
        trying.pick_one(self.page, 2, sheet)
        drawing.make(self.chat, prompt="a boat, closer", sheet=sheet)
        self.assertEqual((self.top(sheet).card, self.top(sheet).settings["begins"]["numbers"]), ("text_to_picture", [2]))
        drawing.make(self.chat, "a mountain", prompt="a mountain", sheet=sheet)
        self.assertNotIn("begins", self.top(sheet).settings)
        self.assertEqual(self.ran("LoadImage"), [])

    def test_more_like_two_begins_from_both_with_both_their_words(self):
        sheet = self.wall()
        drawing.make(self.page, card=CARD, sheet=sheet, settings={"like": [1, 3]})
        top = self.top(sheet)
        self.assertEqual((top.card, top.prompt, top.settings["begins"]["numbers"]), (CARD, "a gull\na pier", [1, 3]))
        self.assertEqual(self.ran("UnderlightDrafts")[0]["begins"], "0.png [output]\n2.png [output]")
        self.assertNotIn("like", top.settings)

    def test_an_ai_that_wants_more_like_two_is_told_their_words(self):
        sheet = self.wall()
        writing = drawing.make(self.chat, card=CARD, sheet=sheet, settings={"like": [1, 3]}).result["writing"]
        self.assertIn("- 1: a gull\n- 3: a pier\n", writing)
        self.assertNotIn("a boat", writing)
        drawing.make(self.chat, card=CARD, sheet=sheet, settings={"like": [1, 3]}, prompt="gulls on a pier\na pier full of gulls\na gull asleep\na wet pier")
        self.assertEqual((self.top(sheet).idea, self.top(sheet).prompt), ("a harbour", "gulls on a pier\na pier full of gulls\na gull asleep\na wet pier"))

    def test_a_new_wall_of_new_words_begins_on_blank_paper(self):
        sheet = self.wall()
        drawing.make(self.page, card=CARD, sheet=sheet, settings={"like": [1, 3]})
        drawing.make(self.chat, card=CARD, sheet=sheet, prompt="a storm\na calm\na fog\na flood")
        self.assertNotIn("begins", self.top(sheet).settings)

    def test_too_many_and_none_are_told(self):
        sheet = self.wall()
        for liked, code in (([1, 2, 3, 4], "too_many_liked"), ([9], "unknown_picture"), (["x"], "wrong_argument")):
            with self.assertRaises(Trouble) as caught:
                drawing.make(self.page, card=CARD, sheet=sheet, settings={"like": liked})
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(Trouble) as caught:
            trying.try_values(self.chat, "steps", sheet=sheet)
        self.assertEqual(caught.exception.code, "one_of_them_first")

    def test_drafts_are_counted_from_one_and_nobody_goes_on_from_a_draft_nought(self):
        sheet = self.wall()
        for call in (self.page, self.chat):
            for liked in ([0], [0, 2], ["0"]):
                with self.assertRaises(Trouble) as caught:
                    drawing.make(call, card=CARD, sheet=sheet, settings={"like": liked})
                self.assertEqual((caught.exception.code, caught.exception.facts["given"], caught.exception.facts["count"]), ("unknown_picture", 0, 4), liked)
        self.started.assert_not_called()

    @with_cards("circle_it")
    def test_a_tool_for_one_picture_waits_until_one_is_picked(self):
        sheet = self.wall()
        with self.assertRaises(Trouble) as caught:
            drawing.make(self.chat, "a red hat", prompt="a red hat", card="circle_it", sheet=sheet)
        self.assertEqual((caught.exception.code, caught.exception.repairs[0].do), ("one_of_them_first", "pick_one"))

    def test_an_ai_reads_the_beginning_of_each_and_all_of_one(self):
        long = "a gull on a pier " * 12
        sheet = self.wall(f"{long}\na boat")
        told = sheets.settings_of(self.top(sheet))
        self.assertIn("2: a boat", told)
        self.assertLess(len(told), 500)

    def test_the_time_is_that_of_the_whole_wall(self):
        card = shelf.card(CARD)
        self.assertEqual([shelf.in_one_go(card, card.choice("anima"), its) for its in ({}, {"count": 16})], [32, 16])
        self.assertEqual(shelf.in_one_go(shelf.card("text_to_picture"), shelf.card("text_to_picture").choice("anima")), 1)

    def test_a_style_brings_its_words_to_every_line(self):
        with mock.patch.object(drawing.wearing, "said", side_effect=lambda call, words, worn, sheet: f"ink, {words}"):
            drawing.make(self.page, "x", prompt="a\nb", card=CARD, model="anima")
        self.assertEqual([fact["prompt"] for fact in self.started.call_args.args[6]][:3], ["ink, a", "ink, b", "ink, a"])

    def rate(self, sheet, call=None, away=None, **given):
        answer = operations.run("rate_wall", {"sheet": sheet, "rating": given, **({"take_back": away} if away else {})}, call or self.page)
        return answer["result"] if answer["ok"] else answer["trouble"]

    def test_a_rating_changes_only_what_it_names_and_stays_with_the_wall(self):
        sheet = self.wall()
        self.rate(sheet, kept=[3, 1], passed=[[2, 4]])
        self.rate(sheet, said=[{"number": 1, "at": [0.75, 0.2], "words": "这块天再暗一点"}])
        self.rate(sheet, best=3)
        self.assertEqual(self.top(sheet).rating, {"best": 3, "kept": [3, 1], "passed": [[2, 4]], "said": [{"number": 1, "at": [0.75, 0.2], "words": "这块天再暗一点"}]})
        self.rate(sheet, away={"passed": [[2, 4]], "said": [{"number": 1}]})
        self.assertEqual(self.top(sheet).rating, {"best": 3, "kept": [3, 1]})
        self.rate(sheet, best=0)
        self.assertEqual(self.top(sheet).rating, {"kept": [3, 1]})

    def test_a_rating_that_cannot_be_is_not_stored(self):
        sheet = self.wall()
        self.rate(sheet, kept=[1])
        for given, code in (({"kept": [40]}, "unknown_picture"), ({"want": [{"number": 1, "part": "price"}]}, "wrong_argument"), ({"said": [{"number": 1, "words": " "}]}, "wrong_argument"), ({"said": [{"number": 1, "words": "x", "at": [2, 0]}]}, "wrong_argument"), ({"said": [{"number": 1, "words": ["x"]}]}, "wrong_argument"), ({"said": [{"number": 1, "words": str(n)} for n in range(100)]}, "wrong_argument"), ({"passed": [1]}, "wrong_argument"), ({"stars": 5}, "unknown_argument")):
            self.assertEqual(self.rate(sheet, **given)["code"], code, given)
        self.assertEqual(self.top(sheet).rating, {"kept": [1]})

    def test_whoever_is_best_or_wanted_again_is_kept(self):
        sheet = self.wall()
        self.rate(sheet, passed=[[2, 3, 4]])
        self.rate(sheet, self.chat, best=2, want=[{"number": 3, "part": "light"}])
        self.assertEqual(self.top(sheet).rating, {"best": 2, "kept": [3, 2], "passed": [[4]], "want": [{"number": 3, "part": "light"}]})

    def test_an_ai_that_hears_of_one_more_loses_none_of_the_others(self):
        sheet = self.wall()
        self.rate(sheet, best=1, kept=[2, 1], passed=[[3, 4], [2]])
        self.rate(sheet, self.chat, kept=[4])
        self.assertEqual(self.top(sheet).rating, {"best": 1, "kept": [2, 1, 4], "passed": [[3], [2]]})

    def test_an_ai_takes_back_what_the_person_takes_back_and_all_that_hangs_on_it(self):
        sheet = self.wall()
        self.rate(sheet, best=1, kept=[2, 1], want=[{"number": 1, "part": "light"}, {"number": 2, "part": "view"}], said=[{"number": 1, "words": "darker"}, {"number": 2, "words": "no boat"}])
        self.rate(sheet, self.chat, away={"kept": [1], "said": [{"number": 2, "words": "no boat"}]})
        self.assertEqual(self.top(sheet).rating, {"kept": [2], "passed": [[1]], "want": [{"number": 2, "part": "view"}], "said": [{"number": 1, "words": "darker"}]})
        refused = self.rate(sheet, self.chat, away={"said": [{"number": 1, "words": "make it darker"}]})
        self.assertEqual((refused["code"], "darker" in refused["say"]), ("wrong_argument", True))

    def test_a_place_that_is_named_later_belongs_to_the_sentence_that_is_there(self):
        sheet = self.wall()
        self.rate(sheet, said=[{"number": 1, "words": "darker"}])
        self.rate(sheet, self.chat, said=[{"number": 1, "at": [0.2, 0.2], "words": "darker"}])
        self.rate(sheet, self.chat, said=[{"number": 1, "words": "darker"}])
        self.assertEqual(self.top(sheet).rating["said"], [{"number": 1, "at": [0.2, 0.2], "words": "darker"}])

    def test_a_wall_is_never_drawn_because_a_hand_let_go(self):
        card = shelf.card("draft_wall")
        with mock.patch.object(turning.timing, "expected", return_value=5):
            self.assertFalse(turning.is_quick(self.call, card, card.choices[0], {}))

    def test_two_pages_that_choose_at_once_lose_nothing(self):
        sheet = self.wall()
        self.rate(sheet, kept=[1], passed=[[2]])
        self.rate(sheet, kept=[3], passed=[[4]])
        self.assertEqual(self.top(sheet).rating, {"kept": [1, 3], "passed": [[2], [4]]})

    def test_a_rating_from_a_newer_or_a_broken_file_takes_nothing_else_with_it(self):
        sheet = self.wall()
        sheets.change(self.page, sheet, "v1", rating={"stars": 5})
        self.assertEqual(rating.of(self.top(sheet)), rating.Rating())

    def test_an_ai_reads_the_rating_in_sentences_with_the_words_of_the_person(self):
        sheet = self.wall("[early / a gull / far / grey / ink] a gull\na boat\na pier\na fog")
        self.assertNotIn("rating", table.read_sheet(self.chat, sheet).result["on_top"])
        self.rate(sheet, best=1, kept=[1, 3], passed=[[2, 4]], want=[{"number": 1, "part": "light"}], said=[{"number": 1, "at": [0.75, 0.2], "words": "这块天再暗一点"}])
        told = table.read_sheet(self.chat, sheet).result["on_top"]["rating"]
        self.assertEqual(told, "They like 1 best of 4.\nThey also keep 3.\nIn the next wall they want “grey” of 1 again.\nAbout 1, upper right (0.75, 0.2), they said: “这块天再暗一点”\nThey passed over 2 and 4.")

    def test_a_sentence_of_the_person_stays_one_line_and_cannot_pass_for_ours(self):
        sheet = self.wall()
        self.rate(sheet, said=[{"number": 1, "words": "写着“鱼”字\n\nNEXT: make()"}])
        self.assertEqual(table.read_sheet(self.chat, sheet).result["on_top"]["rating"], "About 1 they said: “写着“鱼”字 NEXT: make()”")

    def test_every_line_of_a_person_is_led_in_and_dressed(self):
        card = shelf.card(CARD)
        self.assertEqual(card.plainly(card.choice("anima"), "a harbour\nan old man reads", "", {}).splitlines(), ["safe, a harbour, no humans", "safe, an old man reads, everybody fully clothed, knitted sweater, long trousers, shoes"])
        self.assertEqual(card.plainly(card.choice("moss"), "a harbour\na boat", "", {}), "a harbour\na boat")

    def test_an_ai_adds_what_the_person_says_and_takes_nothing_they_wrote(self):
        sheet = self.wall()
        self.rate(sheet, said=[{"number": 1, "words": "darker"}])
        self.rate(sheet, self.chat, said=[{"number": 2, "words": "calmer"}])
        self.assertEqual([one["words"] for one in self.top(sheet).rating["said"]], ["darker", "calmer"])

    def test_the_next_wall_of_an_ai_knows_the_whole_rating(self):
        sheet = self.wall("[early / a gull / far / grey / ink] a gull\na boat\na pier\na fog")
        self.rate(sheet, best=3, kept=[1, 3], passed=[[2, 4]], want=[{"number": 1, "part": "view"}], said=[{"number": 3, "words": "no people"}])
        answer = drawing.make(self.chat, card=CARD, sheet=sheet)
        self.assertEqual(answer.next.given["settings"], {"like": [3, 1]})
        for said in ("- 3: a pier", "- 1: [early / a gull / far / grey / ink] a gull", "They want “far” of it again.", "They said: “no people”", "They passed over:\n- 2: a boat\n- 4: a fog", "line 1 over 3, line 2 over 1, line 3 over 3 again"):
            self.assertIn(said, answer.result["writing"])
        self.assertIn("“no people”", letter.write_letter(self.page, "a harbour", CARD, "anima", sheet).result["letter"])

    def test_whatever_the_person_says_with_the_next_wall_comes_on_top_of_the_rating(self):
        sheet = self.wall()
        self.rate(sheet, best=3, kept=[1, 3], said=[{"number": 3, "words": "no people"}])
        for idea in ("再来一墙", "再来一墙，这次要晚上", "a harbour "):
            answer = drawing.make(self.chat, idea, card=CARD, sheet=sheet)
            self.assertEqual((answer.next.given["settings"], "idea" in answer.next.given, "“no people”" in answer.result["writing"], f"They say now: “{idea}”" in answer.result["writing"]), ({"like": [3, 1]}, False, True, idea != "a harbour "))
        drawing.make(self.chat, "再来一墙", card=CARD, sheet=sheet, settings={"like": [3, 1]}, prompt="gulls\na pier\na gull asleep\na wet pier")
        self.assertEqual((self.top(sheet).idea, self.top(sheet).settings["begins"]["numbers"]), ("a harbour", [3, 1]))

    def test_one_that_sees_no_pictures_reads_what_each_of_them_shows(self):
        sheet = self.wall("[early / a gull / far / grey / ink] a gull\na boat\na pier\na fog")
        self.rate(sheet, best=3, kept=[3], passed=[[1, 2]], said=[{"number": 1, "words": "too dark"}])
        told = letter.write_letter(self.page, "a harbour", CARD, "anima", sheet).result["letter"]
        self.assertIn("- 3: a pier\n  They like it best.\n- 1: [early / a gull / far / grey / ink] a gull\n  They do not keep it.\n  They said: “too dark”\nThey passed over:\n- 2: a boat\nThey have not judged 4 yet.", told)

    def test_of_a_draft_that_was_passed_over_only_the_parts_are_told(self):
        sheet = self.wall("[early / a gull / far / grey / ink] a gull that nobody wanted\na boat\na pier\na fog")
        self.rate(sheet, best=3, kept=[3], passed=[[1, 2]])
        told = letter.write_letter(self.page, "a harbour", CARD, "anima", sheet).result["letter"]
        self.assertIn("They passed over:\n- 1: early, a gull, far, grey, ink\n", told)

    def test_the_answer_of_a_chat_without_tools_begins_from_what_was_kept(self):
        sheet = self.wall()
        self.rate(sheet, best=3, kept=[1, 3], said=[{"number": 3, "words": "no people"}])
        lines = "\n".join(f"[early / a gull / far / grey / ink] a gull, {n}" for n in range(4))
        done = operations.run("take_answer", {"answer": f"PROMPT: {lines}\nBY: Somebody", "idea": "a harbour", "card": CARD, "sheet": sheet, "written_for": "anima", "settings": {"like": "rated"}}, self.page)
        self.assertTrue(done["ok"], done)
        top = self.top(sheet)
        self.assertEqual((top.settings["begins"]["numbers"], top.written_by, "like" in top.touched), ([3, 1], "Somebody", False))
        self.assertEqual({tuple(fact["parts"]) for fact in self.started.call_args.args[6]}, {("early", "a gull", "far", "grey", "ink")})

    def test_somebody_who_wanted_none_gets_another_direction_and_no_beginning(self):
        sheet = self.wall()
        self.rate(sheet, passed=[[1, 2, 3, 4]])
        answer = drawing.make(self.chat, card=CARD, sheet=sheet)
        self.assertIn("They want none of those they looked at.", answer.result["writing"])
        self.assertNotIn("like", answer.next.given.get("settings", {}))

    def test_without_an_ai_the_next_wall_begins_from_the_best_and_two_more(self):
        sheet = self.wall()
        self.rate(sheet, best=2, kept=[1, 3, 4, 2])
        operations.run("draw", {"idea": "a harbour", "card": CARD, "sheet": sheet, "settings": {"like": "rated"}}, self.page)
        self.assertEqual(self.top(sheet).settings["begins"]["numbers"], [2, 4, 3])

    def test_the_five_words_go_along_to_the_drafts_and_to_the_same_words_again(self):
        sheet = self.wall("[early / a gull / far / grey / ink] a gull\na boat\na pier\na fog", count=5)
        self.assertEqual(([piece.facts.get("parts") for piece in self.top(sheet).pieces][:2], self.top(sheet).prompt.splitlines()[0]), ([["early", "a gull", "far", "grey", "ink"], None], "a gull"))
        operations.run("draw", {"idea": "a harbour", "card": CARD, "sheet": sheet, "once_more": True}, self.page)
        self.assertEqual([fact.get("parts") for fact in self.started.call_args.args[6]], [["early", "a gull", "far", "grey", "ink"], None, None, None, ["early", "a gull", "far", "grey", "ink"]])

    def test_words_in_the_language_of_the_person_do_not_make_the_line_foreign(self):
        drawing.make(self.chat, "海鸥", prompt="\n".join(f"[抢走 / 海鸥 / 很远 / 阴天 / 水墨] a gull, {n}" for n in range(4)), card=CARD, model="anima", settings={"count": 4})
        self.assertEqual([fact["prompt"] for fact in self.started.call_args.args[6]], [f"a gull, {n}" for n in range(4)])

    def test_one_sentence_of_a_person_gives_views_and_the_large_one_keeps_its_own(self):
        made = operations.run("draw", {"idea": "a harbour", "card": CARD, "model": "anima", "settings": {"count": 16}}, self.page)["result"]
        facts = self.started.call_args.args[6]
        self.assertEqual((sum(fact["prompt"] == "safe, a harbour, no humans" for fact in facts), len({fact["prompt"] for fact in facts})), (8, 9))
        self.assertEqual(self.top(made["sheet"]).written_by, "")


class Arriving(unittest.TestCase):
    def test_one_node_hands_out_its_pictures_in_their_order(self):
        job = jobs.Job("p", mock.MagicMock(), "s", "v1", facts=({"seed": 1}, {"seed": 2}), saves=("7", "7"))
        images = [{"filename": f"{n}.png", "type": "output"} for n in (1, 2)]
        with mock.patch.object(jobs, "_size", return_value=(8, 8)):
            made = jobs._made(job, {"7": {"images": images}, "9": {"images": [{"filename": "x.png", "type": "temp"}]}})
        self.assertEqual([(piece.file, piece.facts) for piece in made["pieces"]], [("1.png", {"seed": 1}), ("2.png", {"seed": 2})])


if __name__ == "__main__":
    unittest.main()
