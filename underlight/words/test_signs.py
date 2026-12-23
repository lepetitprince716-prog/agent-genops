import unittest

from underlight.words import signs
from underlight.words.signs import unwritten


class Signs(unittest.TestCase):
    def test_what_stands_in_quotation_marks_is_a_sign_and_the_name_of_a_book_is_none(self):
        for words, found in {
            "木牌上写着「小心恐龙」": ["小心恐龙"], '"출입금지" 표지판 앞에 앉은 여우': ["출입금지"], "招牌写着“老王牛肉面”，旁边一只猫": ["老王牛肉面"], "ein Schild mit „Achtung“": ["Achtung"], "табличка «Осторожно»": ["Осторожно"],
            "《千与千寻》里的浴场": [], "a girl's hat, a dog's bone": [], "雨": [], 'a door, "OPEN", and "24 h"': ["OPEN", "24 h"],
        }.items():
            self.assertEqual(signs.signs(words), found, words)

    def test_letters_without_quotation_marks_are_a_sign_when_the_sentence_says_that_they_are_written_there(self):
        for words, found in {
            "牌子上写着营业中，猫在睡觉": ["营业中"], "牌子上寫著本日公休": ["本日公休"], "一个写着加油的本子": ["加油"], "看板に営業中って書いてある店": ["営業中"], "黒板に大きく本日休みと書いてある": ["本日休み"], "猫が営業中と書いた札を持つ": ["営業中"],
            "오늘 휴무라고 적힌 카페": ["오늘 휴무"], "고양이가 영업중이라고 쓴 간판": ["영업중"], "a sign that says OPEN 24 H, a cat": ["OPEN 24 H"],
            "黑板上写着数学公式": [], "他在桌上写作业": [], "ノートに何か書いてる": [], "友達と書道をする少女": [],
        }.items():
            self.assertEqual(signs.signs(words), found, words)

    def test_marks_that_often_hold_a_title_hold_a_sign_when_the_words_around_them_say_so(self):
        for words, found in {"门口挂着‘今日休息’的牌子": ["今日休息"], "招牌写着《老王烧烤》": ["老王烧烤"], "a sign that says 'おでん'": ["おでん"], "a man who is ‘busy’": []}.items():
            self.assertEqual(signs.signs(words), found, words)

    def test_which_model_writes_which_letters(self):
        for writing, words, left in (
            ("anima", "「小心恐龙」", ["小心恐龙"]), ("anima", 'a sign, "OPEN"', ["OPEN"]), ("anima", "小心恐龙", []), ("krea2", 'a sign, "OPEN"', []), ("krea2", "「小心恐龙」 \"CAFÉ\"", ["小心恐龙"]), ("moss", "「小心恐龙」", []), ("moss", "「营业中！」 \"Crêperie Zoé 24\"", []), ("moss", "вывеска «Тёплый хлеб»", []), ("krea2", "вывеска «Тёплый хлеб»", ["Тёплый хлеб"]), ("moss", "«Φρέσκο ψάρι»", ["Φρέσκο ψάρι"]), ("moss", "「請勿餵鴨」", ["請勿餵鴨"]), ("moss", "「本日休業」と「猫バス停」", ["本日休業", "猫バス停"]), ("moss", '"꽃집" 간판', ["꽃집"]), ("krea2", '"24"', []), ("anima", '"24"', ["24"]), ("klein_change", "「小心恐龙」", []),
        ):
            self.assertEqual(unwritten(writing, words), left, (writing, words))
