import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from underlight.cards import drawing, holding, laying, shelf
from underlight.hub import jobs, places, sheets, texts
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.workshop import carried, desk, gist, job, own_card, work

CAPTURED = Path(__file__).parent / "captured"
NODES = json.loads((CAPTURED / "object_info.json").read_text(encoding="utf-8"))


def heron():
    return json.loads((CAPTURED / "heron.json").read_text(encoding="utf-8"))


def ran():
    """What ComfyUI's own editor sent for the same file."""
    return json.loads((CAPTURED / "heron.ran.json").read_text(encoding="utf-8"))


def plain(graph):
    return {name: (node["class_type"], node["inputs"]) for name, node in graph.items()}


class Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.nodes = copy.deepcopy(NODES)
        self.comfy = mock.Mock()
        self.comfy.get.side_effect = self.answer
        self.comfy.post.return_value = {"prompt_id": "p"}
        self.where = places.Places(places.PACK, self.root, self.root / "user", self.root / "input", self.root / "output", {})
        own_card.open_shelf(self.where)
        self.addCleanup(own_card._shelves.clear)
        started = mock.patch.object(jobs, "start")
        self.started = started.start()
        self.addCleanup(started.stop)
        self.chat = self.call("chat")

    def call(self, door):
        return Call("en", door, self.where, self.comfy)

    def answer(self, path):
        kind = unquote(path.removeprefix("/object_info/"))
        return {kind: self.nodes[kind]} if kind in self.nodes else {} if path.startswith("/object_info/") else {"devices": [{"name": "a card nobody measured"}]}

    def file(self, data, name="heron.json"):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def made(self, **given):
        read = desk.read_workflow(self.chat, self.file(heron())).result["workflow"]
        return shelf.card(desk.make_card(self.chat, **{"name": "Heron at dawn", "workflow": read, **given}).result["card"])


class Reading(Bench):
    def test_sheets_inside_sheets_primitives_and_switched_off_parts_run_as_the_editor_runs_them(self):
        self.assertEqual(plain(job.read(heron(), self.nodes).graph), plain(ran()))

    def test_wires_that_are_only_names_arrive(self):
        document = heron()
        reroute = next(node for node in document["nodes"] if node["type"] == "Reroute")
        document["nodes"].remove(reroute)
        document["nodes"] += [
            {**reroute, "id": 20, "type": "SetNode", "widgets_values": ["the model"], "outputs": []},
            {**reroute, "id": 21, "type": "GetNode", "widgets_values": ["the model"], "inputs": []},
        ]
        document["links"] = [[*link[:3], 20, 0, "MODEL"] if link[3] == 8 else [link[0], 21, *link[2:]] if link[1] == 8 else link for link in document["links"]]
        self.assertEqual(plain(job.read(document, self.nodes).graph), plain(ran()))

    def test_what_nothing_hangs_on_is_left_out(self):
        self.assertEqual({*ran()} - {*job.in_use(job.read(heron(), self.nodes).graph, self.nodes)}, {"13"})

    def test_a_node_nobody_here_knows_is_named_with_its_maker(self):
        document = heron()
        document["nodes"][9]["type"] = "StrangeDecode"
        document["nodes"][9]["properties"] = {"cnr_id": "strange-pack"}
        answer = desk.read_workflow(self.chat, self.file(document)).result
        self.assertIn("PACK strange-pack: missing, https://registry.comfy.org/nodes/strange-pack", answer["gist"])

    def test_a_picture_carries_its_workflow_and_the_job_that_drew_it(self):
        info = PngInfo()
        info.add_text("workflow", json.dumps(heron()))
        info.add_text("prompt", json.dumps(ran()))
        Image.new("RGB", (8, 8)).save(self.root / "heron.png", pnginfo=info)
        found = carried.open_file(self.root / "heron.png")
        self.assertEqual((plain(found.graph), len(found.document["nodes"])), (plain(ran()), 14))

    def test_a_file_without_one_says_so(self):
        for data in ({}, [], {"a": 1}, {"nodes": []}, "text"):
            with self.assertRaises(Trouble) as told:
                desk.read_workflow(self.chat, self.file(data))
            self.assertEqual(told.exception.code, "no_workflow_in_it")
        (self.root / "broken.json").write_text("{", encoding="utf-8")
        with self.assertRaises(Trouble):
            desk.read_workflow(self.chat, str(self.root / "broken.json"))

    def test_reading_asks_only_about_nodes_and_changes_nothing(self):
        desk.read_workflow(self.chat, self.file(heron()))
        self.assertTrue(all(ask.args[0].startswith("/object_info/") for ask in self.comfy.get.call_args_list))
        self.comfy.post.assert_not_called()
        self.assertFalse((self.where.data / own_card.FOLDER).exists())


class Gist(Bench):
    def read(self, document=None):
        return work.read(self.chat, carried.from_json(document or heron(), "heron"))

    def test_it_says_what_an_ai_needs_to_choose(self):
        told = gist.told(self.read())
        for said in ("a heron in the reeds", "avoid", "blurry", "First pass", "Refine", "steps 24", "denoise 0.5", "MODEL paper-v2.safetensors: here", "- lora_strength: 0.6", "all 2 seeds", "Free to use"):
            self.assertIn(said, told)
        self.assertLess(len(told) / 4, 1500)

    def test_two_drawings_have_two_numbers_of_steps_and_each_says_whose_it_is(self):
        knobs = {knob.id: knob for knob in self.read().knobs}
        self.assertEqual((knobs["steps"].to, knobs["steps"].of), (("9:31.steps",), "First pass"))
        self.assertEqual((knobs["steps_2"].to, knobs["steps_2"].of), (("9:32:42.steps",), "Refine"))

    def test_the_value_it_was_tried_with_can_always_be_reached_again(self):
        for knob in self.read().knobs:
            if knob.kind == "number":
                dial = shelf.Dial(knob.id, knob.low, knob.high, knob.step)
                self.assertEqual(dial.fitted(knob.value), knob.value, knob.id)


class Making(Bench):
    def test_the_card_runs_the_job_it_was_made_of(self):
        card = self.made()
        choice, came = card.choices[0], card.own["came_as"]
        graph = card.in_comfy(self.chat, choice, card.graph(choice, card.settings({"seed": 7}, choice)))
        back = {came[name]: (node["class_type"], {port: [came[value[0]], value[1]] if isinstance(value, list) else value for port, value in node["inputs"].items()}) for name, node in graph.items()}
        wanted = plain(ran())
        del wanted["13"]
        wanted["1"][1]["ckpt_name"], wanted["3"][1]["lora_name"] = "drawings/paper-v2.safetensors", "ink/thin-lines.safetensors"
        self.assertEqual(back, wanted)

    def test_it_is_a_card_like_any_other(self):
        card = self.made(outside=["size", "denoise", "lora_strength"])
        listed = {each["id"]: each for each in drawing.list_cards(self.chat).result["cards"]}
        self.assertEqual((listed[card.id]["name"], listed[card.id]["own"], listed[card.id]["envelope"]), ("Heron at dawn", True, "draw"))
        answer = drawing.make(self.chat, prompt="a grey heron", card=card.id, settings={"denoise": 0.3}, asked_for=["denoise"])
        version = sheets.read(self.chat, answer.result["sheet"]).version()
        self.assertEqual((version.card, version.settings["denoise"], version.touched), (card.id, 0.3, ("denoise",)))
        with self.assertRaises(Trouble) as told:
            drawing.make(self.chat, card=card.id, sheet=answer.result["sheet"], settings={"denoise": 0.6})
        self.assertEqual(told.exception.code, "person_holds")
        self.assertIn("Denoising strength (Refine) 0.3", told.exception.told("en")["say"])

    def test_the_sheet_in_the_editor_runs_what_the_desk_runs(self):
        card = self.made()
        choice = card.choices[0]
        laid = laying.lay(self.chat, card, choice, "a grey heron", card.settings({"seed": 5}, choice))
        parts = laid.document["extra"]["underlight"]["parts"]
        self.assertEqual({parts[id] for id in laid.graph}, {*card.own["came_as"]})
        self.assertEqual({node["title"] for node in laid.document["nodes"]}, {"Heron at dawn", "The result"})

    def test_one_name_moves_the_right_places_and_no_other(self):
        card = self.made(outside=["steps_2", "cfg"])
        choice = card.choices[0]
        before, after = (card.graph(choice, card.settings({"seed": 7, **more}, choice)) for more in ({}, {"steps_2": 30}))
        self.assertEqual([(name, port) for name in after for port, value in after[name]["inputs"].items() if before[name]["inputs"][port] != value], [("ksampler_2", "steps")])

    def test_a_new_try_rolls_every_seed_and_the_first_one_keeps_both(self):
        card = self.made()
        choice = card.choices[0]
        for seed, wanted in ((7, [7, 22]), (8, [8, 8])):
            graph = card.graph(choice, card.settings({"seed": seed}, choice))
            self.assertEqual([graph[name]["inputs"]["seed"] for name in ("ksampler", "ksampler_2")], wanted)

    def test_more_than_five_or_an_unknown_setting_is_refused_with_what_would_work(self):
        for outside, code in ((["steps", "cfg", "steps_2", "cfg_2", "denoise", "sampler"], "too_many_knobs"), (["stepz"], "no_such_knob")):
            with self.assertRaises(Trouble) as told:
                self.made(outside=outside)
            self.assertEqual(told.exception.code, code)

    def test_a_workflow_that_only_shows_its_picture_saves_it_too(self):
        document = heron()
        document["nodes"] = [node for node in document["nodes"] if node["id"] != 11]
        next(node for node in document["nodes"] if node["id"] == 12)["mode"] = 0
        read = desk.read_workflow(self.chat, self.file(document)).result["workflow"]
        card = shelf.card(desk.make_card(self.chat, name="shown", workflow=read).result["card"])
        self.assertEqual([node["class_type"] for name, node in card.graph(card.choices[0], {}).items() if name.startswith("save")], ["SaveImage"])

    def test_nothing_is_drawn_while_a_model_is_missing_and_it_says_which(self):
        card = self.made()
        self.nodes["LoraLoaderModelOnly"]["input"]["required"]["lora_name"] = [["wash.safetensors"]]
        with self.assertRaises(Trouble) as told:
            drawing.make(self.chat, prompt="a heron", card=card.id)
        self.assertEqual((told.exception.code, told.exception.facts["file"]), ("own_card_lacks_file", "thin-lines.safetensors"))
        del self.nodes["LoraLoaderModelOnly"]
        with self.assertRaises(Trouble) as told:
            drawing.make(self.chat, prompt="a heron", card=card.id)
        self.assertEqual(told.exception.code, "own_card_lacks_nodes")
        self.started.assert_not_called()

    def test_a_setting_that_was_taken_away_does_not_stop_an_older_sheet(self):
        card = self.made(outside=["cfg", "steps"])
        sheet = drawing.make(self.chat, prompt="a heron", card=card.id).result["sheet"]
        path = card.folder / "card.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["choices"][0]["dials"] = [dial for dial in data["choices"][0]["dials"] if dial["id"] != "cfg"]
        path.write_text(json.dumps(data), encoding="utf-8")
        own_card.look_again()
        self.assertNotIn("cfg", holding.before(sheets.read(self.chat, sheet), shelf.card(card.id)).settings)

    def test_a_card_that_cannot_be_read_does_not_take_the_others_away(self):
        card = self.made()
        broken = self.where.data / own_card.FOLDER / "broken" / "card.json"
        broken.parent.mkdir()
        broken.write_text("{", encoding="utf-8")
        own_card.look_again()
        self.assertIn(card.id, shelf.cards())
        self.assertNotIn("broken", shelf.cards())

    def test_names_of_the_person_may_hold_anything(self):
        card = self.made(name="鹭 {x} 100%")
        self.assertEqual(self.chat.say(f"card.{card.id}.name"), "鹭 (x) 100%")
        self.assertIn(f"card.{card.id}.name", texts.everything("ja"))


if __name__ == "__main__":
    unittest.main()
