from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Annotated, Any

from ..cards import Taken, kind, loadable, not_here, on_top, shelf
from ..hub import Answer, Call, Repair, Trouble, jobs, operation, sheets
from ..hub.pictures import path_of
from ..models import as_comfy_names, missing
from . import lamps

CARD = "light"
_FEEL = ("picture", "depth_model", "depth", "forms")
_asked: dict[str, str] = {}
_one_at_a_time = threading.Lock()


@kind("unlit")
def _unlit(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The picture before any lamp. Lamps that are moved once more start from it, so light never piles up."""
    version = _before_lamps(paper, paper.version(str(given)) if given else on_top(paper))
    return Taken({name: version.id}, {name: loadable(call, paper.id, version.id)}, version.id, (version.width, version.height))


def _from_the_graph(found: dict[str, Any]) -> list[dict[str, float]] | None:
    try:
        return lamps.told(lamps.from_node(found))
    except (KeyError, TypeError, ValueError):
        return None


def _said(call: Call, kept: list[dict[str, float]]) -> str:
    return lamps.in_words(call, lamps.read(kept))


@kind("lamps", back=_from_the_graph, words=_said)
def _lamps(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    if not given:
        raise Trouble("lamps_missing", Repair("list_cards", {"card": CARD}))
    read = lamps.read(given)
    return Taken({name: lamps.told(read)}, lamps.to_node(read))


@operation(doors=("page",))
def take_lamp(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version. Empty takes the one on top."] = "", wait: Annotated[bool, "Stay until the forms are felt."] = False) -> Answer:
    """What the page needs to hold a lamp over a picture. The forms are felt first when nobody did; ask again, and wait, while `forms` is empty."""
    paper = sheets.read(call, sheet)
    lit = paper.version(version) if version else on_top(paper)
    picture = _before_lamps(paper, lit)
    key = _forms(call, paper.id, picture, min(call.patience, 20) if wait else 0)
    shone = lit.settings if lit.card == CARD else {}
    return Answer({
        "version": picture.id, "file": picture.picture, "forms": f"/underlight/forms/{key}" if key else "",
        "lamps": shone.get("lamps") or lamps.told([lamps.Lamp()]), "background": bool(shone.get("background")),
    })


@operation(doors=("page",))
def shine(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    version: Annotated[str, "Which version."],
    lamps: Annotated[list[dict[str, float]], "One or two lamps."],
    background: Annotated[bool, "Also light what lies far away."] = False,
) -> Answer:
    """A small picture of what these lamps do, for a browser that cannot draw it itself."""
    import folder_paths
    import numpy as np
    from PIL import Image

    from . import shade, store
    from .lamps import read

    path = path_of(call, sheet, version)
    forms = store.read(call.places.data, store.key_of(path))
    if forms is None:
        raise Trouble("forms_gone", Repair("take_lamp", {"sheet": sheet, "version": version}))
    with Image.open(path) as opened:
        image = opened.convert("RGB")
    image.thumbnail((900, 900))
    lit = shade.lit(np.asarray(image, np.float32) / 255, forms, read(lamps), background)
    folder = Path(folder_paths.get_temp_directory())
    folder.mkdir(parents=True, exist_ok=True)
    name = f"underlight-lamp-{sheet}-{version}.jpg"
    Image.fromarray((lit * 255).round().astype(np.uint8)).save(folder / name, quality=88)
    return Answer({"picture": f"/view?filename={name}&type=temp&at={time.monotonic_ns()}"})


@operation(doors=("page",))
def name_light(call: Call, lamps: Annotated[list[dict[str, float]], "One or two lamps."]) -> Answer:
    """The lamps in words, such as "from the left, warm, soft"."""
    from .lamps import in_words, read

    return Answer({"words": in_words(call, read(lamps))})


@operation(doors=("page",))
def ask_for_light(call: Call, wish: Annotated[str, "The person's words about the light."]) -> Answer:
    """What the person copies into the chat of an AI that cannot reach the desk, so that it can place the lamps."""
    letter = Path(__file__).with_name("letter.md").read_text(encoding="utf-8")
    return Answer({"letter": letter.format(wish=wish.strip())})


@operation(doors=("page",))
def lamps_in_answer(call: Call, answer: Annotated[str, "What the person's AI wrote back."]) -> Answer:
    """The lamps in an answer, whatever the chat wrapped around them. The last ones count: an AI may repeat the example first."""
    read = json.JSONDecoder(strict=False)
    text = answer.translate({0x201C: '"', 0x201D: '"', 0xA0: " "})
    found, at = None, text.find("{")
    while at >= 0:
        try:
            given, end = read.raw_decode(text, at)
        except ValueError:
            end = at + 1
        else:
            found = given if "lamps" in given or not found else found
        at = text.find("{", end)
    if not found:
        raise Trouble("wrong_lamps", given=answer.strip()[:120])
    return Answer({"lamps": lamps.told(lamps.read(found.get("lamps", found))), "background": found.get("background") is True})


def _before_lamps(paper: sheets.Sheet, version: sheets.Version) -> sheets.Version:
    while version.card == CARD and version.source:
        version = paper.version(version.source)
    return version


def _forms(call: Call, sheet: str, version: sheets.Version, seconds: float) -> str:
    """The name the forms are kept under, or nothing when they are not ready after this long."""
    from . import store

    data, key = call.places.data, store.key_of(path_of(call, sheet, version.id))
    until = time.monotonic() + seconds
    while not store.path_of(data, key).is_file():
        with _one_at_a_time:
            prompt = _asked.get(key) or _asked.setdefault(key, _feel(call, sheet, version))
        failed = _failed(call, prompt)
        if failed and not store.path_of(data, key).is_file():
            _asked.pop(key, None)
            raise failed
        if time.monotonic() > until:
            return ""
        time.sleep(0.15)
    _asked.pop(key, None)
    return key


def _feel(call: Call, sheet: str, version: sheets.Version) -> str:
    """The first half of the card's own graph: depth, and the forms made of it."""
    card = shelf.card(CARD)
    choice = card.choices[0]
    if absent := missing(call, choice.model):
        raise not_here(call, choice, absent)
    graph = as_comfy_names(call, choice.model, card.graph(choice, {"picture": loadable(call, sheet, version.id)}))
    prompt = str(uuid.uuid4())
    graph["forms"]["inputs"]["asked"] = prompt  # ComfyUI would answer a graph it knows from memory, and the forms that were cleared away would stay away
    call.running().post("/prompt", {"prompt": {name: graph[name] for name in _FEEL}, "prompt_id": prompt, "client_id": jobs.CLIENT}, timeout=40)
    return prompt


def _failed(call: Call, prompt: str) -> Trouble | None:
    """Why there are no forms although the work is over. While it goes on, nothing."""
    entry = call.running().get(f"/history/{prompt}").get(prompt)
    if entry is None:
        return None
    said = dict((entry.get("status") or {}).get("messages") or [])
    if error := said.get("execution_error"):
        return jobs.explained(call, jobs.Failure(error.get("exception_type", ""), str(error.get("exception_message", "")).strip(), error.get("node_type", ""), "".join(error.get("traceback") or [])))
    return Trouble("forms_gone", Repair("take_lamp", {}))
