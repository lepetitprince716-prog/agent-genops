import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from underlight.hub import Trouble
from underlight.workshop import carried


@unittest.skipUnless(importlib.util.find_spec("av"), "PyAV comes with ComfyUI")
class MediaInput(unittest.TestCase):
    def test_pyav_reads_an_open_file(self):
        import av

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "clip.gif"
            Image.new("RGB", (8, 8), "orange").save(path)
            with mock.patch.object(av, "open", wraps=av.open) as opened:
                carried._of_media(path)
            self.assertIsInstance(opened.call_args.args[0], io.BufferedIOBase)

    def test_a_caption_file_is_not_a_clip_even_with_a_clip_name(self):
        import av

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "clip.mp4"
            path.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nA caption\n", encoding="ascii")
            with self.assertRaises(Trouble) as caught:
                carried._of_media(path)
            self.assertIsInstance(caught.exception.__cause__, av.FFmpegError)
