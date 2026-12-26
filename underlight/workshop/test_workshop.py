import copy
import json
import tempfile
import unicodedata
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from underlight import models
from underlight.cards import drawing, giving as cards_giving, holding, laying, shelf, trying
from underlight.cards.pretend import with_cards
from underlight.drawers import gallery, library
from underlight.hub import jobs, operations, places, sheets, texts
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.workshop import carried, desk, faces, gist, giving, job, needs, own_card, running, steps, work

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

    def test_a_wire_counts_where_a_part_names_it_and_not_where_the_list_beside_the_parts_still_holds_it(self):
        document = heron()
        draw = next(sheet for sheet in document["definitions"]["subgraphs"] if sheet["name"] == "Draw")
        document["links"].append([90, 4, 0, 9, 2, "CONDITIONING"])
        draw["links"] += [
            {"id": 91, "origin_id": -10, "origin_slot": 3, "target_id": 31, "target_slot": 2, "type": "CONDITIONING"}, {"id": 92, "origin_id": 31, "origin_slot": 0, "target_id": -20, "target_slot": 0, "type": "LATENT"},
        ]
        next(link for link in document["links"] if link[0] == 7)[4] = 0
        self.assertEqual(plain(job.read(document, self.nodes).graph), plain(ran()))

    def test_what_nothing_hangs_on_is_left_out(self):
        self.assertEqual({*ran()} - {*job.in_use(job.read(heron(), self.nodes).graph, self.nodes)}, {"13"})

    def test_a_node_nobody_here_knows_is_named_with_its_maker(self):
        document = heron()
        document["nodes"][9]["type"] = "StrangeDecode"
        document["nodes"][9]["properties"] = {"cnr_id": "strange-pack"}
        answer = desk.read_workflow(self.chat, self.file(document)).result
        self.assertIn("PACK strange-pack: missing, https://registry.comfy.org/nodes/strange-pack", answer["gist"])

    def test_words_in_a_picture_of_the_persons_own_are_read_to_an_ai_after_their_yes(self):
        info = PngInfo()
        info.add_text("prompt", json.dumps(ran()))
        self.addCleanup(lambda: (gallery.close_all(), library.close_all()))
        self.where.output.mkdir()
        Image.new("RGB", (8, 8)).save(self.where.output / "mine.png", pnginfo=info)
        mine = {"file": str(self.where.output / "mine.png")}
        asked = operations.run("read_workflow", mine, self.chat)["result"]
        self.assertIn("prompt stored in this picture file", asked["question"])
        answer = operations.run("answer_request", {"id": asked["asked"], "yes": True}, self.call("page"))
        self.assertIn("gist", answer["result"]["request"]["answer"]["result"])
        self.assertNotIn("asked", operations.run("read_workflow", {"file": self.file(heron())}, self.chat)["result"])
        self.where.input.mkdir(exist_ok=True)
        for elsewhere in (self.where.input / "laid.png", self.root / "loaded.PNG"):
            elsewhere.write_bytes((self.where.output / "mine.png").read_bytes())
            self.assertIn("asked", operations.run("read_workflow", {"file": str(elsewhere)}, self.chat)["result"], elsewhere.name)
        info.add_text("underlight", json.dumps({"v": 1, "words": "a tram"}))
        Image.new("RGB", (8, 8)).save(self.root / "ours.png", pnginfo=info)
        self.assertNotIn("asked", operations.run("read_workflow", {"file": str(self.root / "ours.png")}, self.chat)["result"])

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

    def test_sheets_that_multiply_are_counted_and_not_laid_out(self):
        node = {"id": 1, "type": "KSampler"}
        sheets = [{"id": f"s{deep}", "nodes": [{"id": place, "type": f"s{deep + 1}" if deep < 9 else "KSampler"} for place in range(4)]} for deep in range(10)]
        group = {"extra": {"groupNodes": {"many": {"nodes": [{"type": "KSampler"}] * 200}}}, "nodes": [{"id": place, "type": "workflow>many"} for place in range(200)]}
        with mock.patch.object(job, "flatten_subgraphs", side_effect=AssertionError("laid out")), mock.patch.object(job.grouped, "unfolded", side_effect=AssertionError("unfolded")):
            for document in ({"nodes": [{**node, "type": "s0"}], "definitions": {"subgraphs": sheets}}, group):
                with self.assertRaises(Trouble) as told:
                    job.read(document, self.nodes)
                self.assertEqual(told.exception.code, "workflow_too_large")

    def test_a_link_that_leaves_something_out_is_damage_and_is_said(self):
        inner = heron()["definitions"]
        wire, part = copy.deepcopy(inner), copy.deepcopy(inner)
        wire["subgraphs"][0]["links"][0] = {"id": 1}
        del part["subgraphs"][0]["nodes"][0]["type"]
        for spoil in ({"links": [{"id": 1}]}, {"links": 5}, {"definitions": wire}, {"definitions": part}):
            with self.subTest(spoil=str(spoil)[:60]), self.assertRaises(Trouble) as told:
                desk.read_workflow(self.chat, self.file({**heron(), **spoil}))
            self.assertEqual(told.exception.code, "workflow_damaged")

    def test_a_file_is_read_however_its_program_wrote_letters_and_numbers(self):
        text = json.dumps(heron()).replace('"a heron in the reeds"', r'"a heron, NaN, \ud83e, 1e999"').replace("[768, 512, 1]", "[768, 512, 1e999]").replace("[0.5, 24]", "[NaN, 24]")
        for coded in ("utf-8", "utf-8-sig", "utf-16"):
            (self.root / "found.json").write_text(text, encoding=coded)
            said = operations.run("read_workflow", {"file": str(self.root / "found.json")}, self.chat)
            self.assertIn("a heron, NaN, \N{REPLACEMENT CHARACTER}, 1e999", said["result"]["gist"], coded)

    def test_a_file_that_nobody_may_open_is_named(self):
        with mock.patch.object(Path, "open", side_effect=PermissionError(13, "no")), self.assertRaises(Trouble) as told:
            carried.open_file(self.root / "found.json")
        self.assertEqual((told.exception.code, told.exception.facts["file"]), ("file_held", "found.json"))

    def test_reading_asks_only_about_nodes_and_changes_nothing(self):
        desk.read_workflow(self.chat, self.file(heron()))
        self.assertTrue(all(ask.args[0].startswith("/object_info/") for ask in self.comfy.get.call_args_list))
        self.comfy.post.assert_not_called()
        self.assertFalse((self.where.data / own_card.FOLDER).exists())


class Files(Bench):
    def test_a_file_is_known_again_when_only_its_folder_or_the_signs_between_its_letters_differ(self):
        for wanted, here in (
            ("ink/Thin lines.safetensors", "thin_lines.safetensors"), ("水彩_v1.safetensors", "lora\\水彩-V1.safetensors"), ("카페 1.safetensors", unicodedata.normalize("NFD", "카페_1.safetensors")),
        ):
            self.assertEqual(needs.nearest_name(wanted, ["油画_v1.safetensors", "1.safetensors", here]), here)

    def test_a_name_in_another_script_never_stands_for_a_file_of_another_name(self):
        for wanted in ("水彩_v1.safetensors", "アニメ v1.safetensors", "수채화-v1.safetensors", "Акварель_v1.safetensors", "水彩.safetensors"):
            self.assertEqual(needs.nearest_name(wanted, ["油画_v1.safetensors", "v1.safetensors", "油画.safetensors"]), "", wanted)
        document = heron()
        document["nodes"][2]["widgets_values"][0] = "水彩.safetensors"
        self.nodes["LoraLoaderModelOnly"]["input"]["required"]["lora_name"] = [["油画.safetensors"]]
        self.assertIn("MODEL 水彩.safetensors: missing", desk.read_workflow(self.chat, self.file(document)).result["gist"])

    def test_only_a_file_that_shares_a_word_is_offered_instead(self):
        there = ["ae.safetensors", "flux.gguf", "水彩 柔和.gguf"]
        self.assertEqual([needs._alike(wanted, there) for wanted in ("水彩.gguf", "油画.gguf")], [("水彩 柔和.gguf",), ()])


class Gist(Bench):
    def read(self, document=None):
        return work.read(self.chat, carried.from_json(document or heron(), "heron"))

    def test_it_says_what_an_ai_needs_to_choose(self):
        told = gist.told(self.read())
        for said in ("a heron in the reeds", "avoid", "blurry", "First pass", "Refine", "steps 24", "denoise 0.5", "MODEL paper-v2.safetensors: here", "- lora_strength: 0.6", "rolls First pass; the seed of Refine stays", "Free to use"):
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

    def test_five_values_lie_side_by_side_although_the_workflow_also_shows_pictures(self):
        document = heron()
        next(node for node in document["nodes"] if node["id"] == 12)["mode"] = 0
        read = desk.read_workflow(self.chat, self.file(document)).result["workflow"]
        card = desk.make_card(self.chat, name="shows", workflow=read, outside=["cfg"]).result["card"]
        sheet = drawing.make(self.chat, prompt="a heron", card=card).result["sheet"]
        sheets.change(self.chat, sheet, "v1", state="done")
        trying.try_values(self.chat, "cfg", [3, 5, 9], sheet)
        graph, saves = self.started.call_args.args[1], self.started.call_args.args[7]
        self.assertEqual([graph[name]["class_type"] for name in saves], ["SaveImage"] * 3)
        self.assertEqual(sorted(node["inputs"]["cfg"] for node in graph.values() if node["class_type"] == "KSampler" and node["inputs"]["seed"] != 22), [3, 5, 9])
        self.assertEqual(sum(node["class_type"] == "CheckpointLoaderSimple" for node in graph.values()), 1)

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

    def test_a_new_try_rolls_the_seeds_its_author_let_roll(self):
        card = self.made()
        choice = card.choices[0]
        graph = card.graph(choice, card.settings({"seed": 8}, choice))
        self.assertEqual([graph[name]["inputs"]["seed"] for name in ("ksampler", "ksampler_2")], [8, 22])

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
        self.assertEqual((told.exception.code, told.exception.facts["file"], told.exception.facts["folder"], told.exception.repairs), ("own_card_lacks_only", "thin-lines.safetensors", "models/loras", ()))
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


def bigger():
    """Load a picture, enlarge it, save it: a workflow for the interface, as many programs keep them."""
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": "example.png"}},
        "2": {"class_type": "ImageScaleBy", "inputs": {"image": ["1", 0], "upscale_method": "lanczos", "scale_by": 2.0}},
        "3": {"class_type": "SaveImage", "inputs": {"images": ["2", 0], "filename_prefix": "bigger"}},
    }


class Steps(Bench):
    def setUp(self):
        super().setUp()
        self.draws = self.made(outside=["size", "cfg", "steps"])
        read = desk.read_workflow(self.chat, self.file(bigger(), "bigger.json")).result["workflow"]
        self.enlarges = shelf.card(desk.make_card(self.chat, name="Bigger", workflow=read, outside=["upscale"]).result["card"])
        waits = mock.patch.object(running, "_go", wraps=running._go)
        self.goes = waits.start()
        self.addCleanup(waits.stop)

    def finish(self, sheet, version):
        """What the job does at its end, without the thread."""
        name = f"{sheet}-{version}.png"
        self.where.output.mkdir(exist_ok=True)
        Image.new("RGB", (96, 64), "white").save(self.where.output / name)
        sheets.change(self.chat, sheet, version, state="done", picture=name, pieces=(sheets.Piece(name),), width=96, height=64)
        running.hear(self.chat, sheet, version)

    def kept(self):
        return shelf.card(desk.keep_steps(self.chat, name="Large birds", sheet=self.sheet_of_two()).result["card"])

    def sheet_of_two(self):
        """A drawing with CFG 5, then enlarged three times."""
        sheet = drawing.make(self.chat, idea="a heron", prompt="a grey heron", card=self.draws.id, settings={"cfg": 5}).result["sheet"]
        self.finish(sheet, "v1")
        drawing.make(self.chat, card=self.enlarges.id, sheet=sheet, settings={"upscale": 3})
        self.finish(sheet, "v2")
        return sheet

    def test_one_sentence_runs_the_same_steps_with_the_same_settings_on_a_new_sheet(self):
        card = self.kept()
        answer = drawing.make(self.chat, idea="an owl", prompt="a white owl", card=card.id)
        sheet = answer.result["sheet"]
        self.finish(sheet, "v1")
        self.finish(sheet, "v2")
        paper = sheets.read(self.chat, sheet)
        self.assertEqual([(v.card, v.prompt, v.settings.get("cfg"), v.settings.get("upscale")) for v in paper.versions], [(self.draws.id, "a white owl", 5, None), (self.enlarges.id, "a white owl", None, 3)])
        self.assertEqual(paper.versions[1].source, "v1")
        self.assertIsNone(running.told(self.chat, sheet))
        self.assertEqual(paper.versions[0].touched, ())

    def test_another_title_stands_over_the_same_small_lines(self):
        words = "title: Night\nof lights\nwhen: Friday"
        self.assertEqual(steps.title_of(words), "Night\nof lights")
        self.assertEqual(steps._with_title(words, "Dawn"), "title: Dawn\nwhen: Friday")
        self.assertEqual([steps._with_title("Night", "Dawn"), steps._with_title(words, "title: Noon\nwhere: here")], ["Dawn", "title: Noon\nwhere: here"])
        self.assertEqual(steps.title_of("Night at 20:30"), "Night at 20:30")

    def test_steps_that_are_a_card_already_are_not_offered_again(self):
        self.assertEqual(len(desk.steps_on(self.call("page"), self.sheet_of_two()).result["could_keep"]), 2)
        card = self.kept()
        sheet = drawing.make(self.chat, prompt="a white owl", card=card.id).result["sheet"]
        self.finish(sheet, "v1")
        self.finish(sheet, "v2")
        self.assertEqual(desk.steps_on(self.call("page"), sheet).result["could_keep"], [])

    def test_a_step_that_is_left_out_takes_its_settings_off_the_card(self):
        card = self.kept()
        desk.change_card(self.chat, card.id, then={"card": self.enlarges.id, "settings": {"upscale": 4}})
        self.assertEqual(desk.change_card(self.chat, card.id, outside=["upscale_2", "upscale_3"]).result["outside"][-2:], ["upscale_2 3", "upscale_3 4"])
        self.assertEqual(desk.change_card(self.chat, card.id, drop_step=2).result["outside"][-2:], ["steps 24", "upscale_2 4"])
        self.assertEqual(desk.change_card(self.chat, card.id, drop_step=2).result["outside"][-1], "steps 24")
        for _ in range(2):
            desk.undo_change(self.chat, card.id)
        self.assertEqual(desk._outside(shelf.card(card.id))[-2:], ["upscale_2 3", "upscale_3 4"])

    def test_a_card_whose_steps_do_not_fit_its_settings_does_not_take_the_others_away(self):
        card = self.kept()
        data = json.loads((card.folder / "card.json").read_text(encoding="utf-8"))
        for number, spoilt in enumerate(({"out": ["upscale_7"]}, {"steps": []})):
            path = card.folder.with_name(f"spoilt_{number}") / "card.json"
            path.parent.mkdir()
            path.write_text(json.dumps({**data, "own": {**data["own"], **spoilt}}), encoding="utf-8")
        own_card.look_again()
        self.assertEqual({*shelf.cards()} - {*shelf.ours()}, {self.draws.id, self.enlarges.id, card.id})

    def test_words_that_only_came_along_are_those_of_the_new_idea(self):
        sheet = drawing.make(self.chat, idea="a heron", prompt="a grey heron", card=self.draws.id).result["sheet"]
        self.finish(sheet, "v1")
        drawing.make(self.chat, card=self.draws.id, sheet=sheet, settings={"cfg": 5})
        self.finish(sheet, "v2")
        way = [sheets.read(self.chat, sheet).version(name) for name in ("v1", "v2")]
        self.assertEqual([step.get("prompt") for step in steps.taken_from(way)], ["a grey heron", None])

    def test_it_is_called_and_turned_like_the_card_that_does_its_first_step(self):
        card = self.kept()
        told = drawing.list_cards(self.chat, card.id).result
        self.assertEqual((told["name"], told["models"][0]["dials"]["cfg"].split(", ")[1]), ("Large birds", "tested 5"))
        self.assertIn("The words it came with", told["models"][0]["writing"])
        sheet = drawing.make(self.chat, prompt="a white owl", card=card.id, settings={"cfg": 3}, asked_for=["cfg"]).result["sheet"]
        version = sheets.read(self.chat, sheet).version()
        self.assertEqual((version.settings["cfg"], version.touched), (3, ("cfg",)))

    def test_a_step_that_failed_goes_on_when_it_is_drawn_again(self):
        card = self.kept()
        sheet = drawing.make(self.chat, prompt="a white owl", card=card.id).result["sheet"]
        sheets.change(self.chat, sheet, "v1", state="failed")
        self.assertEqual(running.told(self.chat, sheet)["at"], 1)
        self.finish(sheet, "v1")
        self.assertEqual(len(sheets.read(self.chat, sheet).versions), 2)

    def test_a_picture_of_ones_own_takes_the_steps_that_work_on_a_picture(self):
        self.where.output.mkdir()
        Image.new("RGB", (30, 20)).save(self.where.output / "mine.png")
        paper = sheets.new(self.chat, "mine")
        sheets.add(self.chat, paper.id, card="", choice="", state="done", picture="mine.png", pieces=(sheets.Piece("mine.png"),), width=30, height=20)
        drawing.make(self.chat, card=self.enlarges.id, sheet=paper.id)
        self.finish(paper.id, "v2")
        answer = desk.keep_steps(self.chat, name="Double", sheet=paper.id).result
        self.assertEqual((answer["begins_with"], shelf.card(answer["card"]).takes), ("a picture", {"picture": "picture"}))
        self.assertEqual(shelf.card(answer["card"]).pictures(), ["from", "to"])

    def test_a_step_that_needs_a_hand_waits_for_it_and_then_goes_on(self):
        card = self.kept()
        path = card.folder / "card.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["own"]["steps"].insert(1, {**data["own"]["steps"][1], "idea": "a red scarf", "hand": ["mark"]})
        path.write_text(json.dumps(data), encoding="utf-8")
        own_card.look_again()
        sheet = drawing.make(self.chat, prompt="a white owl", card=card.id).result["sheet"]
        self.finish(sheet, "v1")
        self.assertEqual((running.told(self.chat, sheet)["waits"], running.told(self.chat, sheet)["idea"]), ("mark", "a red scarf"))
        self.assertIn("mark_place", sheets.read(self.chat, sheet).note)
        self.assertEqual(len(sheets.read(self.chat, sheet).versions), 1)
        drawing.make(self.chat, card=self.enlarges.id, sheet=sheet)
        self.finish(sheet, "v2")
        self.assertEqual(len(sheets.read(self.chat, sheet).versions), 3)

    def test_a_waiting_step_can_be_left_out(self):
        card = self.kept()
        with mock.patch.object(running, "BY_HAND", {"mark"}):
            path = card.folder / "card.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["own"]["steps"][1]["hand"] = ["mark"]
            path.write_text(json.dumps(data), encoding="utf-8")
            own_card.look_again()
            sheet = drawing.make(self.chat, prompt="a white owl", card=card.id).result["sheet"]
            self.finish(sheet, "v1")
            desk.skip_step(self.chat, sheet)
        self.assertIsNone(running.told(self.chat, sheet))
        with self.assertRaises(Trouble):
            desk.skip_step(self.chat, sheet)


class Changing(Bench):
    def setUp(self):
        super().setUp()
        self.card = self.made(outside=["size", "cfg", "steps"]).id

    def change(self, **given):
        return desk.change_card(self.chat, self.card, **given).result

    def graph(self, **settings):
        card = shelf.card(self.card)
        return card.graph(card.choices[0], card.settings({"seed": 7, **settings}, card.choices[0]))

    def test_a_setting_comes_out_and_moves_only_what_it_belongs_to(self):
        self.assertIn("lora_strength 0.6", self.change(outside=["lora_strength"])["outside"])
        before, after = self.graph(), self.graph(lora_strength=0.3)
        self.assertEqual([(name, port) for name in after for port, value in after[name]["inputs"].items() if before[name]["inputs"][port] != value], [("lora_loader_model_only", "strength_model")])
        shown = [item["control"] for item in shelf.card(self.card).recipe(shelf.card(self.card).choices[0])["cards"]["draw"]["show"]]
        self.assertEqual(shown, ["prompt", "width", "height", "cfg", "steps", "lora_strength", "seed"])

    def test_a_setting_nobody_turns_goes_inside_and_keeps_its_value(self):
        self.assertNotIn("cfg", " ".join(self.change(inside=["cfg"])["outside"]))
        self.assertEqual(self.graph()["ksampler"]["inputs"]["cfg"], 7)
        self.assertIn("cfg: 7, 1 to 15", " ".join(desk.read_card(self.chat, self.card).result["inside"]))

    def test_always_square_is_square_and_can_no_longer_be_turned(self):
        self.change(always={"shape": "square"})
        paper = self.graph()["empty_latent_image"]["inputs"]
        self.assertEqual(paper["width"], paper["height"])
        with self.assertRaises(Trouble):
            drawing.make(self.chat, prompt="a heron", card=self.card, settings={"width": 900})

    def test_a_value_named_in_both_is_where_the_card_starts(self):
        self.assertIn("steps 12", self.change(always={"steps": 12}, outside=["steps"])["outside"])

    def test_every_change_is_taken_back_one_after_the_other(self):
        first = desk.read_card(self.chat, self.card).result
        self.change(outside=["lora_strength"])
        second = desk.read_card(self.chat, self.card).result
        self.change(always={"shape": "square"}, called={"name": "Square birds"})
        self.assertEqual(self.chat.say(f"card.{self.card}.name"), "Square birds")
        for before in (second, first):
            desk.undo_change(self.chat, self.card)
            self.assertEqual({**desk.read_card(self.chat, self.card).result, "changes_that_can_be_taken_back": 0}, {**before, "changes_that_can_be_taken_back": 0})
        with self.assertRaises(Trouble):
            desk.undo_change(self.chat, self.card)

    def test_another_model_stands_in_for_one_that_nobody_has(self):
        self.nodes["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"] = [["other-v1.safetensors", "paper-v2-soft.safetensors"]]
        with self.assertRaises(Trouble) as told:
            drawing.make(self.chat, prompt="a heron", card=self.card)
        self.assertIn("paper-v2-soft.safetensors", told.exception.told("en")["say"])
        repair = told.exception.repairs[0]
        self.assertTrue(operations.run(repair.do, repair.given, self.chat)["ok"])
        self.assertTrue(drawing.make(self.chat, prompt="a heron", card=self.card).result["sheet"])
        self.assertEqual(desk.read_card(self.chat, self.card).result["models"][0], "paper-v2-soft.safetensors: here")
        self.change(models={"paper-v2-soft.safetensors": "other-v1.safetensors"})
        self.assertEqual(desk.read_card(self.chat, self.card).result["models"][0], "other-v1.safetensors: here")

    def test_a_page_sees_every_setting_once_and_whether_it_stands_outside(self):
        seen = desk.look_at_card(self.call("page"), self.card).result
        self.assertEqual([knob["id"] for knob in seen["knobs"] if knob["out"]], ["width", "cfg", "steps"])
        self.assertEqual(len({knob["id"] for knob in seen["knobs"]}), len(seen["knobs"]))
        self.assertEqual(next(knob["value"] for knob in seen["knobs"] if knob["id"] == "width"), "768 × 512")
        self.change(outside=["lora_strength"], inside=["size"])
        self.assertEqual([knob["id"] for knob in desk.look_at_card(self.call("page"), self.card).result["knobs"] if knob["out"]], ["cfg", "steps", "lora_strength"])

    def test_a_card_that_was_put_away_comes_back_as_it_was(self):
        before = desk.read_card(self.chat, self.card).result
        gone = desk.put_card_away(self.chat, self.card).result
        self.assertNotIn(self.card, shelf.cards())
        self.assertEqual([card["name"] for card in desk.put_away_cards(self.call("page")).result["cards"]], ["Heron at dawn"])
        desk.take_card_out(self.chat, gone["put_away"])
        self.assertEqual(desk.read_card(self.chat, self.card).result, before)
        with self.assertRaises(Trouble):
            desk.take_card_out(self.chat)

    def test_no_two_cards_have_one_name(self):
        names = [self.made().own["name"] for _ in range(2)]
        self.assertEqual(names, ["Heron at dawn 2", "Heron at dawn 3"])
        self.change(called={"name": "Heron at dawn 2"})
        self.assertEqual(shelf.card(self.card).own["name"], "Heron at dawn 4")

    def test_a_card_without_a_promise_says_what_goes_in_and_out_and_with_what(self):
        self.assertEqual(self.chat.say(f"card.{self.card}.line"), "a prompt → a picture · paper-v2")

    def test_a_card_shows_the_first_picture_it_drew(self):
        sheet = drawing.make(self.chat, prompt="a heron", card=self.card).result["sheet"]
        self.where.output.mkdir()
        for name in ("a.png", "b.png"):
            Image.new("RGB", (9, 6), "white" if name == "a.png" else "black").save(self.where.output / name)
            sheets.change(self.chat, sheet, "v1", state="done", picture=name, pieces=(sheets.Piece(name),), width=9, height=6)
            faces.first_picture(self.chat, sheet, "v1")
        with Image.open(shelf.card(self.card).folder / "to.webp") as shown:
            self.assertGreater(shown.convert("L").getpixel((9, 9)), 200)

    def test_a_first_picture_in_sixteen_bits_of_grey_is_as_grey_as_it_is(self):
        sheet = drawing.make(self.chat, prompt="a heron", card=self.card).result["sheet"]
        self.where.output.mkdir()
        Image.new("I;16", (9, 6), 90 * 257).save(self.where.output / "a.png")
        sheets.change(self.chat, sheet, "v1", state="done", picture="a.png", pieces=(sheets.Piece("a.png"),), width=9, height=6)
        faces.first_picture(self.chat, sheet, "v1")
        with Image.open(shelf.card(self.card).folder / "to.webp") as shown:
            self.assertLess(abs(shown.convert("L").getpixel((9, 9)) - 90), 3)

    def test_a_step_at_the_end_follows_by_itself(self):
        read = desk.read_workflow(self.chat, self.file(bigger(), "bigger.json")).result["workflow"]
        enlarges = desk.make_card(self.chat, name="Bigger", workflow=read, outside=["upscale"]).result["card"]
        self.change(then={"card": enlarges, "settings": {"upscale": 3}})
        sheet = drawing.make(self.chat, prompt="a heron", card=self.card).result["sheet"]
        self.where.output.mkdir()
        Image.new("RGB", (9, 6)).save(self.where.output / "a.png")
        sheets.change(self.chat, sheet, "v1", state="done", picture="a.png", pieces=(sheets.Piece("a.png"),), width=9, height=6)
        running.hear(self.chat, sheet, "v1")
        self.assertEqual([(v.card, v.settings.get("upscale")) for v in sheets.read(self.chat, sheet).versions], [(self.card, None), (enlarges, 3)])
        self.change(drop_step=2)
        self.assertEqual(shelf.card(self.card).steps, ())

    @with_cards("circle_it")
    def test_what_came_with_the_desk_is_not_changed(self):
        for card, code in (("circle_it", "not_an_own_card"), ("nothing", "unknown_card")):
            with self.assertRaises(Trouble) as told:
                desk.change_card(self.chat, card, inside=["cfg"])
            self.assertEqual(told.exception.code, code)


PRIVATE = {
    "folder": "\\".join(("C:", "Users", "mariette", "secret project")), "home": "/".join(("", "home", "mariette", "pictures", "me.png")), "share": "\\\\nas\\family",
    "key": "sk-" + "abcdEFGH1234567890abcdEFGH", "token": "hf_" + "AbCdEfGhIjKlMnOpQrStUv", "mail": "mariette" + "@example.org", "number": ".".join(("192", "168", "7", "21")),
    "words": "my sister in the garden", "picture": "my-sister.png",
}


class Giving(Bench):
    def private(self):
        """The same workflow, used by somebody for a year."""
        document = heron()
        nodes = {node["id"]: node for node in document["nodes"]}
        nodes[6]["widgets_values"][0] = PRIVATE["words"]
        nodes[5]["widgets_values"][0] = f"blurry, see {PRIVATE['folder']}\\notes.txt and {PRIVATE['home']}, ask {PRIVATE['mail']} at {PRIVATE['number']}"
        nodes[3]["widgets_values"][0] = f"{PRIVATE['share']}\\thin-lines.safetensors"
        nodes[3]["title"] = f"Lines {PRIVATE['key']}"
        nodes[11]["widgets_values"][0] = "mariette/private/heron"
        nodes[14]["widgets_values"][0] = f"Made by Someone. token {PRIVATE['token']}"
        read = desk.read_workflow(self.chat, self.file(document)).result["workflow"]
        with mock.patch("getpass.getuser", return_value="mariette"):
            return desk.make_card(self.chat, name="Heron", workflow=read, writing="Short plain sentences.").result["card"]

    def give(self, card, **given):
        with mock.patch("getpass.getuser", return_value="mariette"):
            answer = cards_giving.give_card(self.chat, card, **given).result
        return answer, Path(answer["file"]).read_text(encoding="utf-8")

    def test_nothing_private_goes_along(self):
        answer, text = self.give(self.private(), by="Someone", terms="Free to use")
        for what, planted in PRIVATE.items():
            self.assertNotIn(json.dumps(planted, ensure_ascii=False)[1:-1], text, what)
        for part in ("mariette", "secret project", "nas", "sister", "192.168"):
            self.assertNotIn(part, text)
        self.assertLessEqual({"folders", "keys", "addresses"}, answer["taken_out"].keys())
        for kept in ("Someone", "Free to use", "thin-lines.safetensors", "blurry", "Short plain sentences."):
            self.assertIn(kept, text)

    def test_it_opens_as_a_workflow_anywhere_and_runs_the_same_job(self):
        card = shelf.card(self.private())
        _, text = self.give(card.id)
        document = json.loads(text)
        found = job.read(document, self.nodes)
        self.assertEqual((found.strangers, found.doubtful), ((), ()))
        kinds = sorted(node["class_type"] for node in found.graph.values())
        self.assertEqual(kinds, sorted(node["class_type"] for name, node in card.graph(card.choices[0], {}).items()))
        self.assertFalse([kind for kind in kinds if kind.startswith("Underlight")])

    def test_it_opens_with_harmless_words_and_those_its_model_needs(self):
        card = shelf.card(self.private())
        prompt = card.recipe(card.choices[0])["bind"]["prompt"][0].partition(".")[0]
        ours = next(choice.example for choice in shelf.card("text_to_picture").choices if choice.lead)
        for painter, said, cat in (("krea2.safetensors", "a paper boat on a quiet lake", "a cat"), ("anima-turbo-v1.2b.safetensors", ours, "safe, a cat, no humans")):
            file = card.folder / "graphs" / "graph.json"
            graph = json.loads(file.read_text(encoding="utf-8"))
            next(node for name, node in graph.items() if name != "_sheet" and "ckpt_name" in node["inputs"])["inputs"]["ckpt_name"] = painter
            file.write_text(json.dumps(graph), encoding="utf-8")
            card = own_card.read(json.loads((card.folder / "card.json").read_text(encoding="utf-8")), card.folder / "card.json")
            packed, _ = giving.packed(self.chat, card, "", "")
            self.assertIn(said, [value for node in job.read(packed, self.nodes).graph.values() for value in node["inputs"].values()])
            self.assertEqual(packed["extra"]["underlight_card"]["cards"][card.id]["graph"][prompt]["inputs"][card.recipe(card.choices[0])["bind"]["prompt"][0].partition(".")[2]], "")
            self.assertEqual(card.plainly(card.choices[0], "a cat", "", {}), cat)

    def test_dropped_on_another_desk_it_is_the_card_again_once_the_person_agrees(self):
        mine = self.private()
        desk.change_card(self.chat, mine, outside=["lora_strength"], inside=["cfg"])
        _, text = self.give(mine, by="Someone")
        was = shelf.card(mine)
        desk.put_card_away(self.chat, mine)
        read = desk.read_workflow(self.chat, self.file(json.loads(text), "given.json"))
        self.assertEqual((read.result["card"]["by"], read.result["card"]["name"]), ("Someone", "Heron"))
        self.assertNotIn(mine, shelf.cards())
        asked = operations.run("make_card", {"name": "Heron", "workflow": read.result["workflow"]}, self.chat)
        self.assertIn("Someone", asked["result"]["for_person"])
        self.assertNotIn(mine, shelf.cards())
        there = shelf.card(desk.make_card(self.chat, name="Heron", workflow=read.result["workflow"]).result["card"])
        self.assertEqual(([dial.id for dial in there.choices[0].dials], there.takes), ([dial.id for dial in was.choices[0].dials], was.takes))
        self.assertTrue(drawing.make(self.chat, prompt="a stork", card=there.id).result["sheet"])

    def test_every_card_of_the_pack_is_a_file_for_any_comfyui_with_what_it_needs_beside_it(self):
        self.nodes = {name: entry for path in sorted(places.PACK.glob("*/captured/object_info.json")) for name, entry in json.loads(path.read_text(encoding="utf-8")).items()}
        for id, card in shelf.ours().items():
            for choice in card.choices:
                with self.subTest(card=id, model=choice.id):
                    answer, text = self.give(id, model=choice.id)
                    document = json.loads(text)
                    nodes = [*document["nodes"], *(node for inner in document["definitions"]["subgraphs"] for node in inner["nodes"])]
                    note = next(node for node in nodes if node["type"] == "MarkdownNote")["widgets_values"][0]
                    named = {model["name"]: model for node in nodes for model in node["properties"].get("models", ())}
                    graph = card.graph(choice, {})
                    self.assertEqual(sorted(node["class_type"] for name, node in graph.items()), sorted(node["class_type"] for node in job.read(document, self.nodes).graph.values()))
                    for file in choice.loads(models.files(choice.model)) if choice.model else ():
                        self.assertIn(file["name"], note)
                        if any(file["name"] in node["inputs"].values() for node in graph.values()):
                            self.assertTrue(named[file["name"]]["url"].startswith("https://"))
                    self.assertIn(f"take {card.part} ", note)
                    self.assertNotIn(str(self.root), text)

    def test_a_workflow_of_ones_own_needs_no_question(self):
        read = desk.read_workflow(self.chat, self.file(heron())).result["workflow"]
        self.assertIn("card", operations.run("make_card", {"name": "Heron", "workflow": read}, self.chat)["result"])

    def test_a_card_that_holds_what_no_card_holds_is_left_alone(self):
        _, text = self.give(self.private())
        for spoil in (
            lambda card, graph: card.update({"script": "import os"}), lambda card, graph: card["own"].update({"run": "x"}), lambda card, graph: card.update({"envelope": "../../x"}),
            lambda card, graph: graph["_sheet"]["bind"].update({"cfg": ["nowhere.cfg"]}), lambda card, graph: graph.update({"x": "y"}), lambda card, graph: card.pop("controls"),
        ):
            document = json.loads(text)
            inside = document["extra"]["underlight_card"]
            one = inside["cards"][inside["card"]]
            spoil(one["card"], one["graph"])
            with self.assertRaises(Trouble) as told:
                desk.read_workflow(self.chat, self.file(document, "bad.json"))
            self.assertEqual(told.exception.code, "card_damaged")
        document = json.loads(text)
        inside = document["extra"]["underlight_card"]
        inside["cards"] = {"../../evil": inside["cards"][inside["card"]]}
        inside["card"] = "../../evil"
        with self.assertRaises(Trouble):
            desk.read_workflow(self.chat, self.file(document, "bad.json"))

    def test_a_card_that_would_not_load_leaves_no_folder_behind(self):
        first = self.private()
        _, text = self.give(first)
        cards, kept = self.where.data / "cards", sorted(path.name for path in (self.where.data / "cards").iterdir())
        half = cards / "heron_too" / "card.json"
        half.parent.mkdir()
        half.write_text("{", encoding="utf-8")

        def spoilt(**changes):
            document = json.loads(text)
            inside = document["extra"]["underlight_card"]
            one = inside["cards"].pop(inside["card"])
            inside["card"], one["card"]["id"] = "heron_too", "heron_too"
            one["card"]["own"].update(changes)
            inside["cards"]["heron_too"] = one
            return self.file(document, "bad.json")

        then = {"card": "circle_it", "model": "nothing", "settings": {}}
        for changes in ({"then": [{**then, "card": "heron_too"}]}, {"then": [{"card": "circle_it", "settings": {}}]}, {"kind": "steps", "steps": []}):
            with self.assertRaises(Trouble) as told:
                desk.read_workflow(self.chat, spoilt(**changes))
            self.assertEqual(told.exception.code, "card_damaged")
        for changes, code in (({"then": [then]}, "card_damaged"), ({"kind": "steps", "steps": [{**then, "card": "nobody_has_it"}]}, "own_card_lacks_cards")):
            read = desk.read_workflow(self.chat, spoilt(**changes)).result["workflow"]
            with self.assertRaises(Trouble) as told:
                desk.make_card(self.chat, name="Too", workflow=read)
            self.assertEqual(told.exception.code, code)
        self.assertEqual((sorted(path.name for path in cards.iterdir()), half.read_text("utf-8")), (sorted([*kept, "heron_too"]), "{"))

    def test_a_card_of_steps_brings_the_own_cards_that_do_them(self):
        first = self.private()
        read = desk.read_workflow(self.chat, self.file(bigger(), "bigger.json")).result["workflow"]
        second = desk.make_card(self.chat, name="Bigger", workflow=read, outside=["upscale"]).result["card"]
        desk.change_card(self.chat, first, then={"card": second, "settings": {"upscale": 3}})
        _, text = self.give(first)
        desk.put_card_away(self.chat, first)
        read = desk.read_workflow(self.chat, self.file(json.loads(text), "given.json")).result
        self.assertEqual(read["card"]["steps"], 2)
        there = shelf.card(desk.make_card(self.chat, name="Both", workflow=read["workflow"]).result["card"])
        self.assertNotEqual(there.steps[1]["card"], second)
        self.assertIn(there.steps[1]["card"], shelf.cards())

    def test_words_of_a_step_inside_an_own_card_are_shown_before_it_goes_away(self):
        first = self.private()
        read = desk.read_workflow(self.chat, self.file(bigger(), "bigger.json")).result["workflow"]
        second = desk.make_card(self.chat, name="Bigger", workflow=read, outside=["upscale"]).result["card"]
        desk.change_card(self.chat, first, then={"card": second, "settings": {"upscale": 3}})
        kept = shelf.card(second)
        deeper = replace(kept, steps=({"card": second, "model": "own", "settings": {}}, {"card": "circle_it", "prompt": "my sister smiles"}))
        with mock.patch.dict(shelf.cards(), {second: deeper}), mock.patch.object(shelf, "card", side_effect=lambda id, real=shelf.card: deeper if id == second else real(id)):
            self.assertEqual(giving.later_words(shelf.card(first)), ["circle_it: my sister smiles"])


if __name__ == "__main__":
    unittest.main()
