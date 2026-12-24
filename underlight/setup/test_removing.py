import sys
import unittest
from pathlib import Path
from unittest import mock

from underlight.hub import operations, saving, texts
from underlight.hub.test_hub import Bench
from underlight.setup import removing


class Removing(Bench):
    def setUp(self):
        super().setUp()
        self.pack = self.call.places.comfy / "custom_nodes" / "it"
        self.during(mock.patch.object(removing.places, "PACK", self.pack))
        self.shown = mock.Mock(return_value=True)
        self.during(mock.patch.object(saving, "show_marked", self.shown))
        self.models = self.call.places.comfy / "models"
        for folder in (self.pack, self.models / "loras"):
            folder.mkdir(parents=True)

    def ask(self, **given):
        return operations.run("how_to_remove", given, self.call)

    def test_everything_is_named_with_its_place_and_size_and_nothing_is_touched(self):
        large = self.models / "loras" / "a.safetensors"
        large.write_bytes(b"x" * 3_000_000)
        answer = self.ask()
        told = answer["result"]
        self.assertTrue(any("3 MB" in line and str(self.models) in line for line in told["what_lies_where"]), told)
        self.assertTrue(told["what_lies_where"][-1].startswith("itself: ") and str(self.pack) in told["what_lies_where"][-1], "an AI that begins with it has no tools left for the others")
        self.assertIsNone(answer["next"])
        self.assertTrue(large.is_file())
        self.shown.assert_not_called()

    def test_the_folder_that_is_named_is_the_one_that_is_marked(self):
        for name, folder in {"models": self.models, "itself": self.pack}.items():
            answer = self.ask(show=name)["result"]
            self.shown.assert_called_with(folder)
            self.assertTrue(answer["opened"])
            self.assertIn(f"“{folder.name}”", answer["tell_the_person"])
            self.assertTrue(folder.is_dir())
        self.shown.return_value = False
        answer = self.ask(show="itself")["result"]
        self.assertEqual((answer["opened"], str(self.pack) in answer["itself"]), (False, True))
        self.assertIn("No window", answer["tell_the_person"])

    def test_what_is_not_there_or_is_none_of_them_opens_nothing(self):
        for wrong in ("pictures", "ComfyUI", str(self.models)):
            self.assertEqual(self.ask(show=wrong)["trouble"]["code"], "not_a_choice", wrong)
        self.shown.assert_not_called()

    def test_the_button_is_named_as_the_person_reads_it(self):
        with mock.patch.object(removing.sys, "platform", "win32"), mock.patch.object(removing.settings, "language", return_value="zh-Hans"):
            self.assertIn("撤出来", removing.how_to_remove(self.call).result["how"])

    def test_a_folder_that_takes_long_says_that_there_is_more(self):
        with mock.patch.object(removing, "_SECONDS", -1):
            self.assertTrue(any("> 0" in line for line in removing.how_to_remove(self.call).result["what_lies_where"]))


class Closing(unittest.TestCase):
    def test_whoever_sees_no_window_restarts_the_computer_and_ends_no_program(self):
        for code in ("trouble.not_started_by_us", "trouble.restart_first", "trouble.restart_by_hand"):
            self.assertIn("restart the computer", texts.load("en")[code].lower())
        for text in ("setup.ask_to_close", "trouble.restart_by_hand"):
            self.assertIn("the task manager", texts.load("en")[text])


class Window(Bench):
    def test_a_computer_without_a_screen_says_so(self):
        with mock.patch.object(saving.sys, "platform", "linux"), mock.patch.dict(saving.os.environ), mock.patch.object(saving.subprocess, "Popen") as begun:
            for name in ("DISPLAY", "WAYLAND_DISPLAY"):
                saving.os.environ.pop(name, None)
            self.assertFalse(saving.show_marked(Path("/there")))
            begun.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "Explorer is a Windows program")
    def test_explorer_is_handed_the_whole_name(self):
        folder = self.call.places.comfy / "Grüße an alle, 2" / "under light"
        folder.mkdir(parents=True)
        with mock.patch.object(saving.subprocess, "Popen") as begun:
            if saving.show_marked(folder):
                begun.assert_called_once_with(f'explorer /select,"{folder}"')


if __name__ == "__main__":
    unittest.main()
