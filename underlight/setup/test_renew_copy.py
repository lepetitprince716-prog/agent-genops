import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from underlight.setup import renew_copy


class Renewing(unittest.TestCase):
    def test_what_changed_is_taken_over_and_what_is_new_there_is_told(self):
        old, new = b"steps = 10\n", b"steps = 12\r\n"
        answers = {"commits/HEAD": json.dumps({"sha": "b" * 40}).encode(), f"git/trees/{'b' * 40}": json.dumps({"tree": [{"path": path} for path in ("node.py", "same.py", "extra.py", "__init__.py", "README.md")]}).encode(),
                   f"{'b' * 40}/node.py": new, f"{'b' * 40}/same.py": old}
        with tempfile.TemporaryDirectory() as home:
            place = Path(home, "fast", "nodes")
            place.mkdir(parents=True)
            for file in ("node.py", "same.py"):
                (place / file).write_bytes(old)
            (place / "source.json").write_text(json.dumps({"repository": "https://github.com/somebody/nodes", "commit": "a" * 40, "files": dict.fromkeys(("node.py", "same.py"), hashlib.sha256(old).hexdigest())}), "utf-8")
            with mock.patch.object(renew_copy, "PACK", Path(home)), mock.patch.object(renew_copy, "fetched", lambda address: answers[address.split("somebody/nodes/")[1]]):
                told = renew_copy.renew("fast/nodes")
            source = json.loads((place / "source.json").read_text("utf-8"))
            self.assertEqual(((place / "node.py").read_bytes(), (place / "same.py").read_bytes()), (b"steps = 12\n", old))
        self.assertEqual((source["commit"], source["files"]["node.py"]), ("b" * 40, hashlib.sha256(b"steps = 12\n").hexdigest()))
        self.assertEqual(told, "fast/nodes is somebody/nodes at bbbbbbb. Changed: node.py. There but not copied: extra.py.")


if __name__ == "__main__":
    unittest.main()
