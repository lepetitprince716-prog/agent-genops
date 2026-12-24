import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ..hub import Trouble

from . import RecipeError, rebuild, sheet
from .compare import differences, turns
from .cwc.canvas.model import Canvas
from .cwc.nodedefs.derive import widget_layout
from .cwc.prompt.from_canvas import canvas_to_prompt
from .definitions import of_types
from .inside import HEAD, ROOM, SEEN
from .reading import Reading
from .rebuild import as_a_graph
from .recipe import split

HERE = Path(__file__).resolve().parent
KNOWN = json.loads((HERE / "captured" / "definitions.json").read_text(encoding="utf-8"))
EDITED = json.loads((HERE / "captured" / "edited.json").read_text(encoding="utf-8"))["saved"]
CLIP = json.loads((HERE / "captured" / "clip.edited.json").read_text(encoding="utf-8"))
GRAPHS = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in (HERE / "captured" / "graphs").glob("*.json")}
AWKWARD = 'miku \\(vocaloid\\), {red|blue} hair // http://x.y /* z */ \\\\ "a" | 初音\nend'


def runs(document, known=KNOWN):
    """What the editor would run. The compiler's tests hold this against real exports; `compare.py` asks the editor itself.
    It knows one level of cards; deeper ones are read by `Reading`, which a test below holds against a real export."""
    cards = {each["id"] for each in document["definitions"]["subgraphs"]}
    if any(node["type"] in cards for each in document["definitions"]["subgraphs"] for node in each["nodes"]):
        ids = {name: id for id, name in document["extra"]["underlight"]["parts"].items()}
        graph, _ = as_a_graph(Reading(copy.deepcopy(document), of_types(known, set(known))), of_types(known, set(known)), known)
        return {ids[name]: {**node, "inputs": {key: [ids[value[0]], value[1]] if isinstance(value, list) else value for key, value in node["inputs"].items()}} for name, node in graph.items()}
    return canvas_to_prompt(Canvas(copy.deepcopy(document)), of_types(known, set(known)), widget_layout=widget_layout, expand_subgraphs=True)


def named(document, name):
    every = [*(node for each in document["definitions"]["subgraphs"] for node in each["nodes"]), *document["nodes"]]
    return next(node for node in every if node["properties"].get("underlight") == name)


def level(document, *path):
    """The card at a path, and what is inside it."""
    inside = {each["id"]: each for each in document["definitions"]["subgraphs"]}
    nodes = document["nodes"]
    for name in path:
        host = next(node for node in nodes if node["properties"].get("underlight") == name and node["type"] in inside)
        nodes = inside[host["type"]]["nodes"]
    return host, inside[host["type"]]


def fields(host):
    return dict(zip([slot["name"] for slot in host["inputs"] if "widget" in slot], host["widgets_values"]))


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

    def test_a_graph_of_one_node_is_a_sheet_too(self):
        self.assertEqual([node["type"] for node in self.check({"photo": small()["photo"]})["nodes"]], ["LoadImage"])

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
                    nodes = {node["id"]: node for node in each["nodes"]}
                    boxes = {id: (*node["pos"], node["pos"][0] + node["size"][0], node["pos"][1] + node["size"][1]) for id, node in nodes.items()}
                    left, right = min(box[0] for box in boxes.values()), max(box[2] for box in boxes.values())
                    for link in each["links"]:
                        if link.get("hidden"):
                            continue
                        start, end = boxes.get(link["origin_id"], (0, 0, left - 1, 0))[2], boxes.get(link["target_id"], (right + 1, 0, 0, 0))[0]
                        self.assertLess(start, end)
                        heights = sorted(self.height(each, nodes, link, side) for side in ("origin", "target"))
                        self.assertEqual([id for id, box in boxes.items() if start < box[2] and box[0] < end and heights[0] < box[3] and box[1] < heights[1]], [])
                    for number, one in boxes.items():
                        for other, two in boxes.items():
                            self.assertFalse(number < other and one[0] < two[2] and two[0] < one[2] and one[1] < two[3] and two[1] < one[3])

    @staticmethod
    def height(level, nodes, link, side):
        node, slot = nodes.get(link[f"{side}_id"]), link[f"{side}_slot"]
        return node["pos"][1] + 12 + 20 * slot if node else level["inputs" if side == "origin" else "outputs"][slot]["pos"][1]

    def test_two_wires_that_are_not_drawn_never_share_a_name(self):
        for graph in GRAPHS.values():
            for each in sheet(graph, KNOWN, lambda key: "same")["definitions"]["subgraphs"]:
                sources, nodes = {}, {node["id"]: node for node in each["nodes"]}
                into = {link["target_id"]: link for link in each["links"] if link["origin_id"] == -10}
                for link in each["links"]:
                    if link.get("hidden"):
                        if nodes.get(link["origin_id"], {"type": ""})["type"].startswith("Primitive"):
                            link = {**into.get(link["origin_id"], link), "label": link["label"]}  # hands on what it is given
                        self.assertEqual(sources.setdefault(link["label"], (link["origin_id"], link["origin_slot"])), (link["origin_id"], link["origin_slot"]))

    def test_the_finished_picture_and_the_recipe_travel_in_the_file(self):
        shown = {"filename": "a.png", "subfolder": "", "type": "output"}
        mark = sheet(GRAPHS["anima"], KNOWN, str, shown)["extra"]["underlight"]
        self.assertEqual((mark["shown"], mark["recipe"]), (shown, GRAPHS["anima"]["_sheet"]))


class InsideTest(unittest.TestCase):
    """Cards inside a card, on a film of thirty nodes and six inner cards."""

    def setUp(self):
        self.document = sheet(GRAPHS["clip"], KNOWN, str)
        self.host, self.inside = level(self.document, "move")
        self.graph = split(GRAPHS["clip"])[0]

    def test_what_the_editor_ran_is_what_we_read_from_the_file_it_saved(self):
        want = {id: {"class_type": node["class_type"], "inputs": node["inputs"]} for id, node in CLIP["prompt"].items()}
        self.assertEqual(differences(want, runs(CLIP["saved"]), {}, KNOWN), [])

    def test_a_wire_or_a_value_that_goes_astray_is_seen(self):
        parts = self.document["extra"]["underlight"]["parts"]
        first, inside = level(self.document, "move", "first")
        two = [link for link in inside["links"] if link["origin_id"] == -10 and link["origin_slot"] in (0, 1)]
        two[0]["origin_slot"], two[1]["origin_slot"] = 1, 0
        level(self.document, "move", "steps")[0]["widgets_values"][0] = 21
        self.assertEqual(
            [line.split(":")[0] for line in differences(self.graph, runs(self.document), parts, KNOWN)],
            ["draw_first.negative", "draw_first.positive", "steps.value"],
        )

    def test_every_part_is_named_by_the_path_it_runs_under(self):
        parts = self.document["extra"]["underlight"]["parts"]
        self.assertEqual(sorted(parts.values()), sorted(self.graph))
        steps = level(self.document, "move", "steps")[0]["id"]
        self.assertEqual(parts[f"2:{steps}:{named(self.document, 'cfg')['id']}"], "cfg")
        self.assertEqual({id.count(":") for id, name in parts.items() if name not in ("picture", "save")}, {2})

    def test_a_value_turned_at_any_depth_reaches_its_inputs_and_no_others(self):
        parts = self.document["extra"]["underlight"]["parts"]
        tried = turns(self.document, KNOWN)
        self.assertEqual({len(each["at"]) for each in tried}, {1, 2, 3})
        for each in tried:
            with self.subTest(str(each["at"])):
                document, graph = copy.deepcopy(self.document), copy.deepcopy(self.graph)
                nodes = {node["id"]: node for nodes in [document["nodes"], *(inner["nodes"] for inner in document["definitions"]["subgraphs"])] for node in nodes}
                node = nodes[each["at"][-1]]
                if "widgets_values_named" in node:
                    node["widgets_values_named"][each["name"]] = each["value"]
                else:
                    node["widgets_values"][list(fields(node)).index(each["name"])] = each["value"]
                for part, field in each["follow"]:
                    graph[part]["inputs"][field] = each["value"]
                self.assertEqual(differences(graph, runs(document), parts, KNOWN), [])

    def test_a_fed_field_shows_the_number_that_arrives(self):
        for draft, steps, cfg, at in ((False, 20, 3.5, 10), (True, 4, 1, 2)):
            graph = copy.deepcopy(GRAPHS["clip"])
            graph["draft"]["inputs"]["value"] = draft
            document = sheet(graph, KNOWN, str)
            for name, handed in (("first", "end_at_step"), ("second", "start_at_step")):
                shown, inner = fields(level(document, "move", name)[0]), named(document, f"draw_{name}")["widgets_values_named"]
                self.assertEqual([(each["steps"], each["cfg"], each[handed]) for each in (shown, inner)], [(steps, cfg, at)] * 2)
                self.assertEqual(shown["switch"], draft)

    def test_no_seed_changes_by_itself(self):
        for graph in GRAPHS.values():
            document = sheet(graph, KNOWN, str)
            seeds = [node["widgets_values_named"]["control_after_generate"] for each in document["definitions"]["subgraphs"] for node in each["nodes"] if "control_after_generate" in node.get("widgets_values_named", {})]
            self.assertEqual(set(seeds), {"fixed"})

    def test_the_picture_a_sampler_works_on_shows_on_its_inner_sheet_only(self):
        shows = {node["properties"]["underlight"]: node["properties"]["previewExposures"] for node in self.inside["nodes"] if "previewExposures" in node["properties"]}
        self.assertEqual({name: [each["sourceNodeId"] for each in found] for name, found in shows.items()}, {name: [str(named(self.document, f"draw_{name}")["id"])] for name in ("first", "second")})
        self.assertNotIn("previewExposures", self.host["properties"])

    def test_numbers_are_names_and_only_what_one_can_look_at_is_drawn(self):
        for link in self.inside["links"]:
            self.assertTrue(link.get("label") if link["type"] not in SEEN else True, link)
        drawn = {(link["origin_id"], link["target_id"]) for link in self.inside["links"] if not link.get("hidden")}
        id = {node["properties"]["underlight"]: node["id"] for node in self.inside["nodes"]}
        self.assertEqual(drawn, {(-10, id["start"]), (-10, id["words"]), (id["start"], id["first"]), (id["first"], id["second"]), (id["second"], id["last"]), (id["last"], -20)})
        arrows = {("words", "start", "words"), ("start", "first", "picture"), ("first", "second", "picture"), ("second", "last", "picture"), ("steps", "first", "numbers"), ("steps", "second", "numbers")}
        self.assertEqual({tuple(arrow) for arrow in self.inside["extra"]["underlight"]["arrows"]}, {(id[one], id[other], kind) for one, other, kind in arrows})

    def test_inner_cards_stand_where_the_recipe_says_and_in_columns_without_one(self):
        places = GRAPHS["clip"]["_sheet"]["cards"]["move"]["inside"]
        self.assertEqual({node["properties"]["underlight"]: node["pos"] for node in self.inside["nodes"]}, {name: card["at"] for name, card in places.items()})
        graph = copy.deepcopy(GRAPHS["clip"])
        for card in graph["_sheet"]["cards"]["move"]["inside"].values():
            del card["at"]
        x = {node["properties"]["underlight"]: node["pos"][0] for node in level(sheet(graph, KNOWN, str), "move")[1]["nodes"]}
        self.assertLess(x["words"], x["start"])
        self.assertLess(x["start"], x["first"])
        self.assertLess(x["first"], x["second"])

    def test_the_deepest_level_can_be_read_at_full_size(self):
        for inner in self.inside["nodes"]:
            nodes = level(self.document, "move", inner["properties"]["underlight"])[1]["nodes"]
            wide = max(node["pos"][0] + node["size"][0] for node in nodes) - min(node["pos"][0] for node in nodes)
            high = max(node["pos"][1] + node["size"][1] for node in nodes) - min(node["pos"][1] for node in nodes) + HEAD
            self.assertTrue(wide <= ROOM[0] and high <= ROOM[1], (inner["title"], wide, high))

    def test_a_card_without_cards_inside_is_read_at_more_than_half_its_size(self):
        for name, graph in GRAPHS.items():
            for each in sheet(graph, KNOWN, str)["definitions"]["subgraphs"]:
                boxes = [(*node["pos"], *node["size"]) for node in each["nodes"]]
                wide = max(left + wide for left, _, wide, _ in boxes) - min(box[0] for box in boxes)
                high = max(top + high for _, top, _, high in boxes) - min(box[1] for box in boxes)
                self.assertGreater(min(ROOM[0] / wide, ROOM[1] / high), 0.55, (name, each["name"]))

    def test_nodes_that_comfyui_can_name_keep_no_title_of_ours(self):
        graph = copy.deepcopy(GRAPHS["moss"])
        graph["_sheet"]["cards"]["draw"]["inside"] = {"all": {"parts": ["draw"]}}
        document = sheet(graph, KNOWN, str)
        self.assertNotIn("title", named(document, "guide"))
        self.assertEqual(named(document, "fewer_calls")["title"], "part.fewer_calls")

    def test_a_setting_reaches_a_part_through_every_card_and_is_one_field_in_each(self):
        cards = {
            "work": {"show": [{"control": "wide", "to": ["one.width", "two.width"], "label": "wide"}], "inside": {
                "first": {"parts": ["photo", "one"], "show": [{"control": "mine", "to": ["one.width"], "label": "inner"}, {"control": "tall", "to": ["one.height"]}]},
                "second": {"parts": ["two"], "fold": True},
            }},
            "out": {"parts": ["save"]},
        }
        document = sheet(small(cards=cards), KNOWN, str)
        self.assertEqual([[slot["name"] for slot in level(document, "work", name)[0]["inputs"] if "widget" in slot] for name in ("first", "second")], [["mine", "tall"], ["wide"]])
        level(document, "work")[0]["widgets_values"] = [640]
        ran = runs(document)
        self.assertEqual([(node["inputs"]["width"], node["inputs"]["height"]) for node in ran.values() if node["class_type"] == "ImageScale"], [(640, 512), (640, 512)])
        cards["work"]["inside"]["first"]["show"] = [{"control": "both", "to": ["one.width", "one.height"]}]
        with self.assertRaisesRegex(RecipeError, "one.height"):
            sheet(small(cards=cards), KNOWN, str)

    def test_a_part_no_inner_card_names_joins_the_one_that_needs_it(self):
        cards = {"work": {"parts": ["photo", "one", "two"], "inside": {"late": {"parts": ["two"]}}}, "out": {"parts": ["save"]}}
        document = sheet(small(cards=cards), KNOWN, str)
        self.assertEqual(len(level(document, "work", "late")[1]["nodes"]), 3)
        self.assertEqual(differences(split(small())[0], runs(document), document["extra"]["underlight"]["parts"], KNOWN), [])


def chinese(key):
    return f"漢 {key}"


class RebuildTest(unittest.TestCase):
    """`captured/edited.json` is what the editor saved after somebody wrote, moved, renamed, coloured and added something."""

    def test_a_fresh_sheet_comes_back_as_it_was(self):
        document = sheet(GRAPHS["moss"], KNOWN, str)
        self.assertEqual(rebuild(document, KNOWN, str), document)

    def test_a_field_without_a_value_in_the_file_is_read_like_the_editor_sends_it(self):
        """No file keeps the view of a comparison, and only the editor knows of the picture of a 3D view and its buttons."""
        core = json.loads((HERE / "cwc" / "data" / "core_nodedefs.json").read_text(encoding="utf-8"))["nodes"]
        known = {**KNOWN, "Load3D": core["Load3D"], "SaveGLB": core["SaveGLB"]}
        graph = {
            **small(), "seen": {"class_type": "ImageCompare", "inputs": {"image_a": ["photo", 0], "image_b": ["two", 0]}},
            "shape": {"class_type": "Load3D", "inputs": {"model_file": "none", "image": "", "width": 64, "height": 64}},
            "mesh": {"class_type": "SaveGLB", "inputs": {"mesh": ["shape", 6], "filename_prefix": "x"}},
        }
        document = sheet(graph, known, str)
        defs = of_types(known, set(known))
        back, _ = as_a_graph(Reading(document, defs), defs, known)
        self.assertEqual((back["seen"]["inputs"]["compare_view"], back["mesh"]["inputs"]["image"]), ({"__value__": ["", ""]}, ""))
        self.assertEqual({name: set(node["inputs"]) for name, node in back.items()}, {document["extra"]["underlight"]["parts"][id]: set(node["inputs"]) for id, node in runs(document, known).items()})

    def test_a_curve_on_a_sheet_goes_out_with_its_type(self):
        core = json.loads((HERE / "cwc" / "data" / "core_nodedefs.json").read_text(encoding="utf-8"))["nodes"]
        known = {**KNOWN, "CurveEditor": core["CurveEditor"]}
        curve = {"__type__": "CURVE", "__value__": {"points": [[0, 0.2], [1, 0.8]], "interpolation": "linear"}}
        document = sheet({**small(), "curve": {"class_type": "CurveEditor", "inputs": {"curve": curve}}}, known, str)
        defs = of_types(known, set(known))
        self.assertEqual(as_a_graph(Reading(document, defs), defs, known)[0]["curve"]["inputs"], {"curve": curve})

    def test_a_fresh_sheet_with_inner_cards_comes_back_as_it_was(self):
        document = sheet(GRAPHS["clip"], KNOWN, str)
        self.assertEqual(rebuild(document, KNOWN, str), document)

    def test_what_the_person_did_at_every_depth_stays_from_one_language_to_another_and_back(self):
        ran = {id: (node["class_type"], node["inputs"]) for id, node in runs(CLIP["saved"]).items()}
        document = copy.deepcopy(CLIP["saved"])
        for say, title in ((chinese, chinese("Fill in detail")), (str, "Fill in detail")):
            document = rebuild(document, KNOWN, say)
            self.assertEqual({id: (node["class_type"], node["inputs"]) for id, node in runs(document).items()}, ran)
            steps, second = level(document, "move", "steps")[0], level(document, "move", "second")[0]
            self.assertEqual((steps["title"], steps["color"], steps["pos"], second["title"]), ("My numbers", "#335533", [300, 420], title))
            self.assertEqual((fields(steps)["steps"], fields(steps)["draft_steps"], fields(steps)["cfg"], fields(second)["steps"], fields(second)["cfg"]), (24, 6, 4.5, 6, 1))
            shift = named(document, "shift_second")
            self.assertEqual((shift["title"], shift["pos"], shift["widgets_values"]), ("Mine", [10, 300], [8]))
            self.assertEqual(level(document, "move", "words")[0]["widgets_values"][0], "{a|b} // dull")
            self.assertNotIn("title", named(document, "draw_first"))

    def test_a_sheet_that_was_rewired_deep_inside_is_left_alone(self):
        document = copy.deepcopy(CLIP["saved"])
        _, inside = level(document, "move", "second")
        sampler = next(node for node in inside["nodes"] if node["type"] == "KSamplerAdvanced")
        gone = next(slot for slot in sampler["inputs"] if slot["name"] == "negative")
        inside["links"] = [link for link in inside["links"] if link["id"] != gone["link"]]
        gone["link"] = None
        self.assertIsNone(rebuild(document, KNOWN, chinese))
        document = copy.deepcopy(CLIP["saved"])
        level(document, "move", "first")[0]["inputs"].append({"name": "shift", "type": "FLOAT", "widget": {"name": "shift"}, "link": None})
        self.assertIsNone(rebuild(document, KNOWN, chinese))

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


class CompareTest(unittest.TestCase):
    def test_it_runs_where_the_folder_around_the_parts_has_another_name(self):
        with tempfile.TemporaryDirectory() as folder:
            for part in ("hub", "canvas"):
                shutil.copytree(HERE.parent / part, Path(folder, "a-piece", part), ignore=shutil.ignore_patterns("tests", "docs", "showcase", "tools", "__pycache__"))
            asked = [sys.executable, "-B", str(Path(folder, "a-piece", "canvas", "compare.py")), "--help"]
            done = subprocess.run(asked, env={name: value for name, value in os.environ.items() if name != "PYTHONPATH"}, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual((done.returncode, done.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main()
