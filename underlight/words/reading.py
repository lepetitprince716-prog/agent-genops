"""What somebody wrote: in which language, what of it is lettering, and which words of it are known."""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Literal

from .mending import is_light
from .names import names_in
from .places import with_places, without_absent

Language = Literal["zh", "ja", "ko", "other"]
"""`other` is every language we have no list of words for."""
HERE = Path(__file__).resolve().parent
_KANA, _HANGUL, _HAN = r"\u3040-\u30fa\u30fc-\u30ff\uff66-\uff9f", r"\u1100-\u11ff\u3130-\u318f\uac00-\ud7af", r"\u3400-\u9fff\uf900-\ufaff\U00020000-\U0003134f"
_LATIN = r"A-Za-z\u00aa\u00b5\u00ba\u00c0-\u02ff\u1d00-\u1dbf\u1e00-\u1eff\u2071\u207f\u2090-\u209c\u2c60-\u2c7f\ua722-\ua7ff\uab30-\uab6f\ufb00-\ufb06\uff21-\uff3a\uff41-\uff5a"
_SIGNS = r"\W\d_\u00b2\u00b3\u00b9\u00bc-\u00be\u2070-\u218f\u2460-\u24ff\u2776-\u2793"
_OTHER = f"[^{_LATIN}{_SIGNS}{_KANA}{_HANGUL}{_HAN}]"
"""A letter of any other script. One alone is a sign, such as an omega, and no word."""
FOREIGN = re.compile(f"(?:[{_KANA}{_HANGUL}{_HAN}]|{_OTHER}(?=[^{_LATIN}{_SIGNS}{_KANA}{_HANGUL}{_HAN}]|[\u0300-\u1cff])|(?<={_OTHER}){_OTHER})")
_MARKS = "\"“”「」『』《》‘’«»„"
_QUOTED = r"\"([^\"\n]+)\"|“([^”\n]+)”|「([^」\n]+)」|『([^』\n]+)』|《([^》\n]+)》|‘([^’\n]+)’|«([^»\n]+)»|„([^“”\n]+)[“”]|(?<!\w)'([^'\n]+)'(?!\w)"
_ABOUT_WRITING = "字|公式|诗|詩|符号|符號|日记|日記|什么|什麼|东西|東西|很多|许多|許多|一些|一句|单词|單詞|作业|作業|笔记|筆記|代码|代碼|数学|數學|何か|名前|글|글자|이름"
"""Words that say what kind of writing it is and are not to be written themselves."""
_BARE = (
    rf"(?:(?<=写着)|(?<=写了)|(?<=写上)|(?<=寫著)|(?<=寫着)|(?<=寫了)|(?<=寫上)|(?<=牌上写)|(?<=牌上寫)|(?<=牌子上写)|(?<=牌子上寫)|(?<=招牌写)|(?<=招牌寫))(?![着著了上])(?![^\s，。]*(?:{_ABOUT_WRITING}))"
    rf"([^\s{_MARKS}'，。、；！？,.;:：!?]{{1,12}}?)(?=(?<=[^\s着著了上写寫]{{2}})的[\u3400-\u9fff]?(?:[牌标標旗店灯燈纸紙板门門车車本衣恤帽杯盒箱袋信条條伞傘墙牆屏碑卡]|告示|横幅|橫幅|海报|海報)|[\s，。、；！？,.;!?]|$)",
    rf"(?:^|(?<=[\s、。にはがを])|(?<=大きく)|(?<=小さく)|(?<=手書きで)|(?<=赤く))(?!大きく|小さく|手書きで|赤く)(?!(?:{_ABOUT_WRITING})(?:って|と))([^\s{_MARKS}'、。にはがを]{{1,15}}?)(?=(?:って|と)(?:大きく|小さく|手書きで|赤く)?(?:書か|書い|書く|記され))",
    rf"(?:^|(?<=[,.] )|(?<=에 )|(?<=에는 )|(?<=[가은는] ))((?:(?!(?:에|에는|가|은|는) )[^{_MARKS}',.\n]){{1,15}}?)(?=(?:이)?라고 (?:적|쓰|쓴|써|쓰여))",
    r"(?:(?<=says )|(?<=saying )|(?<=reads ))([A-Z0-9][A-Z0-9 !?&-]*[A-Z0-9!?])(?![a-z])",
)
"""People who write on a telephone leave the marks out: `牌子上写着营业中`, `営業中って書いてある`, `영업중이라고 적힌`."""
LETTERING = re.compile("|".join([_QUOTED, *_BARE]))
WRITTEN_THERE = re.compile(r"(?:[写寫](?:[着著了上]|的是)?|says?|saying|reads|words|sign|label(?:led)?|named)[\s:：,，]*$", re.I)
ABOUT_A_SIGN = re.compile(r"\s*(?:(?:的|の)?[\u3400-\u9fff]{0,2}(?:牌|招牌|看板|告示|标语|標語|横幅|橫幅)|(?:と|って)(?:書か|書い|記され)|(?:이)?라고 (?:적|쓰|쓴|써)|간판|sign\b)", re.I)
"""What stands right before and right behind letters that are to be drawn."""
_AFTER_ONE_SYLLABLE = r"(?=(?:이|가|을|를|은|는|에|에서|의|과|와|도|로|으로|만|이랑|랑|하고)?(?:$|[^\uac00-\ud7af]))"
_NO_COUNTER = r"(?<!\d)(?<!\d )(?<![한두세네몇] )(?<!다섯 )(?<!여섯 )(?<!여러 )"
"""`두 개의 달` are two moons and no dogs."""
_LAUGHTER = re.compile(r"[ㅋㅎㅠㅜ]{2,}|(?<![a-z])w{2,}(?![a-z.])|[（(]笑[）)]|哈{3,}|[~～♪♡♥]+")
_LETTERS = re.compile(f"[{_KANA}{_HANGUL}{_HAN}A-Za-z]")
_SQUARE = re.compile(f"[{_KANA}{_HANGUL}{_HAN}]")
_WORD = re.compile(f"[{_LATIN}]+(?:['’-][{_LATIN}]+)*")
_SURELY = {"the", "with", "and", "of", "from", "into", "wearing"}
"""Words of English that hardly any other language in Latin letters has."""
_NOTHING = 5
"""So many letters without one known word in them are no sentence."""
_TRADITIONAL = str.maketrans(*(HERE / "traditional.txt").read_text(encoding="utf-8").split())


def without_lettering(words: str) -> str:
    return LETTERING.sub(" ", words)


def is_foreign(words: str) -> bool:
    """Whether a model that reads only English would miss some of it. What stands in quotation marks is to be drawn, not understood."""
    return bool(FOREIGN.search(without_lettering(words)))


def perhaps_foreign(words: str) -> bool:
    """Latin letters, and most of the words are not in our lists of English. The encoder is asked then, see `english.py`."""
    said = [word.lower() for word in _WORD.findall(without_lettering(words)) if len(word) > 1]
    if len(said) < 2 or is_foreign(words) or _SURELY & {*said}:
        return False
    return 2 * sum(any(form in everyday_words() for form in (word, word.removesuffix("s"), word.removesuffix("ing"))) for word in said) < len(said)


_SMALL_WORDS_ELSEWHERE = frozenset(
    "el la los las un una unos con en de del que y su sus le les al por para bajo sobre se der das ein eine einen einer mit und im auf dem ist une avec dans sur et au aux du des il lo gli uno nel nella nello negli della dello del sul sulla sotto che di "
    "um uma os com na em ao dos das yang dengan sebuah seorang pada bir ve ile w z się jest een het op met van på och ett med som og mot".split()
)


def surely_foreign(words: str) -> bool:
    """Without asking the encoder: two small words that no English sentence has. `kirby inhaling waddle dee` has none."""
    return is_foreign(words) or perhaps_foreign(words) and len(_SMALL_WORDS_ELSEWHERE & {word.lower() for word in _WORD.findall(without_lettering(words))}) > 1


def without_laughter(words: str) -> str:
    kept = [(quoted.start(), quoted.end()) for quoted in LETTERING.finditer(words)]
    return _LAUGHTER.sub(lambda its: its[0] if any(start <= its.start() < end for start, end in kept) else " ", words)


def is_noise(words: str) -> bool:
    return language(words) != "other" and not known_words(words) and len(_LETTERS.findall(without_lettering(words))) >= _NOTHING


def language(words: str) -> Language:
    """Kana or Hangul settle it. Signs alone are Japanese only when our Japanese list knows more of them than the Chinese one."""
    plain = without_lettering(words)
    kana, hangul = (len(re.findall(f"[{script}]", plain)) for script in (_KANA, _HANGUL))
    if kana or hangul:
        return "ko" if hangul > kana else "ja"
    if not _SQUARE.search(plain):
        return "other"
    chinese, japanese = (sum(len(word) for word, _ in _known_in(plain, its)) for its in ("zh", "ja"))
    return "ja" if japanese > chinese else "zh"


def lettering(words: str) -> list[str]:
    return [next(filter(None, found)) for found in LETTERING.findall(words)]


def is_mostly_english(words: str) -> bool:
    """A Latin word weighs as much as two signs of a square script, or one word of any other."""
    plain = without_lettering(words)
    others = sum(bool(FOREIGN.search(word)) for word in _SQUARE.sub(" ", plain).split())
    return len(re.findall(r"[A-Za-z][A-Za-z'-]*", plain)) > len(_SQUARE.findall(plain)) / 2 + others


def known_words(words: str) -> list[tuple[str, str]]:
    """The words of ours that stand in it with their English, in their order. The longest one counts where several begin."""
    return _known_in(without_lettering(words), its) if (its := language(words)) != "other" else []


def names(words: str) -> list[tuple[str, str]]:
    if (its := language(words)) == "other":
        return []
    text = simplified(without_lettering(words), its)
    return [(without_lettering(words)[at:at + len(name)], english) for at, name, english in _names_in(text, its)]


def lost_names(words: str, english: str) -> list[str]:
    """Names in Latin letters that did not arrive. Where every thing begins with a capital, as in German, none is taken for a name."""
    said = _WORD.findall(without_lettering(words))
    capitals = [word for word in said[1:] if word[0].isupper() and word[1:].islower()]
    return [name for name in capitals if _plain(name) not in _plain(english)] if 4 * len(capitals) <= len(said) else []


def _plain(word: str) -> str:
    return "".join(sign for sign in unicodedata.normalize("NFD", word.lower()) if not unicodedata.combining(sign))


def _known_in(words: str, its: Language) -> list[tuple[str, str]]:
    text, english = simplified(words, its), _known(its)[1]
    people = {at: (name, its_english) for at, name, its_english in _names_in(text, its)}
    for at, (name, _) in people.items():
        text = text[:at] + " " * len(name) + text[at + len(name):]
    places = {match.start(): (match[0], english[match[0]]) for match in _known(its)[0].finditer(text)} | people
    if its == "zh":
        places |= _one_sign_before(text, places)
        places |= {found.start(1): (found[1], _BEGINS_WITH[found[1]]) for found in _WHERE_FIRST.finditer(text) if found.start(1) not in places}
    found = {words[at:at + len(word)]: its_english for at, (word, its_english) in sorted(without_absent(text, its, with_places(text, its, places)).items())}
    return [*found.items()]


_BEGINS_WITH = {"前面": "in the foreground", "后面": "in the background", "旁边": "beside", "左边": "on the left", "右边": "on the right", "远处": "in the distance", "中间": "in the middle"}
_WHERE_FIRST = re.compile(rf"(?:^|[，。、；,\s])(?:在)?({'|'.join(_BEGINS_WITH)})")
"""`后面她男朋友累成狗`: where somebody is stands before them, and belongs to no thing."""


def _one_sign_before(text: str, places: dict[int, tuple[str, str]]) -> dict[int, tuple[str, str]]:
    """In `胖橘猫` and `木招牌` one sign says how the thing is. Alone it is a part of countless other words."""
    taken = {at + number for at, (word, _) in places.items() for number in range(len(word))}
    return {at - 1: (text[at - 1], _before()[text[at - 1]]) for at, (_, english) in places.items() if at and at - 1 not in taken and text[at - 1] in _before() and not re.match(r"\w+ing\b|in |on |at |under ", english)}


def _names_in(text: str, its: Language) -> list[tuple[int, str, str]]:
    """A word that is at least as long and begins at the same place is no name: a prince is not Mr Wang."""
    pattern = _known(its)[0]
    return [found for found in names_in(text, its) if not (word := pattern.match(text, found[0])) or len(word[0]) < len(found[1])]


def simplified(text: str, its: Language) -> str:
    return text.translate(_TRADITIONAL) if its == "zh" else text


@lru_cache(maxsize=None)
def _known(its: Language) -> tuple[re.Pattern[str], dict[str, str]]:
    english: dict[str, str] = json.loads((HERE / "known" / f"{its}.json").read_text(encoding="utf-8"))
    longest = sorted(english, key=len, reverse=True)
    if its == "ko":  # its words begin after a space, and one syllable stands inside countless others
        return re.compile(r"(?<![\uac00-\ud7af])(?:" + "|".join((_NO_COUNTER if word == "개" else "") + word + _AFTER_ONE_SYLLABLE if len(word) == 1 else re.escape(word) for word in longest) + ")"), english
    if its == "ja":  # one sign beside another is a part of a longer word or of a name, and behind a number it counts
        return re.compile("|".join(rf"(?<![{_HAN}\d]){word}(?![{_HAN}])" if len(word) == 1 else rf"(?<![A-Za-z]){word}(?![A-Za-z])" if word.isascii() else re.escape(word) for word in longest)), english
    return re.compile("|".join(map(re.escape, longest))), english


@lru_cache(maxsize=1)
def _before() -> dict[str, str]:
    return json.loads((HERE / "before.json").read_text(encoding="utf-8"))


_NO_THINGS = frozenset("one two three four five six seven eight nine ten many some several covered floor character sign word words style person people somebody nobody restaurant counter side top "
    "around above below between beyond beside bedside alone together lost built perched reflected collapsed concentrated countless happily lazily lazy quietly secretly silently silent slowly anxious bored brave blurred blurry bald clear cool cover dejected delicate damp dense "
    "desolate disappointed distant drunk excited fantastic fierce gentle graduation grumpy happy heavy hidden high low hungry kind lovely lush luxurious majestic magnificent mighty milk mischievous naughty nervous nostalgic overcast plain precious proud relaxed realistic romantic "
    "rough sacred scared serious silly simple solemn sparse strange surprised terrified troubled tan translucent ugly wistful dreamy dreamlike epic face field home inside kind".split()
)


@lru_cache(maxsize=1)
def things() -> frozenset[str]:
    """What can be seen, by one English word of our lists."""
    english = (its.split(",")[0] for each in ("zh", "ja", "ko") for its in _known(each)[1].values())
    return frozenset(its for its in english if re.fullmatch("[a-z]{3,}", its) and not its.endswith("ing") and not is_light(its)) - _NO_THINGS


def of_one_sign(words: str) -> str:
    """The English of single signs. In `known/` they would be found inside longer words; here they only excuse a thing in an answer."""
    return " ".join(english for signs, english in _one_sign().items() if {*signs} & {*without_lettering(words)})


@lru_cache(maxsize=1)
def _one_sign() -> dict[str, str]:
    return json.loads((HERE / "one_sign.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def everyday_words() -> frozenset[str]:
    """English words that are no names, as far as our own lists use them."""
    texts = (path.read_text(encoding="utf-8") for path in (HERE / "known").glob("*.json"))
    small = "a an the some many with without its their there this that he him his she her they them you your make give let put take turn remove change".split()
    return frozenset({*small} | {word for text in texts for word in re.findall(r"(?<![\w'])[a-z]+", text)})
