"""A card of one's own, changed by talking about it. Every change can be taken back, one after the other."""
from __future__ import annotations

import copy
import json
from typing import Any

from ..cards import SIZE, Dial, shelf, whole
from ..hub import Call, Trouble, near, places
from . import knobs, making, needs
from .own_card import FOLDER, OwnCard, named, plainly

File = dict[str, Any]


class Draft:
    """The two files of a card while they are being changed."""

    def __init__(self, call: Call, card: OwnCard) -> None:
        self.call, self.folder, self.before = call, call.places.data / FOLDER / card.id, card
        self.card: File = json.loads((self.folder / "card.json").read_text(encoding="utf-8"))
        graph = self.folder / "graphs" / "graph.json"
        self.graph: File | None = json.loads(graph.read_text(encoding="utf-8")) if graph.is_file() else None

    @property
    def own(self) -> File:
        return self.card["own"]

    def keep(self) -> None:
        """What was there goes on the pile first."""
        pile = self.folder / "before"
        number = 1 + max((int(path.stem) for path in pile.glob("*.json")), default=0)
        now = Draft(self.call, self.before)
        places.write(pile / f"{number:04}.json", json.dumps({"card": now.card, "graph": now.graph}, ensure_ascii=False))
        self.write()

    def write(self) -> None:
        if self.graph:
            places.write(self.folder / "graphs" / "graph.json", plainly(self.graph))
        places.write(self.folder / "card.json", plainly(self.card))

    def take_back(self) -> bool:
        pile = sorted((self.folder / "before").glob("*.json"))
        if not pile:
            return False
        kept = places.read(pile[-1])
        self.card, self.graph = kept["card"], kept["graph"]
        self.write()
        pile[-1].replace(pile[-1].with_suffix(".undone"))
        return True


def outside(draft: Draft) -> list[str]:
    """What stands on the outside now, in its order."""
    return [knob.id for knob in _shown(draft)]


def put(draft: Draft, out: list[str], into: list[str], fixed: dict[str, Any]) -> None:
    """Settings go out, go in, or get a value for good and go in with it."""
    if not draft.graph:
        return _put_of_steps(draft, out, into, fixed)
    shown, inside = _shown(draft), {knob["id"]: knob for knob in draft.own["inside"]}
    fixed = _spelled(draft, fixed)
    everything = {**{knob.id: knob for knob in shown}, **{id: knobs.of_kept(kept) for id, kept in inside.items()}}
    for name in [*_ids(out), *_ids(into), *fixed]:
        if name not in everything:
            raise Trouble("no_such_knob", given=name, nearest=", ".join(near(name, everything)))
    for name, value in fixed.items():
        everything[name] = _set(draft, everything[name], value)
    wanted = [id for id in dict.fromkeys([*(knob.id for knob in shown), *_ids(out)]) if id not in {*_ids(into), *(name for name in fixed if name not in _ids(out))}]
    if making.count(wanted) > making.MOST:
        raise Trouble("too_many_knobs", most=making.MOST, given=making.count(wanted))
    chosen = [everything[id] for id in wanted]
    draft.card["controls"] = making.controls(chosen, any(control["id"] == "seed" for control in draft.card["controls"]))
    draft.card["choices"][0]["dials"] = making.dials(chosen)
    draft.own["inside"] = [knobs.kept(knob) for id, knob in everything.items() if id not in wanted]
    _bind(draft, chosen)


def _bind(draft: Draft, chosen: list[knobs.Knob]) -> None:
    sheet = draft.graph["_sheet"]
    known = {name: places for name, places in sheet["bind"].items() if name in ("prompt", "seed", *draft.card["takes"])}
    sheet["bind"] = {**known, **{knob.id: list(knob.to) for knob in chosen}}
    for card in sheet["cards"].values():
        fixed = [item for item in card.get("show", ()) if item["control"] in known]
        parts = {*card["parts"]}
        mine = [{"control": knob.id, "label": f"knob.{knob.id}"} for knob in chosen if all(place.rpartition(".")[0] in parts for place in knob.to)]
        if "show" in card or mine:
            words = [item for item in fixed if item["control"] == "prompt"]
            card["show"] = [*words, *mine, *(item for item in fixed if item["control"] != "prompt")]


def _shown(draft: Draft) -> list[knobs.Knob]:
    if not draft.graph:
        return []
    bind, found = draft.graph["_sheet"]["bind"], []
    dials = {dial["id"]: dial for dial in draft.card["choices"][0].get("dials", ())}
    kinds = {control["id"]: control["kind"] for control in draft.card["controls"] if control["kind"] in ("switch", "words")}
    for name, to in bind.items():
        base = draft.own["called"].get(name, {}).get("is", name)
        node, _, port = to[0].rpartition(".") if to else ("", "", "")
        if name in dials or name in kinds:
            dial = dials.get(name, {})
            found.append(knobs.Knob(name, base, kinds.get(name) or ("choice" if dial.get("tried") else "number"), draft.graph[node]["inputs"][port], tuple(to), low=dial.get("low", 0), high=dial.get("high", 0), step=dial.get("step", 0), options=tuple(dial.get("tried", ()))))
    order = [*dials, *kinds]
    return sorted(found, key=lambda knob: order.index(knob.id))


def on_page(draft: Draft, language: str) -> list[File]:
    """Every setting as a page shows it, those outside first. Width and height are one to a person."""
    if not draft.graph:
        return _on_page_of_steps(draft, language)
    called = draft.own.get("called", {})
    every = [*((knob.id, knob.value, True) for knob in _shown(draft)), *((kept["id"], kept["value"], False) for kept in draft.own["inside"])]
    height = next((value for id, value, _ in every if id == "height"), None)
    return [
        {"id": id, "name": named({"is": id, **{name: said for name, said in called.get(id, {}).items() if name != "of"}}, language), "of": called.get(id, {}).get("of", ""), "value": f"{value} × {height}" if id == "width" and height else value, "out": out}
        for id, value, out in every if id != "height" or not any(other == "width" for other, *_ in every)
    ]


def _on_page_of_steps(draft: Draft, language: str) -> list[File]:
    own, found = draft.own, []
    for number, step in enumerate(own["steps"], 1):
        card = shelf.card(step["card"])
        choice = card.choice(step["model"])
        now = {**card.tested(choice), **step["settings"]}
        for dial in choice.dials:
            if dial.id == "height" or number > 1 and dial.id == "width":  # a later picture has the size of the one before it
                continue
            id = dial.id if number == 1 else f"{dial.id}_{number}"
            out = id not in own.get("hidden", ()) if number == 1 else id in own.get("out", ())
            found.append({"id": id, "name": named({"is": dial.id}, language), "of": draft.call.say(f"card.{card.id}.name"), "value": f"{now['width']} × {now['height']}" if dial.id == "width" else now.get(dial.id), "out": out})
    return sorted(found, key=lambda one: not one["out"])


def _set(draft: Draft, knob: knobs.Knob, value: Any) -> knobs.Knob:
    if knob.kind == "number":
        value = Dial(knob.id, min(knob.low, whole(float(value))) if isinstance(value, (int, float)) else knob.low, knob.high, knob.step).fitted(value)
    elif knob.kind == "switch":
        value = value in (True, "true", "yes", "on", 1)
    elif knob.kind == "choice":
        value = _of_list(draft, knob, str(value))
    for place in knob.to:
        node, _, port = place.rpartition(".")
        draft.graph[node]["inputs"][port] = value
    return knobs.Knob(**{**knob.__dict__, "value": value, "options": tuple(dict.fromkeys([str(value), *knob.options])) if knob.kind == "choice" else knob.options})


def _of_list(draft: Draft, knob: knobs.Knob, value: str) -> str:
    """One of the words ComfyUI has for this input today."""
    node, _, port = knob.to[0].rpartition(".")
    kind = draft.graph[node]["class_type"]
    options = needs.options(needs.installed(draft.call, {kind}), kind, port) or list(knob.options)
    found = value if value in options else needs.nearest_name(value, options)
    if not found:
        raise Trouble("not_a_choice", argument=knob.id, given=value, choices=", ".join(near(value, options)))
    return found


def _spelled(draft: Draft, fixed: dict[str, Any]) -> dict[str, Any]:
    """A shape is a word for two numbers."""
    shapes = next((control["options"] for control in draft.card["controls"] if control["id"] == "shape"), {})
    if "shape" in fixed and fixed["shape"] in shapes:
        return {**{name: value for name, value in fixed.items() if name != "shape"}, **shapes[fixed["shape"]]}
    if "shape" in fixed:
        raise Trouble("not_a_choice", argument="shape", given=fixed["shape"], choices=", ".join(shapes) or "-")
    return fixed


def _ids(names: list[str]) -> list[str]:
    return [each for name in names for each in (SIZE if name in ("size", "shape", *SIZE) else (name,))]


def _put_of_steps(draft: Draft, out: list[str], into: list[str], fixed: dict[str, Any]) -> None:
    """The first step shows what its card shows. A setting of a later one goes out by its number: `denoise_2`."""
    steps, hidden, shown = draft.own["steps"], [*draft.own.get("hidden", [])], [*draft.own.get("out", [])]
    first = shelf.card(steps[0]["card"])
    choice = first.choice(steps[0]["model"])
    fixed = first.spelled_out(fixed, choice)
    for name, value in fixed.items():
        number, setting, card, its = _of_step(steps, name)
        steps[number]["settings"][setting] = card.settings({setting: value}, its, card.known(draft.call, its))[setting]
    for name in [*_ids(into), *fixed]:
        number, setting, *_ = _of_step(steps, name)
        shown = [each for each in shown if each != name]
        hidden += [name] if number == 0 and name not in hidden else []
    for name in _ids(out):
        number, setting, card, its = _of_step(steps, name)
        hidden = [each for each in hidden if each != name]
        shown += [name] if number and name not in shown else []
    draft.own["hidden"], draft.own["out"] = hidden, shown
    there = [dial.id for dial in choice.dials if dial.id not in hidden]
    if making.count([*there, *shown]) > max(making.MOST, making.count(there)):
        raise Trouble("too_many_knobs", most=making.MOST, given=making.count([*there, *shown]))


def _of_step(steps: list[File], name: str) -> tuple[int, str, shelf.Card, shelf.Choice]:
    plain, _, end = name.rpartition("_")
    number = int(end) - 1 if plain and end.isdigit() and 2 <= int(end) <= len(steps) else 0
    setting = plain if number else name
    card = shelf.card(steps[number]["card"])
    choice = card.choice(steps[number]["model"])
    if not card.has(setting, choice):
        known = [dial.id if not turn else f"{dial.id}_{turn + 1}" for turn, step in enumerate(steps) for its in [shelf.card(step["card"])] for dial in its.choice(step["model"]).dials]
        raise Trouble("no_such_knob", given=name, nearest=", ".join(near(name, known)) if known else "-")
    return number, setting, card, choice


def stand_in(draft: Draft, instead: dict[str, str]) -> None:
    """Another file of the same list takes the place of one that nobody has."""
    if not draft.graph:
        raise Trouble("no_file_in_steps", card=draft.own["name"])
    for wanted, other in instead.items():
        ends = [(name, port) for name, node in draft.graph.items() if name != "_sheet" for port, value in node["inputs"].items() if isinstance(value, str) and needs.plain(value).lower() == needs.plain(wanted).lower()]
        if not ends:
            raise Trouble("no_such_model_in_it", given=wanted, card=draft.own["name"])
        for name, port in ends:
            kind = draft.graph[name]["class_type"]
            options = needs.options(needs.installed(draft.call, {kind}), kind, port) or []
            found = other if other in options else needs.nearest_name(other, options)
            if not found:
                raise Trouble("not_a_choice", argument=port, given=other, choices=", ".join(near(other, options)) or "-")
            draft.graph[name]["inputs"][port] = found
        draft.own.setdefault("stands_in", {})[needs.plain(wanted)] = other


def each_time(draft: Draft, styles: list[Any]) -> None:
    """The styles a card wears by itself. An empty list takes them off."""
    draft.own["wears"] = {"styles": copy.deepcopy(styles)} if styles else {}


def add_step(draft: Draft, card: str, settings: dict[str, Any], words: str) -> None:
    its = shelf.card(card)
    if its.id == draft.before.id:
        raise Trouble("steps_inside_steps", card=draft.own["name"])
    choice = its.choices[0] if "model" not in settings else its.choice(str(settings["model"]))
    settings = {name: value for name, value in settings.items() if name != "model"}
    kept = its.settings({name: value for name, value in settings.items() if name not in its.takes}, choice, its.known(draft.call, choice)) if settings else {}
    hand = [name for name, what in its.takes.items() if what == "mark"]
    step = {
        "card": its.id, "model": choice.id, **({"idea": words, "prompt": words} if words else {}),
        "settings": {**{name: value for name, value in kept.items() if name in settings}, **{name: value for name, value in settings.items() if name in its.takes}}, **({"hand": hand} if hand else {}),
    }
    draft.own.setdefault("steps" if draft.own["kind"] == "steps" else "then", []).append(step)


def drop_step(draft: Draft, number: int) -> None:
    whole = draft.own["kind"] == "steps"
    pile = draft.own["steps"][1:] if whole else draft.own.get("then", [])
    if not 2 <= number <= len(pile) + 1:
        raise Trouble("no_such_step", given=number, count=len(pile) + 1)
    del pile[number - 2]
    draft.own.update({"steps": [draft.own["steps"][0], *pile]} if whole else {"then": pile})
    if "out" in draft.own:
        draft.own["out"] = _without_step(draft.own["out"], number)


def _without_step(names: list[str], number: int) -> list[str]:
    """The settings of that step go with it, and those of the later ones take the number their step has now."""
    turns = [(setting, int(turn)) for setting, _, turn in (name.rpartition("_") for name in names)]
    return [f"{setting}_{turn - (turn > number)}" for setting, turn in turns if turn != number]
