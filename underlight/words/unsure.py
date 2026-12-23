"""Which words of a sentence the English may have wrong: the encoder invents where our lists know nothing."""
from __future__ import annotations

import re

from .english import invented
from .reading import known_words, language, simplified, without_laughter, without_lettering

_AT_MOST = 3
_FILLS = {
    "zh": re.compile(
        "(?:正在|正要|正|已经|然后|还有|而且|但是|因为|所以|如果|一样|一般|似的|好像|仿佛|如同|变成|成为|样子|感觉|氛围|风格|画面|画成|画出|画|整一个|整个|里面|外面|上面|下面|前面|后面|旁边|周围|中间|之间|对面|左边|右边|身上|身边|身后|手里|手上|手中|头上|脸上|脚下|嘴里|怀里|自己|大家|什么|怎么|结果|这样|那样|没有|不是|可以|需要|想要|请|帮我|给我"
        "|一?[个位名条只头匹张片块座栋间棵朵本把辆艘架颗粒根支枚件双对群些排串杯碗盏幅束滴道缕层股种家场份顶副身口]|[一二两三四五六七八九十几多半百千万0-9]+|[的地得了着过在里上下中内外旁边前后左右和与跟及又也都还就是有把被让给对向从到往为以而且但却只很太最更再这那哪其它他她我你们吗呢吧啊呀哦嘛么不没无要想用可能会起来去出进回见成做当于之所由像如叫似时候刚])"),
    "ja": re.compile("(?:様子|感じ|風景|場面|画像|写真風|一枚|自分|本当|今日|[一二三四五六七八九十百千0-9]+[人匹本枚個台羽頭軒冊杯つ]?|[中上下前後横隣間奥側内外時方的用風手絵])"),
    "ko": re.compile(
        "(?:그리고|그런데|하지만|있는|있다|있어요?|있고|있습니다|없는|하는|하고|한다|해요|하며|되는|된|같은|처럼|싶어요?|그림|그려|주는|주세요|줘|준다|보이는|보이고|보여|보인다|나는|나오는|오는|가는|가득|위|아래|옆|안|밖|앞|뒤|속|사이|중|곳|것|모습|느낌|분위기|장면|스타일|자기|자신|그|이|저|한|두|세|네|다섯|여섯|몇|명|마리|개|권|대|송이|살|만|더|또|막|갓|좀|잘|다|있|있음|없음|시작해요?|시작하는)$"),
}
_ENDING = re.compile("(?:이라고|라고|에게서?|한테서?|에서는?|으로|까지|부터|이랑|처럼|보다|마다|조차|이나|에는|이|가|을|를|은|는|에|의|와|과|도|로|랑|만|서|고|며|요)$")


def unsure(sentence: str, english: str = "") -> list[str]:
    """In the words of the person, and in English what the sentence does not speak of."""
    if (its := language(sentence)) == "other":
        return []
    said = without_laughter(without_lettering(sentence))
    left = simplified(said, its)
    for word, _ in sorted(known_words(sentence), key=lambda one: len(one[0]), reverse=True):
        left = left.replace(simplified(word, its), "\0" * len(word))
    return [*dict.fromkeys([*_IN[its](left, said), *invented(sentence, english)])][:_AT_MOST]


def _chinese(left: str, said: str) -> list[str]:
    plain = _FILLS["zh"].sub(lambda its: " " * len(its[0]), left)
    return [said[piece.start(1):piece.end(1)] for piece in re.finditer(r"[吃喝穿戴拿坐站走看听说做玩买卖写抱骑]?([\u3400-\u9fff]{2,6})", plain)]


def _japanese(left: str, _: str) -> list[str]:
    return [piece for piece in re.findall(r"[\u30a0-\u30ff]{3,}|[\u3400-\u9fff]{2,}", _FILLS["ja"].sub(" ", left))]


def _korean(left: str, _: str) -> list[str]:
    whole = [word for word in re.findall(r"[\0\uac00-\ud7af]+", left) if "\0" not in word and not _FILLS["ko"].fullmatch(word)]
    return [plain for word in whole if len(plain := _ENDING.sub("", word)) >= 2 and not _FILLS["ko"].fullmatch(plain)]


_IN = {"zh": _chinese, "ja": _japanese, "ko": _korean}
