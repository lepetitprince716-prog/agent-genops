import json
import sys
import unittest
from pathlib import Path

sys.argv = [sys.argv[0], "--cpu"]
sys.path.insert(0, str(Path(sys.executable).resolve().parent.parent / "ComfyUI"))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    import torch

    from underlight.ink import nodes
    from underlight.ink.node import Ink
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

PACK = Path(__file__).resolve().parents[1]


class InTheEditor(unittest.TestCase):
    def test_every_input_and_output_says_what_it_is_in_five_languages(self) -> None:
        locales = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in PACK.glob("locales/*/nodeDefs.json")}
        self.assertEqual(set(locales), {"zh", "zh-TW", "ja", "ko"})
        for node in nodes():
            schema = node.define_schema()
            self.assertTrue(schema.description and all(port.tooltip for port in (*schema.inputs, *schema.outputs)), schema.node_id)
            for language, words in locales.items():
                with self.subTest(node=schema.node_id, language=language):
                    said = words[schema.node_id]
                    self.assertTrue(said["display_name"] and said["description"])
                    self.assertEqual({name for name, its in said["inputs"].items() if its["name"] and its["tooltip"]}, {port.id for port in schema.inputs})
                    self.assertEqual([name for name, its in said["outputs"].items() if its["name"] and its["tooltip"]], [str(n) for n, _ in enumerate(schema.outputs)])
