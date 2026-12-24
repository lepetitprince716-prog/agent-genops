import json
import sys
import unittest
from pathlib import Path

sys.argv = [sys.argv[0], "--cpu"]
sys.path.insert(0, str(Path(sys.executable).resolve().parent.parent / "ComfyUI"))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    from underlight.words import node
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

PACK = Path(__file__).resolve().parents[1]


class InTheEditor(unittest.TestCase):
    def test_the_node_and_everything_on_it_says_in_five_languages_what_it_is_for(self):
        schema = node.InEnglish.define_schema()
        self.assertTrue(schema.description and all(one.tooltip for one in [*schema.inputs, *schema.outputs]))
        locales = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in PACK.glob("locales/*/nodeDefs.json")}
        self.assertEqual(set(locales), {"zh", "zh-TW", "ja", "ko"})
        for language, names in locales.items():
            its = names[schema.node_id]
            self.assertTrue(its["display_name"] and its["description"], language)
            self.assertEqual({name for name, one in its["inputs"].items() if one["name"] and one["tooltip"]}, {one.id for one in schema.inputs}, language)
            self.assertEqual({place for place, one in its["outputs"].items() if one["name"] and one["tooltip"]}, {str(at) for at in range(len(schema.outputs))}, language)


if __name__ == "__main__":
    unittest.main()
