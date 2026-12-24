import tempfile
import unittest
from pathlib import Path
from unittest import mock

from underlight.cards import first_part
from underlight.hub.call import Call
from underlight.hub.places import Places


class Looking(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.waiting, comfy = [], mock.Mock()
        comfy.get.side_effect = lambda path, *_: {"queue_running": [], "queue_pending": [[0, prompt] for prompt in self.waiting]} if path == "/queue" else {}
        comfy.post.side_effect = lambda path, body, **_: self.waiting.append(body["prompt_id"])
        self.call, self.kept = Call("en", "page", Places(*[Path(folder.name)] * 5, {}), comfy), Path(folder.name) / "found.json"
        for patch in (mock.patch.object(first_part, "missing", return_value=[]), mock.patch.object(first_part, "as_comfy_names", side_effect=lambda _call, _model, graph: graph)):
            patch.start()
            self.addCleanup(patch.stop)

    def look(self):
        return first_part.ready(self.call, "text_to_picture", ["save"], {}, self.kept, 0, AssertionError)

    def test_a_look_that_somebody_took_out_of_the_queue_is_asked_for_again(self):
        self.assertEqual([self.look(), self.look()], [False, False])
        (first,) = self.waiting
        self.waiting.clear()
        self.assertEqual([self.look(), self.look()], [False, False])
        self.assertEqual(len(self.waiting), 1)
        self.assertNotIn(first, self.waiting)
        self.kept.touch()
        self.assertTrue(self.look())


if __name__ == "__main__":
    unittest.main()
