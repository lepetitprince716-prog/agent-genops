from __future__ import annotations

import json
import re
import secrets
from pathlib import Path
from typing import Annotated, Any

from ..cards import shelf
from ..hub import Answer, Call, Next, Repair, Trouble, events, operation, places
from . import carried, gist, making, work
from .own_card import FOLDER, OwnCard, look_again

_CARD = "The id of the card. Empty: the one made last."


@operation(offline=True)
def list_own_cards(call: Call) -> Answer:
    """The cards the person made themselves, and the workflow that was read last."""
    own = [card for card in shelf.cards().values() if isinstance(card, OwnCard)]
    return Answer({"own_cards": [{"id": card.id, "name": card.own["name"], "envelope": card.envelope, "takes": card.takes, "from": card.own.get("from", {}).get("title", "")} for card in own]})


@operation()
def read_workflow(
    call: Call,
    file: Annotated[str, "Full path of a workflow (.json), or of a picture or clip that carries one. Empty: the one read last."] = "",
    workflow: Annotated[str, "Its number, w-..., to read it once more."] = "",
) -> Answer:
    """Read a ComfyUI workflow somebody found: what it takes and gives, which models and packs it needs and which of them are here, and every setting. Nothing runs and nothing is installed."""
    found = work.read(call, carried.open_file(_found(call, file))) if file else work.again(call, workflow)
    if call.door == "page":
        return Answer(gist.facts(found))
    return Answer({"workflow": found.id, "gist": gist.told(found)}, Next("make_card", {"workflow": found.id, "name": "...", "outside": making_ids(found)}, call.say("workshop.next.choose")))


@operation(writes=True)
def make_card(
    call: Call,
    name: Annotated[str, "What the person calls it, in their language: a few words that say what it does."],
    workflow: Annotated[str, "Its number, w-... from read_workflow. Empty: the one read last."] = "",
    promise: Annotated[str, "One plain sentence in their language: what goes in and what comes out."] = "",
    outside: Annotated[list[str], "The settings people really turn, five at most, by their ids. Width and height count as one: size. Empty: the most telling ones."] = [],
    envelope: Annotated[str, "Where it lies: draw, lines, colour, edit, move, solid or finish. Empty: by what it takes and gives."] = "",
    writing: Annotated[str, "Two or three lines for the AI that writes for it: how these words want to be written, from what the workflow shows."] = "",
) -> Answer:
    """Make a card of a workflow that was read. From then on it is used like any other card, with make."""
    found = work.again(call, workflow)
    id = free_id(name)
    card, graph = making.build(found, id, name.strip(), promise.strip(), envelope, outside, {})
    card["own"]["writing"] = _writing(found, writing)
    keep(call, id, card, graph)
    return _made(call, id, found)


def _made(call: Call, id: str, found: work.Work) -> Answer:
    card = shelf.card(id)
    told = {"card": id, "name": card.own["name"], "envelope": card.envelope, "outside": [dial.id for dial in card.choices[0].dials] + [control.id for control in card.own_controls() if control.kind != "seed"], "takes": card.takes}
    try:
        card.ready(call, card.choices[0])
    except Trouble as trouble:
        said = trouble.told(call.language)
        repair = said["repairs"][0] if said["repairs"] else None
        return Answer({**told, "before_it_draws": said["say"]}, Next(repair["do"], repair["with"], repair["say"]) if repair else None)
    return Answer(told, Next("make", {"card": id, **({"prompt": "..."} if "idea" in card.takes else {})}, call.say("workshop.next.use")))


def keep(call: Call, id: str, card: dict[str, Any], graph: dict[str, Any]) -> None:
    folder = call.places.data / FOLDER / id
    places.write(folder / "graphs" / "graph.json", plainly(graph))
    places.write(folder / "card.json", plainly(card))
    look_again()
    events.tell("cards", card=id)


def plainly(data: Any, deep: int = 3) -> str:
    """JSON one reads at a glance: a line for each thing, short lists beside each other."""
    def written(value: Any, level: int) -> str:
        short = json.dumps(value, ensure_ascii=False)
        if not isinstance(value, (dict, list)) or not value or level >= deep or len(short) <= 110 and level > 0:
            return short
        pad = " " * (level + 1)
        inside = [f"{pad}{json.dumps(name, ensure_ascii=False)}: {written(each, level + 1)}" for name, each in value.items()] if isinstance(value, dict) else [f"{pad}{written(each, level + 1)}" for each in value]
        ends = "{}" if isinstance(value, dict) else "[]"
        return f"{ends[0]}\n" + ",\n".join(inside) + f"\n{' ' * level}{ends[1]}"

    return written(data, 0) + "\n"


def free_id(name: str) -> str:
    plain = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:32] if name.isascii() else ""
    known = shelf.cards()
    if plain and plain not in known:
        return plain
    while (id := f"{plain or 'own'}_{secrets.token_hex(2)}") in known:
        pass
    return id


def making_ids(found: work.Work) -> list[str]:
    return [knob.id for knob in making.pick(found.knobs, []) if knob.id != "height"]


def _writing(found: work.Work, said: str) -> str:
    wanted = found.words[0]
    if not wanted:
        return ""
    came = str(found.graph[wanted[0][0]]["inputs"][wanted[0][1]]).strip()[:600]
    return "\n".join(filter(None, [said.strip(), f"The words it came with, for their form and not for what they show: {came}" if came else ""]))


def _found(call: Call, file: str) -> Path:
    """The page only names what was laid into the input folder. The person's own AI and the terminal can read the disk anyway."""
    folder = call.places.input.resolve()
    path = (folder / file.strip().strip('"')).resolve()
    if not path.is_file() or call.door == "page" and not path.is_relative_to(folder):
        raise Trouble("no_such_file", Repair("read_workflow", {"file": "..."}), given=file)
    return path
