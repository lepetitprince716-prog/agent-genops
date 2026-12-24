import tempfile
import unittest
from pathlib import Path

from PIL import Image

from underlight.hub import pictures


class PictureInput(unittest.TestCase):
    def test_damaged_exif_does_not_hide_the_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "drawing.png"
            Image.new("RGB", (3, 2), (35, 90, 140)).save(path, exif=b"Exif\0\0not a TIFF header")
            picture = pictures._opened(path)
            self.assertEqual((picture.size, picture.getpixel((0, 0))), ((3, 2), (35, 90, 140)))

    def test_float_grey_has_black_middle_grey_and_white(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "drawing.tiff"
            picture = Image.new("F", (3, 1))
            for x, shade in enumerate((0.0, 0.5, 1.0)):
                picture.putpixel((x, 0), shade)
            picture.save(path)
            shown = pictures._opened(path)
            self.assertEqual([shown.getpixel((x, 0))[0] for x in range(3)], [0, 128, 255])
