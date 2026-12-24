"""What ComfyUI's editor writes itself is a valid input: its prompt, and its subgraphs with the values set on the outside."""
import copy
import json
import unittest

from cwc.tests import support

from cwc.canvas.model import Canvas
from cwc.nodedefs.derive import widget_layout
from cwc.nodedefs.registry import NodeDefs
from cwc.normalize import normalize
from cwc.report import CwcError
from cwc.prompt.from_canvas import canvas_to_prompt
from cwc.prompt.model import prompt_diff

SAVED = json.loads((support.FIXTURES / "editor" / "folded.json").read_text(encoding="utf-8"))
DEFS = NodeDefs.load()


class ExportTest(unittest.TestCase):
    def test_an_exported_prompt_with_subgraph_ids_is_accepted_without_a_word(self):
        doc = copy.deepcopy(SAVED["prompt"])
        doc["1:1002"]["_meta"].update(cnr_id="comfy-core", ver="0.4.0", aux_id="someone/pack")
        authoring, findings = normalize(doc, DEFS, portable=True)
        self.assertEqual(findings, [])
        self.assertEqual(len(authoring.full), len(doc))

    def test_other_colons_are_still_refused(self):
        with self.assertRaises(CwcError):
            normalize({"a:b": {"class_type": "EmptyLatentImage", "inputs": {}}}, DEFS)

    def test_a_wrapped_object_is_read_like_a_wrapped_list(self):
        doc = {
            "1": {"class_type": "LoadImage", "inputs": {"image": "a.png"}},
            "2": {"class_type": "ImageCompare", "inputs": {"image_a": ["1", 0], "compare_view": {"__value__": {"beforeImages": []}}}},
        }
        authoring, _ = normalize(doc, DEFS, portable=True)
        self.assertIn("compare_view", authoring.full["2"]["inputs"])

    def test_a_curve_goes_out_with_its_type_and_is_read_back(self):
        curve = {"points": [[0, 0.2], [1, 0.8]], "interpolation": "linear"}
        sent = {"1": {"class_type": "CurveEditor", "inputs": {"curve": {"__type__": "CURVE", "__value__": curve}}}}
        saved = {"nodes": [{"id": 1, "type": "CurveEditor", "mode": 0, "inputs": [], "outputs": [], "widgets_values": [curve]}], "links": []}
        self.assertEqual(prompt_diff(sent, canvas_to_prompt(Canvas(saved), DEFS, widget_layout=widget_layout)), [])
        authoring, findings = normalize(sent, DEFS)
        self.assertEqual((prompt_diff(sent, authoring.full), authoring.widget_values["1"]["curve"], findings), ([], curve, []))

    def test_a_saved_document_gives_the_prompt_the_editor_gave(self):
        prompt = canvas_to_prompt(Canvas(copy.deepcopy(SAVED["saved"])), DEFS, widget_layout=widget_layout, expand_subgraphs=True)
        self.assertEqual(prompt_diff(SAVED["prompt"], prompt), [])

    def test_a_value_set_on_the_outside_wins_over_the_one_inside(self):
        saved = copy.deepcopy(SAVED["saved"])
        saved["nodes"][0]["widgets_values"] = [r"\(kite\) {red|blue} // sky", 7]
        prompt = canvas_to_prompt(Canvas(saved), DEFS, widget_layout=widget_layout, expand_subgraphs=True)
        self.assertEqual((prompt["1:1005"]["inputs"]["text"], prompt["1:1002"]["inputs"]["seed"]), (r"\(kite\) {red|blue} // sky", 7))


if __name__ == "__main__":
    unittest.main()
