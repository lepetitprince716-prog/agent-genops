import sys
import unittest
from pathlib import Path
from unittest import mock

sys.argv = [sys.argv[0], "--cpu"]
sys.path.insert(0, str(Path(sys.executable).resolve().parent.parent / "ComfyUI"))
try:
    import comfy.options

    comfy.options.enable_args_parsing()
    from underlight.stage.nodes import SetTheStage
except ImportError as error:
    raise unittest.SkipTest(f"needs ComfyUI: {error}") from None

from underlight.hub import texts


class Nodes(unittest.TestCase):
    def test_a_stage_written_by_hand_is_told_in_a_sentence_what_is_wrong_with_it(self):
        for stage, said in (('{"things": [{"shape": "box", "colour": "red"}]}', "things has no colour"), ('{"things": [{"name": "her", "shape": "figure", "pose": "swim"}]}', "her.pose cannot be swim. It can be: at_ease,"), ('{"things": []', "stage could not be read")):
            with mock.patch.object(texts, "computers", return_value="en"), self.assertRaises(ValueError) as raised:
                SetTheStage.execute(stage)
            self.assertIn(said, str(raised.exception))


if __name__ == "__main__":
    unittest.main()
