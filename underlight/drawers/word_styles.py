"""Styles of our list that are only words: a model that knows them needs no file. They lie in the drawer like any other style."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from ..hub import Call, texts
from ..models import called, catalogue
from .facts import Facts
from .files import File
from .library import Thing, dressed


def word_styles(call: Call) -> list[Thing]:
    return [_thing(call, style) for style in catalogue()["styles"].values() if not style["files"]]


def _thing(call: Call, style: dict) -> Thing:
    file = File(style["id"], "style", "", style["id"], Path(style["id"]), Path(), 0, "0-0")
    in_all = " ".join(texts.worded(language, called(style["id"])) for language in texts.LANGUAGES)
    facts = Facts(title=texts.worded(call.language, called(style["id"])), triggers=(style["words"],), words=(in_all, *style["likes"]))
    return replace(dressed(Thing(file, facts, read=True)), words_for=style["base"])
