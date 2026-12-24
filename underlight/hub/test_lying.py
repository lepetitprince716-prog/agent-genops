import os
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.hub import lying
from underlight.hub.test_hub import Bench
from underlight.hub.troubles import Trouble


class Lying(Bench):
    def setUp(self):
        super().setUp()
        self.home = self.call.places.comfy / "home"
        self.call = replace(self.call, comfy=mock.Mock(url="http://127.0.0.1:1"))
        for name in ("Pictures", "Desktop", "Downloads", "Documents"):
            (self.home / name).mkdir(parents=True)
        self.during(mock.patch.object(lying, "known_folder", lambda name: self.home / name))
        self.during(mock.patch.object(lying, "pictures_folder", lambda: self.home / "Pictures"))
        self.during(mock.patch.object(lying.Path, "home", lambda: self.home))

    def lay(self, name, at=100):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
        os.utime(path, (at, at))
        return path.resolve()

    def find(self, given, **how):
        path, told = lying.find(self.call, given, "bring_picture", "file", **how)
        return path.resolve(), told

    def refused(self, given, **how):
        with self.assertRaises(Trouble) as caught:
            lying.find(self.call, given, "bring_picture", "file", **how)
        return caught.exception

    def test_a_name_is_enough_however_it_is_written_and_a_guessed_path_too(self):
        fox = self.lay("Downloads/new/Fox_Sketch.png")
        self.lay("Downloads/fox sketch.txt")
        for said in ("Fox_Sketch.png", "fox sketch", "fox-sketch.PNG", "sketch fox", "/root/Downloads/new/Fox_Sketch.png", "D:\\somewhere\\Desktop\\fox sketch.png", '"fox sketch.png"'):
            path, told = self.find(said)
            self.assertEqual(path, fox, said)
            self.assertIn(str(Path("new") / "Fox_Sketch.png"), told["taken"])
        self.assertEqual(self.find(str(fox)), (fox, {}), "nobody needs to hear of the path they gave")

    def test_the_name_as_it_was_said_counts_more_than_one_like_it(self):
        fox = self.lay("Pictures/fox.png")
        self.lay("Pictures/red fox.png")
        self.assertEqual(self.find("fox")[0], fox)

    def test_several_are_named_with_the_newest_first(self):
        old, new = self.lay("Pictures/fox.png", 100), self.lay("OneDrive - Home/Desktop/fox.jpg", 200)
        trouble = self.refused("fox")
        self.assertEqual((trouble.code, trouble.facts["count"]), ("several_lie_there", 2))
        self.assertEqual(Path(trouble.repairs[0].given["file"]).resolve(), new)
        self.assertLess(trouble.facts["files"].index("fox.jpg"), trouble.facts["files"].index("fox.png"))
        self.assertEqual(self.find("Pictures/fox")[0], old, "the folder that was named with it decides")

    def test_a_folder_says_what_is_in_it_and_is_itself_what_a_training_wants(self):
        self.lay("Pictures/my forty pictures/1.png", 100), self.lay("Pictures/my forty pictures/2.png", 200)
        trouble = self.refused("my forty pictures")
        self.assertEqual((trouble.code, trouble.facts["count"], "2.png" in str(trouble.told("en"))), ("is_a_folder", 2, False))
        self.assertEqual([repair.do for repair in trouble.repairs], ["open_desk"], "a file nobody named is not offered, or it is the one that is taken")
        self.assertEqual(self.find("my-forty-pictures", folder=True)[0], (self.home / "Pictures" / "my forty pictures").resolve())

    def test_nothing_of_that_name_asks_for_the_file_itself_and_offers_no_guess(self):
        self.lay("Pictures/.hidden/fox.png")
        trouble = self.refused("/root/fox.png")
        self.assertEqual((trouble.code, trouble.repairs), ("lies_nowhere", ()))
        self.assertIn("http://127.0.0.1:1/underlight/", trouble.told("en")["say"])

    def test_a_folder_that_belongs_to_somebody_else_is_no_mistake_of_ours(self):
        with mock.patch.object(lying.Path, "is_file", side_effect=PermissionError), mock.patch.object(lying.Path, "is_dir", side_effect=PermissionError):
            self.assertEqual(self.refused("/root/fox.png").code, "lies_nowhere")
