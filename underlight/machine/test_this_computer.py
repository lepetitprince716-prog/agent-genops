import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.hub.call import Call
from underlight.machine import Unknown, card_gb, comfyui_version, summary
from underlight.machine.this_computer import Computer, computer, model_folders, shown

MODULE = "underlight.machine.this_computer"


class Summary(unittest.TestCase):
    call = Call("en", "page", SimpleNamespace(), None)

    def of(self, card, card_size, memory):
        with mock.patch(f"{MODULE}.computer", lambda: Computer(card, card_size, memory)):
            return summary(self.call), card_gb(self.call)

    def test_one_sentence_whatever_is_known(self):
        self.assertEqual(self.of("RTX 4070", 12, 32), ("RTX 4070 with 12 GB, and 32 GB of memory.", 12))
        self.assertEqual(self.of("", None, 32), ("32 GB of memory. The graphics card could not be read.", 0))
        self.assertEqual(self.of("", None, None), ("This computer could not be read.", 0))

    def test_another_computer_is_pretended_only_while_developing(self):
        pretended = {"UNDERLIGHT_PRETEND": json.dumps({"card_gb": 3, "memory_gb": 4, "model_folders": []})}
        with mock.patch.dict(os.environ, {**pretended, "UNDERLIGHT_DEV": "1"}):
            self.assertEqual((computer().card_gb, model_folders()), (3, []))
        with mock.patch.dict(os.environ, pretended), mock.patch(f"{MODULE}._once", lambda *a, **k: "read"):
            os.environ.pop("UNDERLIGHT_DEV", None)
            self.assertEqual(computer(), "read")

    def test_a_folder_that_is_shown_names_nobody(self):
        self.assertNotIn(Path.home().name.lower(), shown(Path.home() / "models").lower())

    def test_a_folder_without_comfyui_has_no_version(self):
        self.assertIsInstance(comfyui_version(Path("no such folder")), Unknown)


if __name__ == "__main__":
    unittest.main()
