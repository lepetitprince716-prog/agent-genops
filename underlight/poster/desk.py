from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Annotated, Any

from ..cards import Taken, kind, loadable, on_top
from ..hub import Answer, Call, Repair, Trouble, operation, path_of, sheets, table
from . import compositions, getting
from .browser import BrowserNotFound, one_browser
from .faces import OF_THIS_COMPUTER, faces, script_of, voices

CARD = "lettering"
_ASKED = ("words", "look", "voice", "keep_clear", "pick", "version", "shown", "anew")


def before_letters(paper: sheets.Sheet, version: sheets.Version) -> sheets.Version:
    """The picture without words. Words set once more never lie on older ones."""
    while version.card == CARD and version.source:
        version = paper.version(version.source)
    return version


@kind("unlettered")
def _unlettered(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    version = before_letters(paper, paper.version(str(given)) if given else on_top(paper))
    return Taken({name: version.id}, {name: loadable(call, paper.id, version.id)}, version.id, (version.width, version.height))


@table.tells
def _larger_with_a_band(call: Call, version: sheets.Version) -> dict[str, str]:
    shown = version.settings.get("poster", {}).get("shown", []) if version.card == CARD else []
    return {"why_larger": call.say("poster.band")} if any(one["canvas"][1] > one["tall"] + 1 for one in shown) else {}


@table.tells
def _more_typefaces(call: Call, version: sheets.Version) -> dict[str, str]:
    shown = version.settings.get("poster", {}).get("shown", []) if version.card == CARD else []
    size = getting.size_of(call, shown[0]["script"]) if shown else ""
    return {"tell_the_person": call.say("poster.more", script=shown[0]["script"], size=size)} if size else {}


def _from_the_graph(found: dict[str, Any]) -> dict[str, Any] | None:
    """What was typed into the node itself is set anew by it, so older places for the words are forgotten."""
    try:
        kept = json.loads(found["poster"]) if found.get("poster") else {}
        words = str(found["words"])
        return {"words": words, "shown": compositions.read(kept.get("shown", [])) if kept.get("words") == words else []}
    except (KeyError, ValueError, AttributeError, Trouble):
        return None


@kind("poster", back=_from_the_graph)
def _poster(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    if not isinstance(given, Mapping) or not given:
        raise Trouble("words_missing", Repair("list_cards", {"card": CARD}))
    if unknown := [key for key in given if key not in _ASKED]:
        raise Trouble("poster_unclear", detail=f"{unknown[0]} is none of {', '.join(_ASKED)}")
    if given.get("shown"):
        poster = {"words": str(given.get("words", ""))[:2000], "shown": compositions.read(given["shown"])}
    elif kept := _kept(paper, given, call.language):
        poster = kept if given.get("words", kept["words"]) == kept["words"] else _reworded(call, paper, given, kept["shown"])
    else:
        poster = _proposed(call, paper, given)
    script = poster["shown"][0]["script"]
    getting.here(call, script, {block["voice"] for one in poster["shown"] for block in one["blocks"]})
    return Taken({name: poster}, {"words": poster["words"], name: json.dumps(poster, ensure_ascii=False)})


def _kept(paper: sheets.Sheet, given: Mapping[str, Any], language: str) -> dict[str, Any] | None:
    """The poster that stays: the one that is picked, or the only one there is, unless another look or another typeface is wanted. Several stay when their words come in another script."""
    version = paper.version(str(given["version"])) if given.get("version") else on_top(paper)
    shown = version.settings.get("poster", {}).get("shown", []) if version.card == CARD else []
    if not given.get("pick"):
        words = str(given.get("words", "")).strip()
        other_script = bool(shown) and script_of(words, language) != shown[0]["script"]
        stays = (len(shown) == 1 or other_script) and not given.get("anew") and all(given.get(name) in (None, "", *({one[name] for one in shown} if len(shown) == 1 else ())) for name in ("look", "voice"))
        return version.settings["poster"] if stays and words and words != version.settings["poster"]["words"] else None
    number = given["pick"]
    if not isinstance(number, int) or not 1 <= number <= len(shown):
        raise Trouble("unknown_poster", given=number, count=len(shown), version=version.id)
    return {"words": version.settings["poster"]["words"], "shown": [shown[number - 1]]}


def _reworded(call: Call, paper: sheets.Sheet, given: Mapping[str, Any], shown: list[dict[str, Any]]) -> dict[str, Any]:
    from .setting import reword

    words = str(given["words"]).strip()[:2000]
    picture, clear = _bare(call, paper, given), _boxes(given.get("keep_clear"))
    with one_browser():
        found = _set(call, words, lambda: [made for was in shown if (made := reword(picture, was, words, getting.folder(call), keep_clear=clear, language=call.language))])
    return {"words": words, "shown": compositions.read(found)}


def _bare(call: Call, paper: sheets.Sheet, given: Mapping[str, Any]) -> Any:
    version = before_letters(paper, paper.version(str(given["version"])) if given.get("version") else on_top(paper))
    return _shares(path_of(call, paper.id, version.id))


def _set(call: Call, words: str, ask: Callable[[], Any]) -> Any:
    from .setting import NoTypeface

    try:
        found = ask()
    except BrowserNotFound:
        raise Trouble("browser_missing") from None
    except NoTypeface:
        raise getting.wanted(call, script_of(words, call.language)) from None
    if not found:
        raise Trouble("words_too_long", longest=max(words.splitlines(), key=len)[:60])
    return found


def _proposed(call: Call, paper: sheets.Sheet, given: Mapping[str, Any]) -> dict[str, Any]:
    words = str(given.get("words", "")).strip()[:2000]
    if not words:
        raise Trouble("words_missing", Repair("list_cards", {"card": CARD}))
    for name, known in (("look", compositions.LOOKS), ("voice", (*voices(), OF_THIS_COMPUTER[0]))):
        if given.get(name) and given[name] not in known:
            raise Trouble("not_a_choice", argument=name, given=given[name], choices=", ".join(known))
    script = script_of(words, call.language)
    if given.get("voice"):
        getting.here(call, script, [given["voice"]])
    from .setting import propose

    keep_clear, picture = _boxes(given.get("keep_clear")), _bare(call, paper, given)
    shown = _set(call, words, lambda: propose(picture, words, getting.folder(call), keep_clear=keep_clear, look=given.get("look", ""), voice=given.get("voice", ""), language=call.language))
    return {"words": words, "shown": compositions.read(shown)}


def _boxes(given: Any) -> list[tuple[float, float, float, float]]:
    try:
        boxes = [tuple(float(side) for side in box) for box in given or []]
        if all(len(box) == 4 and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1 for box in boxes):
            return boxes
    except (TypeError, ValueError):
        pass
    raise Trouble("poster_unclear", detail="keep_clear is a list of [left, top, right, bottom], each from 0 to 1")


def _shares(path: Any) -> Any:
    from ..circle import pixels

    return pixels.read(path).shares()


def _around_the_figure(picture: Any) -> str:
    """A small mask for letters that stand behind the figure, as an address the page can use at once."""
    import base64
    import io

    import numpy as np
    from PIL import Image

    from .scene import flat_figure

    if (figure := flat_figure(picture)) is None:
        return ""
    around = np.zeros((*figure.shape, 4), np.uint8)
    around[..., 3] = np.rint((1 - figure) * 255)
    small = Image.fromarray(around)
    small.thumbnail((1000, 1000))
    out = io.BytesIO()
    small.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


@operation(doors=("page",))
def take_letters(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version. Empty takes the one on top."] = "") -> Answer:
    """What the page needs to set words on a picture: the picture without words, what is in it, the typefaces, and the words it wore before."""
    from .scene import read_scene

    paper = sheets.read(call, sheet)
    worn = paper.version(version) if version else on_top(paper)
    bare = before_letters(paper, worn)
    where, picture = getting.folder(call), _shares(path_of(call, paper.id, bare.id))
    return Answer({
        "version": bare.id, "file": bare.picture, "scene": read_scene(picture), "cutout": _around_the_figure(picture),
        "poster": worn.settings.get("poster") if worn.card == CARD else None, "wrote": next((version.settings["poster"]["words"] for version in reversed(paper.versions) if version.card == CARD and version.settings.get("poster")), ""), "voices": voices(),
        "faces": [{"id": face.id, "voice": face.voice, "scripts": face.scripts, "weight": face.weight, "whole": face.whole, "ours": face.ours, "lacks": face.lacks, "file": face.file, "bytes": face.bytes, "ready": face.ready(where), "url": f"/underlight/font/{face.id}"} for face in faces()],
    })
