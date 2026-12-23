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

    def test_which_model_writes_which_letters(self):
        for writing, words, left in (
            ("anima", "「小心恐龙」", ["小心恐龙"]), ("anima", 'a sign, "OPEN"', ["OPEN"]), ("anima", "小心恐龙", []), ("krea2", 'a sign, "OPEN"', []), ("krea2", "「小心恐龙」 \"CAFÉ\"", ["小心恐龙"]), ("moss", "「小心恐龙」", []), ("moss", "「营业中！」 \"Crêperie Zoé 24\"", []), ("moss", "вывеска «Тёплый хлеб»", []), ("krea2", "вывеска «Тёплый хлеб»", ["Тёплый хлеб"]), ("moss", "«Φρέσκο ψάρι»", ["Φρέσκο ψάρι"]), ("moss", "「請勿餵鴨」", ["請勿餵鴨"]), ("moss", "「本日休業」と「猫バス停」", ["本日休業", "猫バス停"]), ("moss", '"꽃집" 간판', ["꽃집"]), ("krea2", '"24"', []), ("anima", '"24"', ["24"]), ("klein_change", "「小心恐龙」", []),
        ):
            self.assertEqual(unwritten(writing, words), left, (writing, words))
