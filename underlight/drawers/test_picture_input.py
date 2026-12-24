import io
import unittest
from unittest.mock import Mock, call

from underlight.drawers import picture_file


class PictureInput(unittest.TestCase):
    def test_a_short_jpeg_segment_cannot_read_past_itself(self):
        for length in (0, 1):
            with self.subTest(length=length):
                file = Mock(wraps=io.BytesIO(b"\xff\xe1\x00" + bytes([length]) + b"Exif\0\0"))
                picture_file._jpeg(file)
                self.assertNotIn(call(length - 2), file.read.call_args_list)
