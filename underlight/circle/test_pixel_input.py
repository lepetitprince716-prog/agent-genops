import importlib.util
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from underlight.circle import pixels


class PixelInput(unittest.TestCase):
    def test_damaged_exif_keeps_the_pixels(self):
        self.kept("L", 90, 255)

    @unittest.skipUnless(importlib.util.find_spec("av"), "PyAV reads 16 bits, and ComfyUI brings it")
    def test_damaged_exif_keeps_sixteen_bits(self):
        self.kept("I;16", 23001, 65535)

    def kept(self, kind: str, shade: int, most: int) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "drawing.png"
            Image.new(kind, (3, 2), shade).save(path, exif=b"Exif\0\0not a TIFF header")
            picture = pixels.read(path)
            self.assertEqual((picture.size, picture.values[0, 0, 0], picture.most), ((3, 2), shade, most))
