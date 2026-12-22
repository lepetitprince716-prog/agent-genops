import hashlib
import json
import unittest
from pathlib import Path

ACCEL = Path(__file__).with_name("accel")


class Copy(unittest.TestCase):
    def test_the_copy_is_the_named_commit(self):
        source = json.loads((ACCEL / "source.json").read_text("utf-8"))
        here = {path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for path in ACCEL.glob("*.py") if path.name != "__init__.py"}
        self.assertEqual(here, source["files"])


if __name__ == "__main__":
    unittest.main()
