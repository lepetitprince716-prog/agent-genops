"""A gzip file of very many members is inflated in time linear in its size.

The caller that can pass one is ``--nodedefs`` with a gzip file: ``read_source`` hands the
bytes to ``_parse_json``, which inflates every member.
"""

import gzip
import io
import json
import random
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cwc.tests import support  # noqa: F401  (puts cwc on sys.path)

from cwc.cli import main
from cwc.nodedefs import registry
from cwc.report import ExitCode

SLOW = 8.0  # of the processor: a second or two with the linear scan, 5 to 20 with a copy of the rest of the file per member, so the bytes are counted as well


class Inflater:
    def __init__(self, inner, handed: list[int]) -> None:
        self.inner, self.handed = inner, handed

    def decompress(self, data, most: int) -> bytes:
        self.handed[0] += len(data)
        return self.inner.decompress(data, most)

    eof = property(lambda self: self.inner.eof)
    unused_data = property(lambda self: self.inner.unused_data)


class ManyMembersTest(unittest.TestCase):
    """An inflater copies what it does not use, so the bytes it is handed tell the work on every computer."""

    def setUp(self):
        self.handed, really = [0], registry.zlib.decompressobj
        patch = mock.patch.object(registry.zlib, "decompressobj", lambda *given: Inflater(really(*given), self.handed))
        patch.start()
        self.addCleanup(patch.stop)

    def assert_little_handed(self, members: int) -> None:
        self.assertGreater(self.handed[0], 0)
        self.assertLessEqual(self.handed[0], members * 1024)

    def test_hundreds_of_thousands_of_empty_members(self):
        blob = gzip.compress(b"") * 200000  # 4 MB
        start = time.process_time()
        self.assertEqual(registry._gunzip(blob, "test"), b"")
        self.assertLess(time.process_time() - start, SLOW)
        self.assert_little_handed(200000)

    def test_the_cli_reports_an_empty_document_as_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "many.json.gz"
            path.write_bytes(gzip.compress(b"") * 200000)
            start = time.process_time()
            err = io.StringIO()
            code = main(["node", "KSampler", "--nodedefs", str(path)], io.StringIO(), err)
            elapsed = time.process_time() - start
        self.assertEqual(code, ExitCode.NODEDEFS_MISSING)
        self.assertIn("not valid JSON", err.getvalue())
        self.assertLess(elapsed, SLOW)
        self.assert_little_handed(200000)

    def test_padding_between_many_members_costs_nothing_either(self):
        blob = (gzip.compress(b"") + b"\0" * 1000) * 20000
        start = time.process_time()
        self.assertEqual(registry._gunzip(blob, "test"), b"")
        self.assertLess(time.process_time() - start, SLOW)
        self.assert_little_handed(20000)


class SameBytesTest(unittest.TestCase):
    def test_generated_member_sequences_inflate_to_their_payloads(self):
        rng = random.Random(20261119)
        for _ in range(400):
            payloads = [
                bytes(rng.choices(b"abc{}\n", k=rng.choice([0, 1, 5, 700, 5000, 70000]))) for _ in range(rng.randrange(1, 6))
            ]
            blob = b"".join(
                gzip.compress(p, compresslevel=rng.choice([1, 9])) + b"\0" * rng.choice([0, 0, 1, 7, 600]) for p in payloads
            )
            self.assertEqual(registry._gunzip(blob, "test"), b"".join(payloads))

    def test_a_document_in_many_small_members_still_parses(self):
        doc = json.dumps({"T": {"input": {"required": {}}, "output": []}}).encode()
        blob = b"".join(gzip.compress(doc[i : i + 3]) for i in range(0, len(doc), 3))
        self.assertEqual(json.loads(registry._gunzip(blob, "test")), json.loads(doc))


if __name__ == "__main__":
    unittest.main()
