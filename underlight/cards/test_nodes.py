import json
import sys
import unittest
from pathlib import Path

sys.argv = [sys.argv[0], "--cpu"]
sys.path.insert(0, str(Path(sys.executable).resolve().parent.parent / "ComfyUI"))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    from underlight import cards

    NODES = [node.define_schema() for node in cards.nodes()]
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

from underlight.cards.sizes import SIZES
from underlight.cards.small_nodes import Words

LOCALES = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in Path(cards.__file__).parents[1].glob("locales/*/nodeDefs.json")}
SAYS_IT_ALL = {"model", "clip", "vae", "sampler", "words", "width", "height"}
"""Names that need no sentence beside them."""


class InTheEditor(unittest.TestCase):
    def test_every_node_says_what_it_does_and_so_does_what_goes_in_and_out(self):
        for node in NODES:
            self.assertTrue(node.description, node.node_id)
            self.assertEqual([slot.id for slot in (*node.inputs, *node.outputs) if not slot.tooltip and slot.id not in SAYS_IT_ALL and slot.display_name not in SAYS_IT_ALL], [], node.node_id)

    def test_it_says_the_same_in_every_language(self):
        self.assertEqual(set(LOCALES), {"zh", "zh-TW", "ja", "ko"})
        for language, words in LOCALES.items():
            for node in NODES:
                its = words.get(node.node_id, {})
                self.assertTrue(its.get("display_name") and its.get("description"), (language, node.node_id))
                for slots, said in (({slot.id: slot for slot in node.inputs}, its["inputs"]), ({str(n): slot for n, slot in enumerate(node.outputs)}, its["outputs"])):
                    self.assertEqual({name: bool(slot.tooltip) for name, slot in slots.items()}, {name: "tooltip" in slot for name, slot in said.items()}, (language, node.node_id))
                    self.assertTrue(all(slot["name"] for slot in said.values()), (language, node.node_id))

    def test_without_words_nothing_is_drawn(self):
        for nothing in ("", " \n"):
            self.assertIsInstance(Words.validate_inputs(nothing), str)
            with self.assertRaises(ValueError):
                Words.execute(nothing)
        self.assertEqual((Words.validate_inputs(), Words.validate_inputs("a cat"), Words.execute(" a cat ").args), (True, True, ("a cat",)))

    def test_the_sizes_of_a_shape_are_the_ones_it_gives(self):
        for language, words in LOCALES.items():
            told = words["UnderlightShape"]["inputs"]["shape"]["tooltip"]
            for shape, (width, height) in SIZES.items():
                self.assertRegex(told, rf"{shape}\b[^\d]*{width} x {height}", language)


if __name__ == "__main__":
    unittest.main()
