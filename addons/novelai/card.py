from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from ...cards import shelf
from ...hub import Answer, Call, Next, Repair, Trouble, requests, sheets
from ..outside import OutsideCard, read_card
from . import key, purse

ID = "novelai"
_HANGUL, _KANA, _HAN = re.compile(r"[\uac00-\ud7af]"), re.compile(r"[\u3040-\u30ff]"), re.compile(r"[\u3400-\u9fff]")


@dataclass(frozen=True)
class NovelAI(OutsideCard):
    def finished(self, call: Call, choice: shelf.Choice, wanted: dict[str, Any]) -> dict[str, Any]:
        """Its newer models read English and Japanese. A sentence in another language has to be written for them first."""
        if not wanted["written_by"] and _in_another(call, wanted["prompt"]):
            letter = [Repair("write_letter", {"idea": wanted["idea"], "card": self.id, "model": choice.id})] if call.door == "page" else []
            raise Trouble("words_need_ai" if letter else "words_not_read", *letter, model={"text": f"card.{self.id}.model.{choice.id}"})
        return wanted

    def asks(self, call: Call, paper: sheets.Sheet, version: sheets.Version) -> Answer:
        """An AI has everything laid out and the person is asked, once for this picture. Their yes is what starts it."""
        told = {"sheet": paper.id, "version": version.id}
        if call.door == "page":
            return Answer(told)
        if not key.read(call):
            return Answer({**told, "whose_turn": call.say("novelai.key_first")}, Next("wait", {"id": paper.id}, call.say("card.novelai.asks")))
        cost = purse.quote(call, version)
        given = {"sheet": paper.id, "version": version.id, "told": cost, "about": seen(version)}
        for older in requests.waiting():
            if older.do == "novelai_draw" and older.given["sheet"] == paper.id and older.given != given:
                requests.answer(older.id, False, lambda asked: {})
        facts = {"who": call.ai or version.written_by or "?", "idea": version.idea[:80] or paper.title, "cost": purse.cost_told(cost), "left": purse.left_told(call)}
        asked = requests.file(call, "novelai_draw", given, facts).told(call)
        return Answer({**told, "asked": asked["id"], "question": asked["question"], "for_person": asked["for_person"]}, Next("wait", {"id": asked["id"]}, call.say("hub.next.person_decides")))


def seen(version: sheets.Version) -> str:
    """What the person was asked about. A yes counts for this and nothing else."""
    return hashlib.sha256(json.dumps([version.choice, version.prompt, version.settings], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _in_another(call: Call, words: str) -> bool:
    return bool(_HANGUL.search(words)) or bool(_HAN.search(words)) and not _KANA.search(words) and call.language != "ja"


@lru_cache(maxsize=1)
def the_card() -> NovelAI:
    return NovelAI(**read_card(Path(__file__).parent)[0])


def cards() -> list[NovelAI]:
    return [the_card()]
