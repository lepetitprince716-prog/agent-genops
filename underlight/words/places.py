"""Where things are. The model knows the thing and guesses whether one sits on it, under it or beside it."""
from __future__ import annotations

import re

from .mending import TIMES

Found = dict[int, tuple[str, str]]
_WHERE = {
    "ja": (
        ("on", r"の上(?=[でにの、。から]|$)"), ("under", r"の下(?=[でにの、。から]|$)"), ("in", r"の中(?=[でにのを、。から]|$)"), ("in front of", r"の前(?=[でにのを、。]|$)"),
        ("behind", r"の(?:後ろ|うしろ)"), ("beside", r"の(?:そば|傍ら?|横|隣|となり|脇)(?=[でにのを、。]|$)")),
    "zh": (
        ("on", r"上面?(?![学班衣海课下车山升空来去了演映网方菜色妆楼香钩游])"), ("under", r"(?:底下|下面|下(?![雨雪面午着班来去了楼山车水方巴颌棋起沉坠落蛋饺锅厨课]))"),
        ("in", r"(?:里面|里(?!程)|中(?![间国文心年学午秋药式餐华]))"), ("in front of", r"前面?(?![腿爪台院方往来进])"), ("behind", r"(?:后面|背后)"), ("beside", r"(?:旁边?|边上|边(?=[的，。、\s]|$))")),
    "ko": (
        ("on", r" ?위(?=에|의|로|$)"), ("under", r" ?(?:아래|밑)(?=에|의|로|$)"), ("in", r" ?(?:안|속)(?=에|의|$)"), ("in front of", r" ?앞(?=에|의|$)"), ("behind", r" ?뒤(?=에|의|$)"), ("beside", r" ?(?:옆|곁)(?=에|의|$)")),
}
_PATTERNS = {its: [(where, re.compile(pattern)) for where, pattern in ways] for its, ways in _WHERE.items()}
_NO_THING = re.compile(r"(?:in|on|at|under|beside|above|behind|below|outside|inside|with|from|over|beyond|by|to|near|its|her|his|a|an|the|only)\b|\w+ing\b", re.I)
_VEHICLES = {"car", "bus", "train", "subway", "taxi", "tram", "plane"}
_PLACE = re.compile(r"^(on|under|in front of|in|behind|beside) (?:the )?(.+)$")
_AGAINST = {
    "on": "under|underneath|below|beneath|behind|in front of|beside|next to", "under": "on top of|on|above|over|in|inside|behind|beside|next to|in front of", "in": "under|below|beneath|behind|in front of|beside|next to",
    "in front of": "in the back of|in|inside|on|behind|under", "behind": "in front of|in|on|under|beside", "beside": "in the corner of|in|inside|on top of|on|under|behind",
}


def with_places(text: str, its: str, found: Found) -> Found:
    """`机` and the `の上` behind it become one: on the desk."""
    whole: Found = {}
    end = 0
    for at, (word, english) in sorted(found.items()):
        if at < end:
            continue
        end = at + len(word)
        thing = english.split(",")[0]
        words = {*re.findall("[a-z]+", thing.lower())}
        if _NO_THING.match(thing) or words & (TIMES - {"snow"}):
            whole[at] = word, english
            continue
        for where, pattern in _PATTERNS[its]:
            if behind := pattern.match(text, end):
                if where == "on" and words & _VEHICLES:
                    where = "in"
                end = behind.end()
                english = f"{where} {'the ' if thing[0].islower() else ''}{thing}"
                break
        whole[at] = text[at:end], english
    return whole


def placed(english: str, known: list[tuple[str, str]]) -> str:
    """Under the snow becomes on the snow, where the snow is named once."""
    for _, its in known:
        if not (found := _PLACE.match(its)):
            continue
        where, thing = found[1], re.escape(found[2].split()[-1])
        if len(re.findall(rf"\b{thing}\b", english, re.I)) == 1:
            english = re.sub(rf"\b(?:{_AGAINST[where]}) (?=(?:(?:a|an|the|his|her|its|their) )?(?:(?!and\b|of\b|with\b)[\w-]+ ){{0,2}}{thing}\b)", f"{where} ", english, count=1, flags=re.I)
    return english
