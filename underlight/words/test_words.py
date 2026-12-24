import json
import unittest
from pathlib import Path

from underlight.words import BY, NODE, PLAIN, is_foreign, language, surely_foreign
from underlight.words.arriving import as_drawn, lines, unread
from underlight.words.english import NotUnderstood, goes_on, in_english, unsure
from underlight.words.reading import LETTERING, is_mostly_english, known_words, names, perhaps_foreign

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

    def test_every_script_but_the_latin_one_is_foreign(self):
        for words in ("рыжая лиса спит в снегу", "قطة سوداء على السطح", "แมวสีดำ", "एक बूढ़ा आदमी", "כלב רץ על החוף", "μια γάτα στη στέγη", "ծեր ձկնորս", "შავი კატა", "a girl with a самовар"):
            self.assertTrue(is_foreign(words), words)
            self.assertEqual(language(words), "other", words)
        for words in ("a cat (・ω・)", "Ω on a door", "½ moon, 5² metres", "Dvořák in a café, crème brûlée", "ﬁre", "no. № 5", "Ｂａｒ"):
            self.assertFalse(is_foreign(words), words)

    def test_latin_letters_may_be_another_language(self):
        for words in ("un gato negro duerme en el tejado", "faro en la tormenta", "Leuchtturm im Sturm", "une fille avec un parapluie rouge", "seorang gadis dengan payung merah di tengah hujan", "kırmızı şemsiyeli bir kız", "chat noir, toit, pleine lune", 'ein Schild mit "Achtung"'):
            self.assertTrue(perhaps_foreign(words), words)
        for words in ("a red fox asleep in the snow", "1girl, solo, school uniform, sitting by the window", "Rem from Re:Zero", "dog", "cat sleeping", "make him smile", "let them wink", "", "a sign with \"una casa con jardín\"", "雨夜的橘猫"):
            self.assertFalse(perhaps_foreign(words), words)

    def test_what_is_mostly_english_is_counted_in_words(self):
        for words, mostly in {"a girl with a самовар": True, "Mia рисует кошку": False, "Hatsune Miku на крыше": False, "a girl eating 西瓜 on a red bench": True}.items():
            self.assertEqual(is_mostly_english(words), mostly, words)

    def test_the_language_is_that_of_the_sentence_and_not_of_the_sign(self):
        for words, its in {"下雨的晚上": "zh", "写着「おはよう」的招牌": "zh", "雨の夜": "ja", "비 오는 밤": "ko", "看板에 고양이": "ko", "猫": "zh", "夕立": "ja", "夜市": "zh"}.items():
            self.assertEqual(language(words), its, words)

    def test_the_longest_known_word_counts(self):
        self.assertEqual(known_words("狐の面をつけた巫女"), [("狐の面", "fox mask"), ("巫女", "shrine maiden")])
        self.assertEqual(known_words("下雨的晚上，龙猫"), [("下雨", "rain"), ("晚上", "night"), ("龙猫", "Totoro")])

    def test_traditional_chinese_finds_the_same_words(self):
        self.assertEqual(known_words("雜貨店前的龍貓跳廣場舞"), [("雜貨店前", "in front of the small grocery shop"), ("龍貓", "Totoro"), ("跳廣場舞", "dancing together in a public square")])

    def test_the_signs_that_are_used_in_taiwan_find_the_same_words(self):
        for words, known in {
            "老闆": "shop owner", "手錶": "wristwatch", "颱風": "typhoon", "殭屍": "zombie", "遊樂園": "amusement park", "盪鞦韆": "on a swing", "髒兮兮": "dirty", "姊姊": "older sister", "抽菸": "smoking a cigarette", "刺蝟": "hedgehog",
            "鬱金香": "tulips", "餵貓": "feeding a cat", "摺紙": "origami", "檯燈": "desk lamp", "蕃茄": "tomato", "許願": "making a wish", "大嬸": "middle-aged woman",
        }.items():
            self.assertEqual(known_words(words), [(words, known)], words)

    def test_every_sign_of_the_chinese_list_is_there_in_both_forms(self):
        _, simple = (HERE / "traditional.txt").read_text(encoding="utf-8").split()
        signs = {sign for word in json.loads((HERE / "known" / "zh.json").read_text(encoding="utf-8")) for sign in word if "\u3400" <= sign <= "\u9fff"}
        self.assertEqual([sign for sign in sorted(signs - {*simple}) if not sign.encode("big5", "ignore")], [], "no computer in Taiwan writes these")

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

    def test_what_counts_things_behind_a_number_is_no_thing(self):
        for words, known in {
            "3本の木": ["tree"], "2羽の鳥": ["bird"], "１２月の街": ["city"], "本と木": ["book", "tree"], "사과 3개": ["apple"], "사과 3 개": ["apple"], "두 개의 달": ["moon"], "초 여러 개": ["several"],
            "개 두 마리": ["dog", "two"], "하얀 개": ["white", "dog"], "두 개구리": ["frog"],
        }.items():
            self.assertEqual([english for _, english in known_words(words)], known, words)

    def test_names_of_people_are_read_and_not_guessed(self):
        for words, people in {
            "陈默修一台旧收音机": ["Chen Mo"], "陳默在喝茶": ["Chen Mo"], "王小美在海边": ["Wang Xiaomei"], "猫和张晓明": ["Zhang Xiaoming"], "小红和小明在下棋": ["Xiaohong", "Xiaoming"],
            "田中千夏さんと猫": ["Tanaka Chinatsu"], "小林君が走る": ["Kobayashi"], "ハルカとミク": ["Haruka", "Miku"], "김민수가 비 오는 날": ["Kim Minsu"], "수진이가 고양이와": ["Sujin"],
        }.items():
            self.assertEqual([english for _, english in names(words)], people, words)

    def test_a_word_that_looks_like_a_name_is_none(self):
        for words in ("王子和公主", "孙女", "朱红色的门", "韩国的街道", "高明的医生", "胡萝卜", "小红花", "小雨", "夏の海", "スイカ", "지우개", "서울"):
            self.assertEqual(names(words), [], words)

    def test_a_name_somebody_is_called_by_is_read_too(self):
        for words, people in {"ゆきちゃんが傘さしてて": ["Yuki"], "しょうたくんと犬": ["Shota"], "ケンくんが走る": ["Ken"], "隣のおばあちゃん": [], "赤ちゃん": [], "ワンちゃん": [], "我家老王在抽烟": ["Lao Wang"], "小美和小李": ["Xiaomei", "Xiaoli"], "小王子": [], "小美女": []}.items():
            self.assertEqual([english for _, english in names(words)], people, words)

    def test_what_is_said_to_be_missing_is_no_thing_to_draw(self):
        for words, absent in {
            "우산 없이 멍때리는 알바생": ("우산 없이", "no umbrella"), "안경 안 쓴 소년": ("안경 안 쓴", "no glasses"), "没打伞的女孩": ("没打伞", "not holding an umbrella"), "沒帶傘的外賣員": ("沒帶傘", "no umbrella"), "不下雨的沙漠": ("不下雨", "no rain"),
            "傘なしで歩く少年": ("傘なし", "no umbrella"), "傘をささずに歩く少女": ("傘をささずに", "not holding an umbrella"), "帽子をかぶらない男": ("帽子をかぶらない", "no hat"),
        }.items():
            self.assertIn(absent, known_words(words), words)
        for words in ("沉没的船", "不锈钢锅", "看不见的城市", "果てしない空"):
            self.assertFalse([its for _, its in known_words(words) if its.startswith(("no ", "not "))], words)

    def test_a_longer_word_goes_before_the_one_inside_it(self):
        self.assertIn(("男朋友", "boyfriend"), known_words("后面她男朋友累成狗"))
        self.assertIn(("后面", "in the background"), known_words("小美在前面自拍，后面她男朋友累成狗"))
        self.assertIn(("ガン見", "staring hard"), known_words("柴犬がガン見"))
        self.assertIn(("JK", "girl in a school uniform"), known_words("寝落ちしたJK"))

    def test_another_language_in_latin_letters_is_only_sure_with_small_words_of_its_own(self):
        for words in ("Paco pinta la pared y su hermana le echa agua", "une fille avec un parapluie rouge", "ein Mann mit Hut und eine Katze", "рыжая лиса", "雨"):
            self.assertTrue(surely_foreign(words), words)
        for words in ("kirby inhaling waddle dee", "Hatsune Miku", "asuka langley soryu, plugsuit, entry plug", "a cat in the rain", "samurai jack, ukiyo-e"):
            self.assertFalse(surely_foreign(words), words)

    def test_every_list_is_in_plain_english(self):
        for language_ in ("zh", "ja", "ko"):
            for word, english in json.loads((HERE / "known" / f"{language_}.json").read_text(encoding="utf-8")).items():
                self.assertTrue((is_foreign(word) or word.isupper()) and not is_foreign(english) and english.strip() == english and english, word)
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

    def test_an_apostrophe_is_no_quotation_mark(self):
        for words, answer, good in (
            ("女孩的帽子上写着「早安」", 'A girl\'s hat with the words "Good morning"', 'A girl\'s hat with the words "早安"'), ("写着「早安」的牌子和女孩的猫", 'A sign that says "Good morning" and the girl\'s cat', 'A sign that says "早安" and the girl\'s cat'),
            ("牌子上写着「早安」", "A sign with the words 'Good morning'", 'A sign with the words "早安"'),
        ):
            said, asked = self.said(words, f" {answer}\n")
            self.assertEqual((said, len(asked)), (good, 1), words)

    def test_lettering_without_marks_comes_through_too_and_only_once(self):
        for words, answer in (("牌子上写着营业中", 'A sign with the words "Open" reads, "营业中"'), ("牌子上写着营业中", 'A sign that says "营业中"'), ("営業中と書かれた看板", 'A sign that says "Open"'), ("영업중이라고 적힌 간판", "A sign")):
            said = self.said(words, f" {answer}\n")[0]
            self.assertEqual(len(LETTERING.findall(said)), 1, said)
            self.assertIn(LETTERING.search(words)[0], said)

    def test_numbers_and_names_have_to_be_there(self):
        for words, bad, good in (("3 只猫", "Cats", "Three cats"), ("Mia 在画画", "A girl drawing a picture", "Mia is drawing a picture"), ("12 个苹果", "Apples", "12 apples")):
            self.assertEqual(self.said(words, f" {bad}\n", f" {good}\n")[0], good)

    def test_a_number_may_stand_there_as_a_month_a_decade_an_age_or_a_word(self):
        for words, good in {
            "80年代的街道": "A street in the 1980s", "90년대 거리": "A street in the nineties", "1980年代の街": "A city in the eighties", "12月的街道": "A street in December", "5月的花园": "A garden in May", "15歳の少女": "A fifteen-year-old girl",
            "25岁的女人": "A twenty-five-year-old woman", "100只猫": "A hundred cats", "1000只猫": "1,000 cats", "3階の窓": "A third floor window",
        }.items():
            said, asked = self.said(words, f" {good}\n")
            self.assertEqual((said, len(asked)), (good, 1), words)
        for words, bad in {"80年代的街道": "A street in the 1970s", "25岁的女人": "A twenty-year-old woman"}.items():
            with self.assertRaises(NotUnderstood, msg=words):
                self.said(words, f" {bad}\n")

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
        said, asked = self.said("할아버지는 장기 두고 할머니는 뒤에서 부채질해 줌", " Grandfather is playing Korean chess\n", " The grandmother fanned from behind\n")
        self.assertEqual((said, len(asked)), ("Grandfather is playing Korean chess, the grandmother fanned from behind", 2))
        self.assertEqual(len(self.said("はるとくんが泣いてて、お姉ちゃんが頭をなでてる", " Haruto is crying, and his older sister is stroking his head\n")[1]), 1, "said together it is clear whose head it is")
        self.assertEqual(len(self.said("여동생은 폰만 보고 있음", " A little sister is looking only at a phone\n")[1]), 1)

    def test_a_clause_of_english_or_of_lettering_stays_as_it_is_among_the_others(self):
        for words, given, good in (
            ("一个女孩在看书，一个男孩在喝茶，masterpiece", (" A girl is reading\n", " A boy is drinking tea\n"), "A girl is reading, a boy is drinking tea, masterpiece"),
            ("海报，「晚安」，月亮", (" \n", " \n", " A poster\n", " The moon\n"), 'A poster, "晚安", the moon'), ("女の子が笑う、男の子が泣く、🌙", (" A girl is laughing\n", " A boy is crying\n"), "A girl is laughing, a boy is crying, 🌙"),
        ):
            self.assertEqual(self.said(words, *given)[0], good)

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

    def test_a_thing_the_sentence_does_not_speak_of_is_asked_for_again_and_named(self):
        said, asked = self.said("隣で柴犬が寝ている", " A Shiba Inu sleeps beside a gun\n", " A Shiba Inu sleeps beside somebody\n")
        self.assertEqual((said, len(asked)), ("A Shiba Inu sleeps beside somebody", 2))
        self.assertEqual(unsure("隣で柴犬が寝ている", "safe, A Shiba Inu sleeps beside a gun"), ["gun"])
        self.assertEqual(unsure("我家老王在阳台", "My father on the balcony"), ["father"])
        self.assertEqual(unsure("大叔靠着门睡着了", "A middle-aged man asleep leaning on the door"), [])
        self.assertEqual(unsure("一只黑猫蹲在古井边", "A black cat crouches beside an old well"), [])

    def test_what_is_missing_is_never_put_into_the_picture(self):
        self.assertEqual(self.said("우산 없이 멍때리는 알바생", " A young part-time clerk stares into space\n")[0], "A young part-time clerk stares into space")
        said, asked = self.said("没打伞的女孩", " A girl holding an umbrella\n", " A girl without an umbrella\n")
        self.assertEqual((said, len(asked)), ("A girl without an umbrella", 2))
        for words, good in {"没打伞的女孩站在雨里": "A girl not holding an umbrella stands in the rain", "가방 없는 오소리잡이": "A badger hunter without a bag"}.items():
            said, asked = self.said(words, f" {good}\n", " No bag\n")
            self.assertEqual((said, len(asked)), (good, 1), words)

    def test_a_name_in_a_language_with_latin_letters_has_to_come_through(self):
        said, asked = self.said("mi abuela Lupita haciendo tortillas en la cocina", " Catalan\n", " a = b\n", " My grandmother making tortillas\n", " Grandmother Lupita making tortillas\n")
        self.assertEqual((said, len(asked)), ("Grandmother Lupita making tortillas", 4))
        self.assertEqual(self.said("el gato le tiró el café a don Ramón", " Catalan\n", " a = b\n", " The cat threw coffee at Don Ramon\n", " x\n")[0], "The cat threw coffee at Don Ramon")

    def test_a_name_has_to_come_through_whole(self):
        self.assertEqual(self.said("陈默在喝茶", " Chen Mei is drinking tea\n", " Chen Mo is drinking tea\n")[0], "Chen Mo is drinking tea")

    def test_another_form_of_a_word_is_the_same_word(self):
        for words, answer in {"坐在屋顶上": "Someone sits on a roof", "骑马的人": "Someone rides a horse", "奔跑的狗": "A dog runs", "挥手": "Someone waves", "游泳": "Someone swims", "小狗": "Puppies", "书店": "A bookstore"}.items():
            said, asked = self.said(f"{words}吧", f" {answer}\n")
            self.assertEqual((said, len(asked)), (answer, 1), words)

    def test_a_word_behind_a_hyphen_has_arrived(self):
        said = "A green apron-wearing shop clerk"
        self.assertEqual(self.said("초록 앞치마를 입은 가게 점원", said)[0], said)

    def test_a_thing_out_of_the_examples_that_nobody_asked_for_is_not_wanted(self):
        self.assertEqual(self.said("소파 옆에 의자", " A chair on a penguin beside a sofa\n", " A chair beside a sofa\n")[0], "A chair beside a sofa")

    def test_a_sentence_in_a_language_without_examples_gets_a_list_of_words_from_the_encoder_first(self):
        for words, good in {"рыжая лиса спит в снегу": "A red fox sleeps in the snow", "แมวสีดำนอนบนหลังคา": "A black cat lies on the roof", "девушка с красным зонтом": "A girl with a red umbrella"}.items():
            said, asked = self.said(words, " Bulgarian\n", " a = b; c = d\n", f" {good}\n")
            self.assertEqual((said, len(asked)), (good, 3), words)
            self.assertTrue(asked[2].endswith(f"Bulgarian: {words}\nWords: a = b; c = d\nEnglish:"), asked[2][-200:])
        self.assertEqual(self.said("рыжая лиса", " Bulgarian\n", " a = b\n", " \n", " A red fox\n")[0], "A red fox")
        self.assertEqual(self.said("3 كلاب و ٤ قطط", " Persian\n", " x = y\n", " Dogs and cats\n", " Three dogs and four cats\n")[0], "Three dogs and four cats")
        with self.assertRaises(NotUnderstood):
            self.said("рыжая лиса", " \n")

    def test_a_language_we_have_examples_in_is_asked_with_them(self):
        said, asked = self.said("рыжая лиса", " Russian\n", " A red fox\n")
        self.assertEqual((said, len(asked)), ("A red fox", 2))
        self.assertIn('Idea: кот под дождём\nEnglish: A cat in the rain\n\nIdea: рыжая лиса\nEnglish:', asked[1])
        self.assertEqual(self.said("рыжая лиса", " Russian\n", " A red fox with a watermelon\n", " a = b\n", " A red fox\n")[0], "A red fox")
        self.assertEqual(self.said("лиса и арбуз", " Russian\n", " A fox with a watermelon\n", " арбуз = watermelon\n", " Fox\n")[0], "A fox with a watermelon")

    def test_the_examples_say_the_same_in_every_language(self):
        lists = json.loads((HERE / "others.json").read_text(encoding="utf-8"))
        for its, ideas in lists["same_in"].items():
            self.assertEqual(len(ideas), len(lists["in_english"]), its)
            self.assertEqual([idea for idea in ideas if "5" in idea], ideas[4:5], its)
            self.assertEqual([bool(LETTERING.search(idea)) for idea in ideas], [english.count("{}") == 1 for english in lists["in_english"]], its)

    def test_a_thing_out_of_the_examples_of_other_languages_is_not_wanted_either(self):
        self.assertEqual(self.said("рыжая лиса", " Bulgarian\n", " a = b\n", " A beekeeper\n", " A red fox\n")[0], "A red fox")
        self.assertEqual(self.said("пасечник", " Bulgarian\n", " пасечник = beekeeper\n", " A beekeeper\n", " A red fox\n")[0], "A beekeeper")

    def test_a_long_text_in_letters_goes_several_sentences_at_a_time(self):
        said, asked = self.said("Рыжая лиса спит в снегу под старой елью. " * 8, " Bulgarian\n", " a = b\n", " A red fox\n", " Bulgarian\n", " a = b\n", " A red fox\n")
        self.assertEqual((said, len(asked)), ("A red fox. A red fox.", 6))

    def test_latin_letters_are_only_put_into_english_when_they_are_none(self):
        self.assertEqual(self.said("faro en la tormenta", " Catalan\n", " faro = lighthouse; tormenta = storm\n", " A lighthouse in the storm\n")[0], "A lighthouse in the storm")
        said, asked = self.said("kirby inhaling waddle dee", " English\n", " A lighthouse in the storm\n")
        self.assertEqual((said, len(asked)), ("kirby inhaling waddle dee", 1))
        for name, its in {"Hatsune Miku": "Japanese", "smol chonky doggo": "English"}.items():
            self.assertEqual(self.said(name, f" {its}\n", " Something else\n")[0], name)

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
    def test_each_line_is_put_into_english_and_what_nobody_understood_is_drawn_as_it_is(self):
        english = {"雨": "Rain", "啊呜咕噜叽里呱啦": None, "faro en la tormenta": "A lighthouse in the storm", "kirby inhaling waddle dee": "kirby inhaling waddle dee"}.get
        for words, sentences, now in (
            ("safe, 雨", ["雨"], {"safe, 雨": "safe, rain"}), ("safe, faro en la tormenta", ["faro en la tormenta"], {"safe, faro en la tormenta": "safe, a lighthouse in the storm"}),
            ("safe, 啊呜咕噜叽里呱啦", ["啊呜咕噜叽里呱啦"], {"safe, 啊呜咕噜叽里呱啦": "safe, 啊呜咕噜叽里呱啦"}), ("safe, kirby inhaling waddle dee", ["kirby inhaling waddle dee"], {}), ("safe, a cat", [""], {}),
            ("雨\na cat\n啊呜咕噜叽里呱啦", ["雨", "a cat", "啊呜咕噜叽里呱啦"], {"雨": "Rain", "啊呜咕噜叽里呱啦": "啊呜咕噜叽里呱啦", "雨\na cat\n啊呜咕噜叽里呱啦": "Rain\na cat\n啊呜咕噜叽里呱啦"}),
        ):
            self.assertEqual(lines(words, sentences, english), now, words)

    def test_words_that_still_hold_the_sentence_were_not_understood(self):
        for prompt, idea, still in (("safe, 啊呜咕噜", "啊呜咕噜", True), ("safe, rain", "雨", False), ("safe, blorp zint", "blorp zint", True), ('safe, a sign with the words "早安"', "写着「早安」的牌子", False)):
            self.assertEqual(unread(prompt, idea), still, prompt)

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
