import json
import unittest

from cwc.tests import support  # noqa: F401

from cwc.nodedefs.registry import CORE_FILE, NodeDefs
from cwc.resources import read_json


class OnlyTest(unittest.TestCase):
    def test_a_few_types_are_described_as_they_are_among_all(self):
        some = {"KSampler", "LoadImage", "SaveGLB", "CLIPTextEncode", "ImageCompare", "ResizeImageMaskNode"}
        server = {name: json.loads(json.dumps(entry)) for name, entry in read_json(CORE_FILE)["nodes"].items() if name in some}
        every, few = NodeDefs.load(object_info=server), NodeDefs.load(object_info=server, only=some)
        for name in some:
            with self.subTest(name):
                self.assertIsNotNone(every.get(name))
                self.assertEqual(few.get(name), every.get(name))
        self.assertIsNone(few.get("VAEDecode"))
        self.assertIsNotNone(few.get("MarkdownNote"))


if __name__ == "__main__":
    unittest.main()
