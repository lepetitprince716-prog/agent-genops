import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.hub import Trouble, operations, saving, texts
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


class Whole(Bench):
    def setUp(self):
        super().setUp()
        whole = self.call.places.comfy / "Grüße, all of it"
        self.code = whole / "ComfyUI_windows_portable" / "ComfyUI"
        for name in ("comfy", "custom_nodes/underlight-sketchiii", "custom_nodes/example", "models/loras", "user/underlight", "input/underlight", "input/3d", "output/video"):
            (self.code / name).mkdir(parents=True)
        for name in ("main.py", "nodes.py", "execution.py", "folder_paths.py", "output/video/a.mp4", "output/_output_images_will_be_put_here", "models/loras/put_loras_here", "input/example.png"):
            (self.code / name).write_text("")
        (self.code.parent / "run_nvidia_gpu.bat").write_text("")
        (whole / "_setup").mkdir()
        (whole / "_setup" / "install.log").write_text("")
        self.whole, self.call = whole, replace(self.call, places=replace(self.call.places, comfy=self.code, output=self.code / "output", user=self.code / "user"))
        self.during(mock.patch.object(removing.sys, "platform", "win32"))
        self.during(mock.patch.object(removing.settings, "language", return_value="en"))
        (self.code / "custom_nodes" / "example").rename(self.code / "custom_nodes" / "underlight-sketchiii.2026-01-02.disabled")

    def goes(self):
        return removing.what_goes(self.call, str(self.whole)).result

    def test_a_folder_the_installer_made_goes_as_one_and_the_line_for_it_stands_last(self):
        answer = removing.how_to_remove(self.call)
        self.assertIn(str(self.whole), answer.result["all_of_it"])
        self.assertEqual(("how_to_remove", {"show": "everything"}), (answer.next.do, answer.next.given))
        self.assertIn("gone for good", answer.next.say)
        with mock.patch.object(removing.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=b"Tell them.\r\n")) as run:
            self.assertEqual({"asked": True, "tell_the_person": "Tell them."}, removing.how_to_remove(self.call, "everything").result)
        words = run.call_args.args[0]
        self.assertEqual(str(self.whole), words[words.index("-RemoveAll") + 1])
        self.assertTrue(Path(words[words.index("-File") + 1]).is_file())
        told = self.goes()
        self.assertEqual(([str(self.whole)], [], 1, 0), (told["goes"], told["stays"], told["pictures"], told["trainings"]))

    def test_trainings_go_with_it_and_are_counted_and_a_style_that_was_kept_stays(self):
        begun, kept = self.code / "user" / "underlight" / "training" / "abcd" / "job.json", self.code / "models" / "loras" / "underlight" / "Ink.safetensors"
        for path in (begun, kept):
            path.parent.mkdir(parents=True)
            path.write_text("{}")
        told = self.goes()
        self.assertEqual((1, [str(kept.relative_to(self.whole))]), (told["trainings"], told["stays"]))
        self.assertTrue(any(begun.is_relative_to(path) for path in told["goes"]))

    def test_what_somebody_else_laid_into_it_stays_and_is_named(self):
        theirs = [self.whole / "my taxes.txt", self.code / "models" / "loras" / "mine.safetensors", self.code / "custom_nodes" / "another.py", self.code / "input" / "cat.png", self.code / "user" / "default" / "workflows" / "w.json"]
        for path in theirs:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")
        told = self.goes()
        self.assertEqual({str(path.relative_to(self.whole)) for path in theirs}, set(told["stays"]))
        gone = [Path(path) for path in told["goes"]]
        self.assertFalse([(path, one) for path in theirs for one in gone if path.is_relative_to(one) or one.is_relative_to(path)])
        self.assertIn(self.code / "main.py", gone)
        self.assertIn(self.code / "output", gone)

    def test_a_note_beside_a_model_stays_and_what_a_download_left_goes(self):
        folder, name = self.code / "models" / "loras", next(iter(removing.catalogue()["files"].values()))["name"]
        folder.mkdir(parents=True, exist_ok=True)
        for ending in ("", ".part", ".copy", ".damaged", "-2.damaged1", ".notes.txt", ".bak"):
            (folder / f"{name}{ending}").write_text("")
        self.assertEqual({Path(path).name for path in self.goes()["stays"]}, {f"{name}.notes.txt", f"{name}.bak"})

    def test_the_pictures_are_copied_and_no_folder_of_the_person_is_mixed_with_them(self):
        home = self.call.places.input / "Pictures"
        (home / "Underlight").mkdir(parents=True)
        with mock.patch.object(saving, "pictures_folder", return_value=home):
            to = Path(removing.save_the_pictures(self.call, str(self.whole)).result["to"])
            self.assertEqual((home / "Underlight 2", ["a.mp4"]), (to, [path.name for path in to.rglob("*") if path.is_file()]))
            with mock.patch.object(removing.shutil, "disk_usage", return_value=mock.Mock(free=0)), self.assertRaises(Trouble):
                removing.save_the_pictures(self.call, str(self.whole))

    def test_a_comfyui_that_was_there_before_is_not_for_an_ai_to_decide(self):
        (self.whole / "_setup" / "install.log").unlink()
        answer = removing.how_to_remove(self.call)
        self.assertIsNone(answer.next)
        self.assertNotIn("all_of_it", answer.result)
        self.assertIn("not for you to decide", answer.result["tell_the_person"])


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
