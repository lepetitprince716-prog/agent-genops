import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.hub.call import Call
from underlight.machine import Graphics, Unknown, card_gb, comfyui_version, summary
from underlight.machine.host import Adapter
from underlight.machine.known import Known
from underlight.machine.this_computer import Computer, _read, computer, model_folders, shown

MODULE = "underlight.machine.this_computer"


class Summary(unittest.TestCase):
    call = Call("en", "page", SimpleNamespace(), None)

    def of(self, card, card_size, memory):
        with mock.patch(f"{MODULE}.computer", lambda: Computer(card, card_size, memory)):
            return summary(self.call), card_gb(self.call)

    def test_one_sentence_whatever_is_known(self):
        self.assertEqual(self.of("RTX 4070", 12, 32), ("RTX 4070 with 12 GB, and 32 GB of memory.", 12))
        self.assertEqual(self.of("", None, 32), ("32 GB of memory. The graphics card could not be read.", 0))
        self.assertEqual(self.of("", 0, 16), ("16 GB of memory, and no graphics card with memory of its own.", 0))
        self.assertEqual(self.of("", None, None), ("This computer could not be read.", 0))

    def test_no_card_is_not_the_same_as_a_card_that_would_not_say(self):
        host = SimpleNamespace(memory=lambda: SimpleNamespace(ram_total=16 * 1024**3))
        for seen, size in ((Graphics((), ()), 0), (Graphics((), ("the list could not be read",)), None), (Unknown("no answer"), None)):
            with mock.patch(f"{MODULE}.this_host", lambda: host), mock.patch(f"{MODULE}.graphics", lambda host: seen):
                self.assertEqual(_read(), Computer("", size, 16))

    def test_a_card_that_would_not_say_is_not_hidden_by_the_processors_own_graphics(self):
        for own in (Adapter(0x8086, 0x46A6, "Intel(R) Iris(R) Xe Graphics", 128, "31.0.101.4502"), Adapter(0x1002, 0x1681, "AMD Radeon(TM) Graphics", 2048, "31.0.21912.14")):
            cards = [own, Adapter(0x10DE, 0x28E0, "NVIDIA GeForce RTX 4060 Laptop GPU", None, None)]
            host = SimpleNamespace(adapters=lambda: cards, nvidia_smi=lambda: None, platform="win32", memory=lambda: SimpleNamespace(ram_total=16 * 1024**3))
            with self.subTest(own.name), mock.patch(f"{MODULE}.this_host", lambda: host):
                self.assertEqual(_read(), Computer("", None, 16))
                cards.pop()
                self.assertEqual(_read(), Computer(own.name, own.vram_mb // 1024, 16))

    def test_another_computer_is_pretended_only_while_developing(self):
        pretended = {"UNDERLIGHT_PRETEND": json.dumps({"card_gb": 3, "memory_gb": 4, "model_folders": []})}
        with mock.patch.dict(os.environ, {**pretended, "UNDERLIGHT_DEV": "1"}):
            self.assertEqual((computer().card_gb, model_folders()), (3, []))
        with mock.patch.dict(os.environ, pretended), mock.patch(f"{MODULE}._once", lambda *a, **k: "read"):
            os.environ.pop("UNDERLIGHT_DEV", None)
            os.environ.pop("UNDERLIGHT_TESTS", None)
            self.assertEqual(computer(), "read")

    def test_a_folder_that_is_shown_names_nobody(self):
        self.assertNotIn(Path.home().name.lower(), shown(Path.home() / "models").lower())

    def test_a_folder_without_comfyui_has_no_version(self):
        self.assertIsInstance(comfyui_version(Path("no such folder")), Unknown)


class WhatIsKnown(unittest.TestCase):
    def test_only_the_first_look_is_waited_for_and_a_later_one_goes_on_beside_what_is_known(self):
        goes_on, looks = threading.Event(), []

        def look():
            looks.append(len(looks) + 1)
            if len(looks) == 2:
                goes_on.wait(20)
            return len(looks)

        known = Known(look, 0)
        self.assertEqual([known(), known(), known()], [1, 1, 1])
        goes_on.set()
        self.assertTrue(known._looking.acquire(timeout=20), "the look on the side has ended")
        self.assertEqual((known(), looks), (2, [1, 2]))

    def test_what_is_forgotten_is_looked_at_anew_and_a_failed_look_is_not_kept(self):
        answers = iter([OSError("not now"), 1, 2])

        def look():
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return answer

        known = Known(look, 600)
        self.assertRaises(OSError, known)
        self.assertEqual([known(), known()], [1, 1])
        known.forget()
        self.assertEqual(known(), 2)


class Alone(unittest.TestCase):
    def test_this_folder_reads_the_computer_without_the_pack_and_without_a_package(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(Path(__file__).parent, Path(folder) / "machine", ignore=shutil.ignore_patterns("test_*", "__pycache__"))
            asks = "import sys; sys.path.insert(0, sys.argv[1]); import machine; print(machine.computer())"
            done = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", asks, folder], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Computer(", done.stdout)


if __name__ == "__main__":
    unittest.main()
