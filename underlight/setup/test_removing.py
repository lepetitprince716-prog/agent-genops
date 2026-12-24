import unittest
from unittest import mock

from underlight.hub import operations
from underlight.hub.test_hub import Bench
from underlight.setup import removing


class Removing(Bench):
    def test_everything_is_named_with_its_place_and_size_and_nothing_is_touched(self):
        large = self.call.places.comfy / "models" / "loras" / "a.safetensors"
        large.parent.mkdir(parents=True)
        large.write_bytes(b"x" * 3_000_000)
        with mock.patch.object(removing.places, "PACK", self.call.places.comfy / "custom_nodes" / "it"):
            answer = operations.run("how_to_remove", {}, self.call)
        told = answer["result"]
        self.assertTrue(any("3 MB" in line and str(self.call.places.comfy / "models") in line for line in told["what_lies_where"]), told)
        self.assertIn("custom_nodes", told["how"])
        self.assertIsNone(answer["next"])
        self.assertTrue(large.is_file())

    def test_the_button_is_named_as_the_person_reads_it(self):
        with mock.patch.object(removing.sys, "platform", "win32"), mock.patch.object(removing.settings, "language", return_value="zh-Hans"):
            self.assertIn("撤出来", removing.how_to_remove(self.call).result["how"])

    def test_a_folder_that_takes_long_says_that_there_is_more(self):
        (self.call.places.comfy / "models").mkdir()
        with mock.patch.object(removing, "_SECONDS", -1):
            self.assertTrue(any("> 0" in line for line in removing.how_to_remove(self.call).result["what_lies_where"]))


if __name__ == "__main__":
    unittest.main()
