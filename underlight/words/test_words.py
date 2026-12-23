import json
import unittest
from pathlib import Path

from underlight.words import BY, NODE, PLAIN, is_foreign, language
from underlight.words.arriving import as_drawn
from underlight.words.english import NotUnderstood, goes_on, in_english
from underlight.words.reading import known_words, names
from underlight.words.unsure import unsure

HERE = Path(__file__).parent


def answers(*said):
    """A model that gives these answers one after the other, and what it was asked."""
    left, asked = [*said], []

    def ask(prompt, most):
        asked.append(prompt)
        return left.pop(0) if len(left) > 1 else left[0]

    return ask, asked


class Reading(unittest.TestCase):
    def test_letters_to_be_drawn_are_not_foreign_words(self):
        for words, foreign in {"a sign that says 「早安」": False, 'a sign with "猫"': False, "雨": True, "a cat, 糖葫芦": True, "émigré café": False, "ﾈｺ": True}.items():
            self.assertEqual(is_foreign(words), foreign, words)

    def test_the_language_is_that_of_the_sentence_and_not_of_the_sign(self):
        for words, its in {"下雨的晚上": "zh", "写着「おはよう」的招牌": "zh", "雨の夜": "ja", "비 오는 밤": "ko", "看板에 고양이": "ko", "猫": "zh", "夕立": "ja", "夜市": "zh"}.items():
            self.assertEqual(language(words), its, words)

    def test_the_longest_known_word_counts(self):
        self.assertEqual(known_words("狐の面をつけた巫女"), [("狐の面", "fox mask"), ("巫女", "shrine maiden")])
        self.assertEqual(known_words("下雨的晚上，龙猫"), [("下雨", "rain"), ("晚上", "night"), ("龙猫", "Totoro")])

    def test_traditional_chinese_finds_the_same_words(self):
        self.assertEqual(known_words("雜貨店前的龍貓跳廣場舞"), [("雜貨店前", "in front of the small grocery shop"), ("龍貓", "Totoro"), ("跳廣場舞", "dancing together in a public square")])

    def test_where_a_thing_is_belongs_to_the_thing(self):
        for words, place in {
            "雪の上で眠る狐": ("雪の上", "on the snow"), "箱の中を見る": ("箱の中", "in the box"), "我在桌子下面": ("桌子下面", "under the table"), "一只蹲在水坑边的猫": ("水坑边", "beside the puddle"),
            "집 앞에서": ("집 앞", "in front of the house"), "清水寺の前で": ("清水寺の前", "in front of Kiyomizu temple"),
        }.items():
            self.assertIn(place, known_words(words), words)
        for words in ("小熊穿上衣服", "夏の前の朝", "狗跑下山", "晚上下雨后"):
            self.assertFalse([its for _, its in known_words(words) if its.startswith(("on ", "in ", "under ", "behind "))], words)

    def test_one_syllable_of_korean_counts_only_as_a_word(self):
        self.assertEqual(known_words("비가 오고 용이 산에"), [("비가 오", "raining"), ("용", "dragon"), ("산", "mountain")])
        self.assertEqual(known_words("비밀 용기 산업"), [])

    def test_one_sign_in_a_japanese_name_or_a_longer_word_is_not_that_word(self):
        self.assertEqual(known_words("千夏が列車を待つ"), [("千夏", "Chinatsu"), ("列車", "train"), ("待つ", "waiting")])
        self.assertEqual(known_words("夏の海"), [("夏", "summer"), ("海", "sea")])

    def test_names_of_people_are_read_and_not_guessed(self):
        for words, people in {
            "陈默修一台旧收音机": ["Chen Mo"], "陳默在喝茶": ["Chen Mo"], "王小美在海边": ["Wang Xiaomei"], "猫和张晓明": ["Zhang Xiaoming"], "小红和小明在下棋": ["Xiaohong", "Xiaoming"],
            "田中千夏さんと猫": ["Tanaka Chinatsu"], "小林君が走る": ["Kobayashi"], "ハルカとミク": ["Haruka", "Miku"], "김민수가 비 오는 날": ["Kim Minsu"], "수진이가 고양이와": ["Sujin"],
        }.items():
            self.assertEqual([english for _, english in names(words)], people, words)

    def test_a_word_that_looks_like_a_name_is_none(self):
        for words in ("王子和公主", "孙女", "朱红色的门", "韩国的街道", "高明的医生", "胡萝卜", "小红花", "小雨", "夏の海", "スイカ", "지우개", "서울"):
            self.assertEqual(names(words), [], words)

    def test_every_list_is_in_plain_english(self):
        for language_ in ("zh", "ja", "ko"):
            for word, english in json.loads((HERE / "known" / f"{language_}.json").read_text(encoding="utf-8")).items():
                self.assertTrue(is_foreign(word) and not is_foreign(english) and english.strip() == english and english, word)
            for idea, english in json.loads((HERE / "shots.json").read_text(encoding="utf-8"))[language_]:
                self.assertEqual((language(idea), is_foreign(english)), (language_, False), idea)


class English(unittest.TestCase):
    def test_a_thing_comes_back_to_the_place_where_it_was(self):
        for words, given, wanted in (
            ("白い狐が雪の上で眠っている", "A white fox sleeps under the snow", "A white fox sleeps on the snow"), ("一只黑猫蹲在古井边", "A black cat crouches in an old well", "A black cat crouches beside an old well"),
            ("숲속 오두막 앞에서 기타를 치는 곰", "A bear playing the guitar in a wooden cabin in the forest", "A bear playing the guitar in front of a wooden cabin in the forest"),
            ("机の上の猫", "A cat on a desk", "A cat on a desk"),
        ):
            self.assertEqual(self.said(words, given)[0], wanted)

    def said(self, words, *given):
        ask, asked = answers(*given)
        return in_english(words, ask), asked

    def test_the_first_good_answer_is_taken_with_its_line_only(self):
        said, asked = self.said("雨夜的书店", " A bookshop on a rainy night\n\nIdea: 猫\nEnglish: A cat")
        self.assertEqual((said, len(asked)), ("A bookshop on a rainy night", 1))
        self.assertTrue(asked[0].endswith("Idea: 雨夜的书店\nWords: 雨夜 = rainy night; 书店 = bookshop\nEnglish:"))

    def test_an_example_of_the_same_language_is_shown(self):
        for words, sign in {"巨大な船": "巫女が", "커다란 배": "골목에서", "大船": "竹林"}.items():
            _, asked = self.said(words, " A giant large boat\n")
            self.assertIn(sign, asked[0])

    def test_lettering_comes_through_letter_for_letter(self):
        for answer in (' A poster with the words "Good morning"\n', " A poster\n", ' A poster with the words "早安"\n'):
            self.assertEqual(self.said("一张海报写着「早安」", answer)[0], 'A poster with the words "早安"' if '"' in answer else 'A poster, with the words "早安"')

    def test_numbers_and_names_have_to_be_there(self):
        for words, bad, good in (("3 只猫", "Cats", "Three cats"), ("Mia 在画画", "A girl drawing a picture", "Mia is drawing a picture"), ("12 个苹果", "Apples", "12 apples")):
            self.assertEqual(self.said(words, f" {bad}\n", f" {good}\n")[0], good)

    def test_what_is_empty_endless_repeated_foreign_or_copied_is_never_used(self):
        endless = " a house" + " and a house by a hill near the sea with a tree" * 20
        round_and_round = " A cat on a roof, a cat on a roof, a cat on a roof\n"
        for bad in ("", " \n", endless, round_and_round, " 一只猫\n", " A penguin drawn as an astronaut\n"):
            with self.assertRaises(NotUnderstood, msg=bad[:40]):
                self.said("山坡上的房子", bad)

    def test_an_answer_that_lost_a_known_word_is_asked_for_again_and_the_fullest_one_wins(self):
        said, asked = self.said("戴围巾的水獭", " An otter\n", " An otter wearing a scarf\n")
        self.assertEqual((said, len(asked)), ("An otter wearing a scarf", 2))
        self.assertIn("Idea: 戴 scarf 的水獭\n", asked[1])
        self.assertEqual(self.said("戴围巾的水獭", " An otter\n", " A thing\n")[0], "An otter, scarf")

    def test_a_describing_word_that_was_lost_goes_to_its_thing_without_asking_again(self):
        for words, answer, good in (
            ("胖橘猫趴在窗台上", "An orange cat lies on a windowsill", "A fat orange cat lies on a windowsill"), ("面馆门口的木桌子", "A table in front of a noodle shop door", "A wooden table in front of a noodle shop door"),
            ("雪の上の白いキツネ", "A fox in the snow", "A white fox in the snow"), ("파란 우산을 든 소녀", "A girl holding an umbrella", "A girl holding a blue umbrella"),
        ):
            said, asked = self.said(words, f" {answer}\n")
            self.assertEqual((said, len(asked)), (good, 1), words)

    def test_a_time_or_a_weather_that_was_lost_goes_to_the_end(self):
        said, asked = self.said("清晨，穿雨衣的猫在小雨里", " A cat in a raincoat\n")
        self.assertEqual((said, len(asked)), ("A cat in a raincoat, early morning, light rain", 1))

    def test_small_slips_of_the_encoder_are_set_right(self):
        for words, answer, good in (
            ("给橘猫撑伞", "Holding an umbrella to soak an orange cat", "Holding an umbrella over an orange cat"), ("黒板に「本日」と書いてある", 'A blackboard reads "Today" with the words "ある"', 'A blackboard reads "本日"'),
            ("周一早上的地铁", "A subway in the morning", "A subway in the morning, Monday morning"), ("빨간 목도리를 한 강아지", "A puppy", "A puppy, red scarf"),
        ):
            self.assertEqual(self.said(words, f" {answer}\n")[0], good)

    def test_people_who_each_do_something_are_put_into_english_one_after_the_other(self):
        said, asked = self.said("爷爷在下棋，妈妈在唱歌", " Grandfather is playing Chinese chess\n", " Mother is singing\n")
        self.assertEqual((said, len(asked)), ("Grandfather is playing Chinese chess, mother is singing", 2))

    def test_letters_without_a_known_word_are_not_made_into_a_picture(self):
        for words in ("啊呜咕噜叽里呱啦嘎嘣脆噗噗", "あぱぱぱ ふにゃふにゃ ぬぬぬ", "ㅁㄴㅇㄹ 뷁숑 ㅋㅋㅋㅋ"):
            ask, asked = answers(" A cute little dog\n")
            with self.assertRaises(NotUnderstood, msg=words):
                in_english(words, ask)
            self.assertEqual(asked, [])
        self.assertEqual(self.said("고양이 ㅋㅋㅋㅋ", " A cat\n")[0], "A cat")

    def test_what_our_lists_do_not_know_is_named(self):
        for words, named in {"爷爷在吃螺旋藻": ["螺旋藻"], "おばあさんと鵺": [], "森の中の螺鈿細工": ["螺鈿細工"], "할머니와 곤드레밥": ["곤드레밥"], "一只胖橘猫趴在窗台上": [], "兩個太空人在月球上": []}.items():
            self.assertEqual(unsure(words), named, words)

    def test_a_name_has_to_come_through_whole(self):
        self.assertEqual(self.said("陈默在喝茶", " Chen Mei is drinking tea\n", " Chen Mo is drinking tea\n")[0], "Chen Mo is drinking tea")

    def test_another_form_of_a_word_is_the_same_word(self):
        for words, answer in {"坐在屋顶上": "Someone sits on a roof", "骑马的人": "Someone rides a horse", "奔跑的狗": "A dog runs", "挥手": "Someone waves", "游泳": "Someone swims", "小狗": "Puppies", "书店": "A bookstore"}.items():
            said, asked = self.said(f"{words}吧", f" {answer}\n")
            self.assertEqual((said, len(asked)), (answer, 1), words)

    def test_a_thing_out_of_the_examples_that_nobody_asked_for_is_not_wanted(self):
        self.assertEqual(self.said("소파 옆에 의자", " A chair on a penguin beside a sofa\n", " A chair beside a sofa\n")[0], "A chair beside a sofa")

    def test_english_passes_by_and_only_the_rest_of_a_mixed_sentence_is_put_into_it(self):
        ask, asked = answers(" x\n")
        self.assertEqual(in_english('a cat, "早安" on a sign', ask), 'a cat, "早安" on a sign')
        self.assertEqual(asked, [])
        self.assertEqual(self.said("a girl eating 西瓜 on a red bench", " x\n")[0], "a girl eating watermelon on a red bench")
        self.assertEqual(self.said("a girl under 银杏 trees", " x\n")[0], "a girl under ginkgo trees")

    def test_a_sentence_inside_another_begins_small_and_a_name_does_not(self):
        for english, inside in {"A house": "a house", "Slumped on a train": "slumped on a train", "Mia is here": "Mia is here", "Hatsune Miku": "Hatsune Miku", "NASA": "NASA"}.items():
            self.assertEqual(goes_on(english), inside)

    def test_a_word_alone_gets_its_article_and_never_becomes_another_word(self):
        self.assertEqual(self.said("냥이", " A cat\n")[0], "A cat")
        self.assertEqual(self.said("水母", " A sea cucumber\n")[0], "jellyfish")
        self.assertEqual(self.said("水母", " \n")[0], "jellyfish")

    def test_the_baby_of_an_animal_is_a_baby_animal(self):
        self.assertEqual(self.said("在温室里睡觉的小家伙", " A dragon's baby sleeping in a greenhouse\n")[0], "A baby dragon sleeping in a greenhouse")
        self.assertEqual(self.said("在温室里睡觉的小家伙", " A woman's baby sleeping in a greenhouse\n")[0], "A woman's baby sleeping in a greenhouse")

    def test_a_long_text_goes_sentence_by_sentence(self):
        said, asked = self.said("山坡上有一座很大的房子。" * 9, " A house on a hill\n")
        self.assertEqual((said, len(asked)), ("A house on a hill. A house on a hill.", 2))


class Arriving(unittest.TestCase):
    def test_the_graph_the_document_and_the_facts_hold_the_english_and_no_node_of_ours(self):
        graph = {"1": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": "safe, 雨"}}, "2": {"class_type": NODE, "inputs": {"words": ["1", 0], "clip": ["3", 0], "sentence": "雨"}}}
        document = {"workflow": {"nodes": [{"widgets_values": ["safe, 雨"]}], "extra": {"underlight": {"idea": "雨", "prompt": "safe, 雨", "written_by": "", "wrote": "x"}}}}
        now = {"safe, 雨": "safe, rain"}
        same = as_drawn(graph, now, "2")
        as_drawn(document, now, "2")
        self.assertIs(same, graph)
        self.assertEqual(graph, {"1": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": "safe, rain"}}, "2": {"class_type": PLAIN, "inputs": {"words": ["1", 0]}}})
        self.assertEqual(document["workflow"]["nodes"][0]["widgets_values"], ["safe, rain"])
        self.assertEqual(document["workflow"]["extra"]["underlight"], {"idea": "雨", "prompt": "safe, rain", "written_by": BY, "wrote": ""})

    def test_the_sentence_of_the_person_stays_when_it_is_the_whole_prompt(self):
        self.assertEqual(as_drawn({"idea": "雨", "prompt": "雨", "written_by": ""}, {"雨": "rain"}, "2"), {"idea": "雨", "prompt": "rain", "written_by": BY})


if __name__ == "__main__":
    unittest.main()
