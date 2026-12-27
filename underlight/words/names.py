"""Names of people, which the encoder would otherwise guess from their signs."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_HAN, _KATAKANA, _HANGUL = r"\u3400-\u9fff", r"\u30a0-\u30ff", r"\uac00-\ud7af"
_NO_NAME = "おばあ|おじい|ばあ|じい|おかあ|かあ|おとう|とう|おにい|にい|おねえ|ねえ|あか|わん|にゃん|にゃ|ねこ|いぬ|うさ|くま|おっ|おじ|おば|あん|おぼっ|ぼっ|いと"
"""What stands before ちゃん and is a grandmother, a baby or a pet."""
_AFTER_KOREAN = r"(?=(?:이)?(?:가|를|는|은|을|와|과|랑|의|도|에게|한테|야|아|씨|네|만|하고)?(?:$|[^\uac00-\ud7af]))"


def names_in(text: str, its: str) -> list[tuple[int, str, str]]:
    """Where a name begins, the name, and how it is written in English. Chinese has to come in simplified characters."""
    pattern, read = _names()[its]
    return [(found.start(), found[0], read(found)) for found in pattern.finditer(text)]


def in_letters(kana: str) -> str:
    """`ゆうき` is Yuki: long vowels are written short, as names mostly are."""
    said = ""
    for sign in kana.translate(_HIRAGANA):
        if sign in "ゃゅょ":
            said = said[:-1] + ("" if said[:-1].endswith(("sh", "ch", "j")) else "y") + {"ゃ": "a", "ゅ": "u", "ょ": "o"}[sign]
        elif sign != "ー":
            its = _SOUNDS.get(sign, "")
            said = said[:-1] + its[:1] + its if said.endswith("*") else said + its
    return re.sub(r"ou|oo", "o", said.replace("uu", "u")).capitalize()


_HIRAGANA = {code: code - 0x60 for code in range(ord("ァ"), ord("ヷ"))}
_SOUNDS = {sign: head + vowel for signs, head in (
    ("あいうえお", ""), ("かきくけこ", "k"), ("がぎぐげご", "g"), ("さしすせそ", "s"), ("ざじずぜぞ", "z"), ("たちつてと", "t"), ("だぢづでど", "d"), ("なにぬねの", "n"),
    ("はひふへほ", "h"), ("ばびぶべぼ", "b"), ("ぱぴぷぺぽ", "p"), ("まみむめも", "m"), ("らりるれろ", "r"),
) for sign, vowel in zip(signs, "aiueo")} | {"し": "shi", "じ": "ji", "ち": "chi", "ぢ": "ji", "つ": "tsu", "づ": "zu", "ふ": "fu", "や": "ya", "ゆ": "yu", "よ": "yo", "わ": "wa", "を": "o", "ん": "n", "っ": "*"}


@lru_cache(maxsize=1)
def _names():
    lists = json.loads((Path(__file__).resolve().parent / "names.json").read_text(encoding="utf-8"))
    chinese, japanese, korean = lists["zh"], lists["ja"], lists["ko"]
    signs = "".join(chinese["given"])
    any_of = lambda names: "|".join(sorted(names, key=len, reverse=True))  # noqa: E731

    def in_pinyin(found: re.Match) -> str:
        if found["old"]:
            return "Lao " + chinese["family"][found["old"]]
        family = chinese["family"].get(found["family"], "")
        return f"{family} {''.join(chinese['given'][sign] for sign in found['given']).capitalize()}" if family else "Xiao" + (chinese["given"].get(found["little"]) or chinese["family"][found["little"]].lower())

    def as_written(names):
        return lambda found: " ".join(names[found[part]] for part in ("family", "given") if found[part])

    return {
        "zh": (re.compile(rf"(?:(?<![{_HAN}])|(?<=[和与跟叫给被让]))(?P<family>{any_of(chinese['family'])})(?P<given>[{signs}]{{1,2}})(?![的地色])|(?<!大)小(?P<little>[{chinese['little']}])(?![子女色花伞帽八])|老(?P<old>[王李张刘陈赵周吴徐孙朱郭])(?![女子末围国])"), in_pinyin),
        "ja": (re.compile(rf"(?<![{_HAN}])(?=[{_HAN}])(?P<family>{any_of(japanese['family'])})?(?P<given>{any_of(japanese['given'])})?(?<=[{_HAN}])(?=[君様]|[^{_HAN}]|$)"
                          rf"|(?<![{_KATAKANA}])(?P<sound>{any_of(japanese['sound'])})(?![{_KATAKANA}])"
                          rf"|(?<![\u3040-\u309f{_KATAKANA}])(?![のとはがもにを]?(?:{_NO_NAME})(?:ちゃん|くん))(?P<called>[ぁ-ん]{{2,4}}?|[ァ-ヶー]{{2,5}}?)(?:ちゃん|くん)"), lambda found: in_letters(found["called"]) if found["called"] else japanese["sound"][found["sound"]] if found["sound"] else as_written(japanese["family"] | japanese["given"])(found)),
        "ko": (re.compile(rf"(?<![{_HANGUL}])(?P<family>{any_of(korean['family'])})?(?P<given>{any_of(korean['given'])}){_AFTER_KOREAN}"), as_written(korean["family"] | korean["given"])),
    }
