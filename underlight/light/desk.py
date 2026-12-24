from __future__ import annotations

import json
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any

from ..cards import Taken, first_part, holding, kind, loadable, on_top, shelf
from ..hub import Answer, Call, Repair, Trouble, operation, path_of, sheets, turned
from . import lamps

CARD = "light"
_FEEL = ("picture", "depth_model", "depth", "forms")


@kind("unlit")
def _unlit(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The picture before any lamp. Lamps that are moved once more start from it, so light never piles up."""
    version = before_lamps(paper, paper.version(str(given)) if given else on_top(paper))
    return Taken({name: version.id}, {name: loadable(call, paper.id, version.id)}, version.id, (version.width, version.height))


def _from_the_graph(found: dict[str, Any]) -> list[dict[str, float]] | None:
    try:
        return lamps.told(lamps.from_node(found))
    except (KeyError, TypeError, ValueError):
        return None


def _said(call: Call, kept: list[dict[str, float]]) -> str:
    return lamps.in_words(call, lamps.read(kept))


@kind("lamps", back=_from_the_graph, words=_said, fits=lambda given: lamps.told(lamps.read(given)))
def _lamps(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    if not given:
        raise Trouble("lamps_missing", Repair("list_cards", {"card": CARD}))
    read = lamps.read(given)
    return Taken({name: lamps.told(read)}, lamps.to_node(read))


@shelf.kind(takes="lamps")
class Lighting(shelf.Card):
    keeps_all = True

    def real_names(self, name: str, choice: shelf.Choice) -> list[str]:
        """The values of a lamp are named alone too."""
        return ["lamps"] if name in lamps.NAMES else super().real_names(name, choice)

    def joined(self, given: dict[str, Any], lies: Mapping[str, Any]) -> dict[str, Any]:
        """One value, or a lamp that does not say where it hangs, changes the lamp in its place and leaves everything else of them as it is."""
        named = {name: given[name] for name in lamps.NAMES if name in given}
        rest, said = {name: value for name, value in given.items() if name not in named}, given.get("lamps") or [{}]
        said = [said] if isinstance(said, dict) else said
        if not named and "lamps" not in given or not isinstance(said, list) or not all(isinstance(one, dict) for one in said):
            return given
        said, there = [{**named, **said[0]}, *said[1:]], lies.get("lamps") or []
        if any({"x", "y"} <= one.keys() for one in said):
            return {**rest, "lamps": said}
        return {**rest, "lamps": [*({**(there[place] if place < len(there) else {}), **one} for place, one in enumerate(said)), *there[len(said):]]}

    def asked(self, call: Call, paper: sheets.Sheet | None, given: dict[str, Any]) -> dict[str, Any]:
        before = holding.before(paper, self) if call.door != "page" else None
        return given if call.door == "page" else {**given, "settings": self.joined(given["settings"], before.settings if before and before.on_top else {})}

    def knobs(self, call: Call) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
        """The same rulers as on the lamp of the page, and where it hangs, which is dragged there."""
        def one(name: str, place: int) -> dict[str, Any]:
            low, high = lamps.LIMITS[name]
            return {"id": name, "kind": "number", "of": "lamps", "at": place, "name": call.say(f"lamp.{name}"), "low": 0.05 if place and name == "strength" else low, "high": high, "step": 0.05, "ends": [call.say(f"lamp.{name}.{end}") for end in ("low", "high")], "usual": True}

        named = [{"name": call.say("lamp.one")}, {"name": call.say("lamp.two"), "begins": lamps.told([lamps.NEXT])[0], "away": call.say("lamp.off")}]
        return [one(name, place) for place in range(len(named)) for name in lamps.NAMES], {"lamps": named}


@operation(doors=("page",))
def take_lamp(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version. Empty takes the one on top."] = "", wait: Annotated[bool, "Stay until the forms are felt."] = False) -> Answer:
    """What the page needs to hold a lamp over a picture. The forms are felt first when nobody did; ask again, and wait, while `forms` is empty."""
    paper = sheets.read(call, sheet)
    lit = paper.version(version) if version else on_top(paper)
    picture = before_lamps(paper, lit)
    key = _forms(call, paper.id, picture, min(call.patience, 20) if wait else 0)
    shone = {**lit.settings, **turned.values(lit.turned)} if lit.card == CARD else {}
    return Answer({
        "version": picture.id, "file": picture.picture, "forms": f"/underlight/forms/{key}" if key else "",
        "lamps": shone.get("lamps") or lamps.told([lamps.Lamp()]), "background": bool(shone.get("background")),
        "second": lamps.told([lamps.NEXT])[0], **turned.reason(lit.turned),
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

    from ..circle import pixels
    from . import shade, store
    from .lamps import read

    path = path_of(call, sheet, version)
    forms = store.read(call.places.data, store.key_of(path))
    if forms is None:
        raise Trouble("forms_gone", Repair("take_lamp", {"sheet": sheet, "version": version}))
    own = pixels.read(path)
    values = own.values if own.most == 255 else np.rint(own.values / (own.most / 255)).astype(np.uint8)
    image = Image.fromarray(values if values.shape[2] > 1 else values[..., 0])
    image.thumbnail((900, 900))
    small = pixels.Pixels(np.asarray(image).reshape(image.height, image.width, -1))
    lit = small.with_change(np.ones(image.size[::-1], bool), shade.lit(small.shares(), forms, read(lamps), background))
    folder = Path(folder_paths.get_temp_directory())
    folder.mkdir(parents=True, exist_ok=True)
    name = f"underlight-lamp-{sheet}-{version}.webp"
    Image.fromarray(lit.values).save(folder / name, quality=88, method=0, icc_profile=own.profile)
    return Answer({"picture": f"/api/view?filename={name}&type=temp&at={time.monotonic_ns()}"})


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


def before_lamps(paper: sheets.Sheet, version: sheets.Version) -> sheets.Version:
    while version.card == CARD and version.source:
        version = paper.version(version.source)
    return version


def _forms(call: Call, sheet: str, version: sheets.Version, seconds: float) -> str:
    """The name the forms are kept under, or nothing when they are not ready after this long."""
    from . import store

    key = store.key_of(path_of(call, sheet, version.id))
    kept, values = store.path_of(call.places.data, key), {"picture": loadable(call, sheet, version.id)}
    return key if first_part.ready(call, CARD, _FEEL, values, kept, seconds, lambda: Trouble("forms_gone", Repair("take_lamp", {}))) else ""
