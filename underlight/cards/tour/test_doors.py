"""The same order through the chat, the page and ComfyUI's editor is the same job, for every card and every model it offers.

Nothing draws here and no model is there. The editor's own scripts run in Node.js on the fields of the sheet. What a hand on the page
sends and what a whole editor sends is found out by the walk over all cards, `python -m underlight.cards.tour`."""
import json
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

import underlight.hub.table  # noqa: F401
from underlight.canvas import definitions as defs
from underlight.canvas.compare import differences
from underlight.canvas.cwc.nodedefs.derive import widget_layout
from underlight.canvas.test_canvas import runs
from underlight.cards import drawing, from_editor, pretend, shelf
from underlight.cards.tour import given
from underlight.cards.tour.same import framed
from underlight.finish import desk as finishing
from underlight.hub import jobs, operations, places, sheets
from underlight.hub.call import Call
from underlight.poster import getting, setting
from underlight.poster.test_card import poster

NODES = {name: entry for path in sorted(places.PACK.glob("*/captured/object_info.json")) for name, entry in json.loads(path.read_text(encoding="utf-8")).items()}
SEED = 20261223
OTHERWISE = {
    "a hand writes a sentence and the desk puts the words of its model around it; an AI writes for the model itself": lambda order, chat, page: chat == order["prompt"] and isinstance(page, str) and framed(chat, page),
    "asked for once more with nothing changed it would be the same picture, so it is another try": lambda order, chat, again: chat == SEED and isinstance(again, int),
}
"""Why a door sends something else on purpose, and how that is known. Whatever is not named here is a fault."""
WORDS, ANOTHER_TRY = OTHERWISE


@dataclass
class Visit:
    """What each door sent. `again` came from the page with the sheet of the chat on it and nothing changed, `turned` from the chat with `turns`."""

    name: str
    order: dict
    chat: dict
    page: dict
    again: dict
    laid: dict
    sheet: dict
    turns: dict
    turned: dict

    @property
    def by_hand(self):
        """The turns as ComfyUI's own fields offer them: the word of the graph, not the option's name."""
        card = shelf.card(self.order["card"])
        words = {control.id: control.options for control in card.own_controls(card.choice(self.order["model"]))}
        return {name: words.get(name, {}).get(value, {}).get(name, value) if isinstance(value, str) else value for name, value in self.turns.items()}

    @property
    def has_seed(self):
        return "seed" in self.laid["document"]["extra"]["underlight"]["recipe"]["bind"]


def every():
    """Each card that draws, with each of its models. A card that opens another one has the model it names."""
    for id in (*shelf.ours(), *shelf.entries()):
        if not given.of(id).do:
            entry = shelf.entries().get(id)
            only = entry.first["with"].get("model") if entry else None
            yield from ((id, choice) for choice in shelf.card(id).choices if only in (None, choice.id))


class Desk:
    """A desk that takes every order up to the queue."""

    def __init__(self, root):
        self.places = places.Places(places.PACK, root, root / "user", root / "input", root / "output", {})
        (root / "input").mkdir()
        (root / "output").mkdir()
        self.comfy = pretend.comfy()
        self.sent = None
        pretend.one_at_a_time(self.call("page"))

    def call(self, door):
        return Call("en", door, self.places, self.comfy)

    def start(self, call, graph, sheet, version, *_, **__):
        self.sent = {"graph": graph, "sheet": sheet, "version": version}

    def do(self, door, step, **asked):
        self.sent = None
        answer = operations.run(step, asked, self.call(door))
        if not answer["ok"]:
            raise AssertionError(f"{door} {step}: {answer['trouble'].get('say')} {json.dumps(answer['trouble'], default=str)[:600]}")
        return answer

    def file(self, sheet):
        return self.places.data / "sheets" / f"{sheet}.json"

    def drawn(self, sheet, version, gives):
        """What a finished drawing leaves on its sheet."""
        shutil.copyfile(given.CARDS / "light" / "from.webp", self.places.output / "drawn.webp")
        pieces = [sheets.Piece("drawn.webp", "picture", {})]
        if gives == "model":
            (self.places.output / "drawn.glb").write_bytes(b"")
            pieces.append(sheets.Piece("drawn.glb", "model", {}))
        sheets.change(self.call("page"), sheet, version, state="done", picture="drawn.webp", pieces=tuple(pieces), width=1024, height=768)

    def ground(self, gets):
        """What the card works on. Returns the known names and what the last step hands on to the order."""
        known, handed = {}, {}
        for name, picture in zip(("sheet", "second"), gets.brings):
            known[name] = self.do("chat", gets.bring if name == "sheet" else "bring_picture", file=str(given.CARDS / picture))["result"]["sheet"]
        for step, asked in gets.first:
            answer = self.do("chat", step, **given.filled(asked, known))
            known["sheet"] = answer["result"]["sheet"]
            if step == "make":
                self.drawn(known["sheet"], answer["result"]["version"], shelf.card(asked["card"]).gives)
            else:
                handed = answer["next"]["with"]
        return known, handed

    def visit(self, id, choice):
        card, gets = shelf.card(id), given.of(id)
        known, handed = self.ground(gets)
        order = given.over(given.over(handed, {"card": card.id, "model": choice.id, **({"sheet": known["sheet"]} if "sheet" in known else {})}), given.filled(gets.make, known))
        own = {name: value for name, value in order.get("settings", {}).items() if card.has(name, choice)}
        has_seed = any(control.kind == "seed" for control in card.own_controls(choice))
        order |= {"settings": {**own, **({"seed": SEED} if has_seed else {})}, "written_by": "an AI"}
        before = self.file(known["sheet"]).read_text("utf-8") if "sheet" in known else ""
        words = {"idea": order.get("prompt") or order.get("idea", "")}
        self.do("page", "draw", **words, **{name: order[name] for name in ("card", "model", "settings", "sheet") if name in order})
        page = self.sent
        if before:
            self.file(known["sheet"]).write_text(before, "utf-8")
        self.do("chat", "make", **order)
        chat = self.sent
        self.drawn(chat["sheet"], chat["version"], card.gives)
        laid = self.do("page", "lay_sheet", sheet=chat["sheet"])["result"]
        sheet = self.do("page", "read_sheet", sheet=chat["sheet"])["result"]
        before = self.file(chat["sheet"]).read_text("utf-8")
        self.do("page", "draw", idea=sheet["versions"][-1]["idea"], card=card.id, sheet=chat["sheet"])
        again = self.sent
        self.file(chat["sheet"]).write_text(before, "utf-8")
        turns = {name: value for name, value in _others(card, choice, laid["document"]["extra"]["underlight"]).items() if name not in card.takes}
        if turns:
            self.do("chat", "make", card=card.id, model=choice.id, sheet=chat["sheet"], settings=turns)
        return Visit(f"{id} {choice.id}", order, chat, page, again, laid, sheet, turns, self.sent if turns else chat)


def _others(card, choice, mark):
    """Another value for everything on the sheet that is one number, switch or choice. The two sides of a picture depend on each other and stay."""
    found, settings = {}, mark["settings"]
    for control in card.own_controls(choice):
        if control.kind == "choice":
            found[control.id] = next(option for option in control.options if option != settings[control.id])
        elif control.kind == "switch":
            found[control.id] = not settings[control.id]
    for dial in (*choice.dials, *(card.own_dial(control.id) for control in card.own_controls(choice) if control.kind == "number")):
        if dial.id in ("width", "height"):
            continue
        ends = (dial.low, dial.high) if dial.is_number else dial.tried
        found[dial.id] = next(end for end in ends if end != settings[dial.id])
    return {name: value for name, value in found.items() if name in mark["recipe"]["bind"]}


def levels(document):
    """The nodes of a sheet at every depth, with the fields a hand can turn. `place` is where the file keeps the value."""
    inside = {each["id"]: each for each in document["definitions"]["subgraphs"]}
    recipe, said = document["extra"]["underlight"]["recipe"], {node["properties"].get("underlight"): node for level in (document, *inside.values()) for node in level["nodes"] if node["type"] not in inside}
    known = defs.of_types(NODES, {node["type"] for node in said.values()} & NODES.keys())

    def kind(node, name):
        spec = next((group[name] for group in NODES[node["type"]]["input"].values() if name in group), [""])
        return "customtext" if len(spec) > 1 and isinstance(spec[1], dict) and spec[1].get("multiline") else str(spec[0])

    def fields(node):
        values = node.get("widgets_values") or []
        if node["type"] not in inside:
            return [{"name": each.name, "type": kind(node, each.name), "value": value, "place": place} for place, (each, value) in enumerate(zip(widget_layout(known.get(node["type"]), values), values))]
        found = []
        for place, (name, value) in enumerate(zip([slot["name"] for slot in node["inputs"] if "widget" in slot], values)):
            part, _, field = recipe["bind"].get(name, ["."])[0].rpartition(".")
            found.append({"name": name, "type": kind(said[part], field) if part in said else "", "value": value, "place": place})
        return found

    def level(nodes):
        return [{"id": node["id"], "type": node["type"], "name": node["properties"].get("underlight"), "widgets": fields(node), **({"inside": level(inside[node["type"]]["nodes"])} if node["type"] in inside else {})} for node in nodes]

    return level(document["nodes"])


def with_fields(document, stands):
    """The sheet as it would be sent with what stands in its fields now."""
    made = json.loads(json.dumps(document))
    inside = {each["id"]: each for each in made["definitions"]["subgraphs"]}
    for one in stands:
        nodes = made["nodes"]
        for id in one["at"]:
            node = next(each for each in nodes if each["id"] == id)
            nodes = inside[node["type"]]["nodes"] if node["type"] in inside else []
        node["widgets_values"][one["place"]] = one.get("value")
        node.pop("widgets_values_named", None)
    return made


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Doors(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.desk = Desk(Path(folder.name))
        for where, name, how in (
            (jobs, "start", {"side_effect": cls.desk.start}), (drawing, "missing", {"return_value": []}), (pretend, "NODES", {"new": NODES}),
            (getting, "here", {}), (setting, "propose", {"return_value": [poster()]}),
            (finishing, "_material", {"return_value": ""}),
        ):
            patch = mock.patch.object(where, name, **how)
            patch.start()
            cls.addClassCleanup(patch.stop)
        comfy = mock.patch.dict("sys.modules", {"folder_paths": mock.Mock(get_temp_directory=lambda: folder.name, get_output_directory=lambda: str(cls.desk.places.output))})
        comfy.start()
        cls.addClassCleanup(comfy.stop)
        cls.visits = [cls.desk.visit(id, choice) for id, choice in every()]
        cls.opened, cls.turned = cls.in_the_editor({}), cls.in_the_editor({visit.name: visit.by_hand for visit in cls.visits})
        cls.shown = cls.in_the_editor({visit.name: visit.turns for visit in cls.visits}, "an AI")

    @classmethod
    def in_the_editor(cls, turns, by="person"):
        with tempfile.TemporaryDirectory() as folder:
            for part, files in (("editor", ("sheet.js", "live.js", "lamps.js", "table.js")), ("desk/page", ("hands.js",))):
                (Path(folder) / Path(part).name).mkdir()
                for file in files:
                    shutil.copy(places.PACK / part / file, Path(folder) / Path(part).name)
            shutil.copy(places.PACK / "desk" / "pretended_clock.js", Path(folder, "pretended_clock.mjs"))
            asked = [{"level": levels(visit.laid["document"]), "laid": visit.laid, "sheet": visit.sheet, "turns": turns.get(visit.name, {}), "by": by} for visit in cls.visits]
            done = subprocess.run(["node", str(Path(__file__).with_suffix(".mjs")), folder], input=json.dumps(asked), capture_output=True, text=True, encoding="utf-8", timeout=120)
        if done.returncode or done.stderr:
            raise AssertionError(done.stderr)
        return json.loads(done.stdout)

    def sent(self, visit, stands):
        """The job as ComfyUI gets it: through the ear that puts words into English on the way."""
        document, server = with_fields(visit.laid["document"], stands), mock.Mock()
        with mock.patch.dict("sys.modules", {"server": server}), mock.patch.object(from_editor.threading, "Thread"):
            from_editor.listen(self.desk.call("page"))
            (heard,) = server.PromptServer.instance.add_on_prompt_handler.call_args.args
            return {"graph": heard({"prompt": runs(document, NODES), "extra_data": {"extra_pnginfo": {"workflow": document}}})["prompt"], "sheet": visit.chat["sheet"]}

    def differs(self, visit, theirs, ours=None, but=()):
        """What they send and we do not. A reason in `but` has to be there, or it is no reason any more."""
        ours, sheet = (ours or visit.chat)["graph"], visit.chat["sheet"]
        graph = json.loads(json.dumps(theirs["graph"], ensure_ascii=False).replace(theirs["sheet"], sheet))
        used = set()
        for id, node in ours.items():
            for name, value in node["inputs"].items() if id in graph else ():
                its = graph[id]["inputs"].get(name)
                for why in but if its != value else ():
                    if OTHERWISE[why](visit.order, value, its):
                        graph[id]["inputs"][name] = value
                        used.add(why)
        return [*differences(ours, graph, {}, NODES), *(f"no longer true: {why}" for why in {*but} - used)]

    def test_the_editor_sends_what_the_chat_sent(self):
        for visit, found in zip(self.visits, self.opened):
            with self.subTest(visit.name):
                self.assertEqual(self.differs(visit, self.sent(visit, found["opened"]["stands"])), [])
                self.assertEqual(self.differs(visit, self.sent(visit, found["stands"]), but=[ANOTHER_TRY] if visit.has_seed else []), [])

    def test_a_value_turned_in_the_editor_is_the_value_an_ai_turns(self):
        for visit, found in ((visit, found) for visit, found in zip(self.visits, self.turned) if visit.turns):
            with self.subTest(visit.name):
                self.assertEqual(self.differs(visit, self.sent(visit, found["stands"]), visit.turned), [])
                self.assertEqual({name: value for told in found["told"] for name, value in told.items()}, visit.turns)

    def test_a_value_an_ai_turns_stands_in_the_editor(self):
        for visit, found in ((visit, found) for visit, found in zip(self.visits, self.shown) if visit.turns):
            with self.subTest(visit.name):
                self.assertEqual(self.differs(visit, self.sent(visit, found["stands"]), visit.turned), [])
                self.assertEqual(found["told"], [])

    def test_opening_a_sheet_turns_nothing(self):
        for visit, found in zip(self.visits, self.opened):
            with self.subTest(visit.name):
                self.assertEqual((found["told"], found["opened"]["yellow"]), ([], []))

    def test_the_page_sends_what_the_chat_sent(self):
        for visit in self.visits:
            with self.subTest(visit.name):
                led = shelf.card(visit.order["card"]).choice(visit.order["model"]).lead or "stage" in shelf.card(visit.order["card"]).takes
                self.assertEqual(self.differs(visit, visit.page, but=[WORDS] if led else []), [])
                self.assertEqual(self.differs(visit, visit.again, but=[ANOTHER_TRY] if visit.has_seed else []), [])


if __name__ == "__main__":
    unittest.main()
