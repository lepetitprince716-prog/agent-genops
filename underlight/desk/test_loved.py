import tempfile
import unittest
from pathlib import Path

from underlight.cards import pretend
from underlight.desk import loved
from underlight.hub import operations, places
from underlight.hub.call import Call


class Loved(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.page = Call("en", "page", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), pretend.comfy())

    def do(self, operation, **given):
        answer = operations.run(operation, given, self.page)
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def test_a_heart_is_kept_once_and_taken_back(self):
        self.do("love", kind="style", name="ink.safetensors")
        self.do("love", kind="style", name="film.safetensors")
        self.do("love", kind="style", name="ink.safetensors")
        self.do("love", kind="base", name="moss-turbo")
        self.assertEqual(self.do("list_loved"), {"base": ["moss-turbo"], "style": ["film.safetensors", "ink.safetensors"]})
        self.do("love", kind="style", name="film.safetensors", on=False)
        self.assertEqual(self.do("list_loved")["style"], ["ink.safetensors"])

    def test_a_file_somebody_else_wrote_stops_nothing(self):
        for written in ("[]", '{"base": 3, "style": [1, "ink"]}'):
            places.write(loved._file(self.page), written)
            self.assertEqual(self.do("list_loved")["base"], [])
