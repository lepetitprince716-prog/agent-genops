import copy
import json
import unittest
from pathlib import Path

from ..hub import Trouble, texts

from . import RecipeError, rebuild, sheet
from .compare import differences
from .cwc.canvas.model import Canvas
from .cwc.nodedefs.derive import widget_layout
from .cwc.prompt.from_canvas import canvas_to_prompt
from .definitions import of_types
from .recipe import split

HERE = Path(__file__).resolve().parent
KNOWN = json.loads((HERE / "captured" / "definitions.json").read_text(encoding="utf-8"))
EDITED = json.loads((HERE / "captured" / "edited.json").read_text(encoding="utf-8"))["saved"]
GRAPHS = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (HERE.parent / "cards" / "text_to_picture" / "graphs").glob("*.json")}
AWKWARD = 'miku \\(vocaloid\\), {red|blue} hair // http://x.y /* z */ \\\\ "a" | 初音\nend'


def runs(document, known=KNOWN):
    """What the editor would run. The compiler's tests hold this against real exports; `compare.py` asks the editor itself."""
    return canvas_to_prompt(Canvas(copy.deepcopy(document)), of_types(known, set(known)), widget_layout=widget_layout, expand_subgraphs=True)


def named(document, name):
    every = [*(node for each in document["definitions"]["subgraphs"] for node in each["nodes"]), *document["nodes"]]
    return next(node for node in every if node["properties"].get("underlight") == name)


def small(**sheet_):
    return {
        "_sheet": {"format": 1, **sheet_},
        "photo": {"class_type": "LoadImage", "inputs": {"image": "example.png"}},
        "one": {"class_type": "ImageScale", "inputs": {"image": ["photo", 0], "upscale_method": "lanczos", "width": 512, "height": 512, "crop": "disabled"}},
        "two": {"class_type": "ImageScale", "inputs": {"image": ["one", 0], "upscale_method": "lanczos", "width": 512, "height": 512, "crop": "disabled"}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["two", 0], "filename_prefix": "x"}},
    }


class SheetTest(unittest.TestCase):
    def check(self, graph):
        document = sheet(graph, KNOWN, str)
        self.assertEqual(differences(split(graph)[0], runs(document), document["extra"]["underlight"]["parts"], KNOWN), [])
        return document

    def test_every_model_runs_the_same_graph_from_its_sheet(self):
        self.assertTrue(GRAPHS)
        for name, graph in GRAPHS.items():
            with self.subTest(name):
                self.check(graph)
                graph = copy.deepcopy(graph)
                for place in graph["_sheet"]["bind"]["prompt"]:
                    part, field = place.split(".")
                    graph[part]["inputs"][field] = AWKWARD
                self.check(graph)

    def test_words_with_signs_survive_on_a_plain_node_and_inside_a_card(self):
        graph = small()
        graph["save"]["inputs"]["filename_prefix"] = AWKWARD
        self.check(graph)

    def test_numbers_are_used_once_in_the_whole_file(self):
        document = sheet(GRAPHS["moss"], KNOWN, str)
        inside = document["definitions"]["subgraphs"]
        nodes = [node["id"] for node in document["nodes"]] + [node["id"] for each in inside for node in each["nodes"]]
        links = [link[0] for link in document["links"]] + [link["id"] for each in inside for link in each["links"]]
        self.assertEqual((len(nodes), len(links)), (len(set(nodes)), len(set(links))))

    def test_the_file_carries_no_colours_and_no_proxy_widgets(self):
        written = json.dumps(sheet(GRAPHS["moss"], KNOWN, str))
        for word in ("proxyWidgets", '"color"', '"bgcolor"'):
            self.assertNotIn(word, written)

    def test_a_single_plain_part_stays_a_node_and_can_be_closed_too(self):
        cards = {"in": {"parts": ["photo"], "title": "Yours"}, "work": {"parts": ["one", "two"]}, "out": {"parts": ["save"]}}
        document = self.check(small(cards=cards))
        self.assertEqual((named(document, "photo")["title"], document["nodes"][0]["type"]), ("Yours", "LoadImage"))
        cards["in"]["fold"] = True
        self.assertNotEqual(self.check(small(cards=cards))["nodes"][0]["type"], "LoadImage")

    def test_one_control_drives_every_input_it_names(self):
        cards = {
            "in": {"parts": ["photo"]}, "out": {"parts": ["save"]},
            "work": {"parts": ["one", "two"], "show": [{"control": "width", "to": ["one.width", "two.width"], "label": "wide"}]},
        }
        document = self.check(small(cards=cards))
        host = named(document, "work")
        self.assertEqual((host["inputs"][-1]["label"], host["widgets_values"]), ("wide", [512]))
        host["widgets_values"] = [640]
        self.assertEqual([node["inputs"]["width"] for node in runs(document).values() if node["class_type"] == "ImageScale"], [640, 640])

    def test_a_forgotten_part_joins_the_card_that_needs_it(self):
        document = self.check(small(cards={"work": {"parts": ["two"]}, "out": {"parts": ["save"]}}))
        self.assertEqual(len(document["nodes"]), 2)

    def test_a_recipe_that_does_not_fit_says_where(self):
        for cards, word in [
            ({"a": {"parts": ["nobody"]}}, "nobody"),
            ({"a": {"parts": ["one"]}, "b": {"parts": ["one", "two", "save"]}}, "one"),
            ({"a": {"parts": ["photo", "two"]}, "b": {"parts": ["one"]}, "c": {"parts": ["save"]}}, "circle"),
            ({"a": {"parts": ["photo", "one", "two"], "show": [{"control": "x", "to": ["one.nothing"]}]}, "b": {"parts": ["save"]}}, "nothing"),
            ({"a": {"parts": ["photo", "one"]}}, "save"),
        ]:
            with self.subTest(word), self.assertRaisesRegex(RecipeError, word):
                sheet(small(cards=cards), KNOWN, str)

    def test_a_node_this_comfyui_does_not_know_is_a_trouble(self):
        with self.assertRaises(Trouble) as caught:
            sheet(small(), {name: entry for name, entry in KNOWN.items() if name != "ImageScale"}, str)
        self.assertEqual(caught.exception.code, "nodes_unknown")

    def test_inside_a_card_wires_run_right_and_never_across_a_part(self):
        for name, graph in GRAPHS.items():
            for each in sheet(graph, KNOWN, str)["definitions"]["subgraphs"]:
                with self.subTest(f"{name}: {each['name']}"):
                    boxes = {node["id"]: (*node["pos"], node["pos"][0] + node["size"][0], node["pos"][1] + node["size"][1]) for node in each["nodes"]}
                    left, right = min(box[0] for box in boxes.values()), max(box[2] for box in boxes.values())
                    for link in each["links"]:
                        start, end = boxes.get(link["origin_id"], (0, 0, left - 1, 0))[2], boxes.get(link["target_id"], (right + 1, 0, 0, 0))[0]
                        self.assertLess(start, end)
                        if not link.get("hidden"):
                            self.assertEqual([number for number, box in boxes.items() if start < box[2] and box[0] < end], [])
                    for number, one in boxes.items():
                        for other, two in boxes.items():
                            self.assertFalse(number < other and one[0] < two[2] and two[0] < one[2] and one[1] < two[3] and two[1] < one[3])

    def test_two_wires_that_are_not_drawn_never_share_a_name(self):
        for graph in GRAPHS.values():
            for each in sheet(graph, KNOWN, lambda key: "same")["definitions"]["subgraphs"]:
                sources = {}
                for link in each["links"]:
                    if link.get("hidden"):
                        self.assertEqual(sources.setdefault(link["label"], (link["origin_id"], link["origin_slot"])), (link["origin_id"], link["origin_slot"]))

    def test_the_finished_picture_and_the_recipe_travel_in_the_file(self):
        shown = {"filename": "a.png", "subfolder": "", "type": "output"}
        mark = sheet(GRAPHS["anima"], KNOWN, str, shown)["extra"]["underlight"]
        self.assertEqual((mark["shown"], mark["recipe"]), (shown, GRAPHS["anima"]["_sheet"]))


def chinese(key):
    return texts.say("zh-Hant", f"card.text_to_picture.{key}")


class RebuildTest(unittest.TestCase):
    """`captured/edited.json` is what the editor saved after somebody wrote, moved, renamed, coloured and added something."""

    def test_a_fresh_sheet_comes_back_as_it_was(self):
        document = sheet(GRAPHS["moss"], KNOWN, str)
        self.assertEqual(rebuild(document, KNOWN, str), document)

    def test_the_reader_gets_their_language_and_the_same_graph(self):
        laid = rebuild(copy.deepcopy(EDITED), KNOWN, chinese)
        self.assertEqual(named(laid, "words")["title"], chinese("part.words"))
        self.assertEqual(laid["nodes"][0]["title"], chinese("card.words"))
        plain = {id: (node["class_type"], node["inputs"]) for id, node in runs(EDITED).items()}
        self.assertEqual({id: (node["class_type"], node["inputs"]) for id, node in runs(laid).items()}, plain)

    def test_what_the_person_did_stays(self):
        laid = rebuild(copy.deepcopy(EDITED), KNOWN, chinese)
        words, draw = laid["nodes"][:2]
        self.assertEqual((words["widgets_values"][0], draw["widgets_values"]), (r"a red \(kite\) {x|y} // sky", [77]))
        self.assertEqual((draw["pos"], draw["size"]), ([600, 500], [400, 350]))
        self.assertEqual((named(laid, "save")["title"], named(laid, "save")["color"]), ("Mine", "#335533"))
        self.assertEqual(laid["nodes"][-1]["widgets_values"], ["remember"])
        renamed = copy.deepcopy(EDITED)
        renamed["definitions"]["subgraphs"][0]["name"] = "My words"
        self.assertEqual(rebuild(renamed, KNOWN, chinese)["nodes"][0]["title"], "My words")
        self.assertEqual(laid["extra"]["ds"], EDITED["extra"]["ds"])

    def test_a_choice_of_words_inside_stays_a_choice(self):
        document = sheet(small(cards={"all": {"parts": ["photo", "one", "two"]}, "out": {"parts": ["save"]}}), KNOWN, str)
        save = named(document, "save")
        save["widgets_values"][0] = save["widgets_values_named"]["filename_prefix"] = "{a|b}"
        self.assertEqual(named(rebuild(document, KNOWN, str), "save")["widgets_values"][0], "{a|b}")

    def test_a_sheet_that_was_rewired_is_left_alone(self):
        document = copy.deepcopy(EDITED)
        inside = next(each for each in document["definitions"]["subgraphs"] if any(node["type"] == "KSampler" for node in each["nodes"]))
        sampler = next(node for node in inside["nodes"] if node["type"] == "KSampler")
        gone = next(slot for slot in sampler["inputs"] if slot["name"] == "negative")
        inside["links"] = [link for link in inside["links"] if link["id"] != gone["link"]]
        gone["link"] = None
        self.assertIsNone(rebuild(document, KNOWN, chinese))

    def test_a_setting_somebody_put_on_the_outside_is_not_lost(self):
        document = copy.deepcopy(EDITED)
        document["nodes"][1]["inputs"].append({"name": "steps", "type": "INT", "widget": {"name": "steps"}, "link": None})
        self.assertIsNone(rebuild(document, KNOWN, chinese))

    def test_other_peoples_files_are_left_alone(self):
        self.assertIsNone(rebuild({"nodes": [], "links": [], "version": 0.4}, KNOWN, chinese))

    def test_a_model_is_found_in_the_folder_where_this_computer_keeps_it(self):
        known = copy.deepcopy(KNOWN)
        known["UNETLoader"]["input"]["required"]["unet_name"][0] = ["other.safetensors", "anime\\anima-turbo-v1.2b.safetensors"]
        laid = rebuild(copy.deepcopy(EDITED), known, chinese)
        self.assertEqual(named(laid, "model")["widgets_values"][0], "anime\\anima-turbo-v1.2b.safetensors")

    def test_a_newer_node_with_one_more_setting_keeps_the_others_in_their_place(self):
        known = copy.deepcopy(KNOWN)
        sampler = known["KSampler"]["input"]["required"]
        known["KSampler"]["input"]["required"] = {"model": sampler.pop("model"), "strictness": ["INT", {"default": 3}], **sampler}
        known["KSampler"]["input_order"]["required"].insert(1, "strictness")
        laid = rebuild(copy.deepcopy(EDITED), known, chinese)
        ran = next(node for node in runs(laid, known).values() if node["class_type"] == "KSampler")["inputs"]
        self.assertEqual((ran["strictness"], ran["steps"], ran["seed"]), (3, 11, 77))

    def test_words_this_pack_does_not_know_are_taken_from_the_file(self):
        self.assertEqual(rebuild(copy.deepcopy(EDITED), KNOWN, {}.__getitem__)["nodes"][0]["title"], EDITED["definitions"]["subgraphs"][0]["name"])


if __name__ == "__main__":
    unittest.main()
