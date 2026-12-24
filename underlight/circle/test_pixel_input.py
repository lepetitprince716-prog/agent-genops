import tempfile
import unittest
from pathlib import Path

from PIL import Image

from underlight.circle import pixels


class PixelInput(unittest.TestCase):
    def test_damaged_exif_keeps_the_pixels_at_their_own_depth(self):
        with tempfile.TemporaryDirectory() as folder:
            for kind, shade, most in (("L", 90, 255), ("I;16", 23001, 65535)):
                with self.subTest(kind=kind):
                    path = Path(folder) / "drawing.png"
                    Image.new(kind, (3, 2), shade).save(path, exif=b"Exif\0\0not a TIFF header")
                    picture = pixels.read(path)
                    self.assertEqual((picture.size, picture.values[0, 0, 0], picture.most), ((3, 2), shade, most))
