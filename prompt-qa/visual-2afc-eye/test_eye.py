"""Run with python -m unittest -v. Fixtures live only in fresh scratch folders."""
import io
import json
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.request import ProxyHandler, build_opener

import numpy as np
from PIL import Image, PngImagePlugin

from catalog import Catalog, display_copy
from design import wins_matrix
from eye import make_server
from scale import fit
from session import Session, Stale


def fixture(root, count=4):
    folder = root / 'images'
    folder.mkdir()
    for i in range(count):
        info = PngImagePlugin.PngInfo()
        info.add_text('workflow', 'fixture metadata')
        Image.new('RGB', (18 + i, 12), (i * 13, 37, 81)).save(folder / f'{i}.png', pnginfo=info)
    return folder


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='eye-test-'))
        self.folder = fixture(self.root)
        self.cat = Catalog(self.folder)

    def session(self, trials=None):
        session = Session(self.cat, self.root / 'session', trials)
        self.addCleanup(session.close)
        return session

    def test_fit(self):
        scores, cov = fit([[0, 8, 6], [3, 0, 5], [1, 2, 0]])
        self.assertTrue(scores[0] > scores[1] > scores[2])
        self.assertAlmostEqual(scores.sum(), 0.)
        np.testing.assert_allclose(cov.sum(axis=0), 0, atol=1e-10)
        self.assertGreater(np.linalg.eigvalsh(cov)[1], 0)
        # Check the MAP stationary condition independently.
        p = 1 / (1 + np.exp(scores[None, :] - scores[:, None]))
        w = np.array([[0, 8, 6], [3, 0, 5], [1, 2, 0]])
        np.testing.assert_allclose((w - (w + w.T) * p).sum(1), scores / 2.5**2, atol=1e-7)

    def test_metadata_and_pixels(self):
        file = self.folder / 'large.png'
        info = PngImagePlugin.PngInfo()
        info.add_text('prompt', 'discard me')
        exif = Image.Exif()
        exif[270] = 'discard me too'
        source = Image.new('RGBA', (1025, 3), (93, 57, 21, 11))
        source.save(file, pnginfo=info, exif=exif)
        with Image.open(io.BytesIO(display_copy(file))) as img:
            self.assertEqual((img.format, img.info, dict(img.getexif())), ('PNG', {}, {}))
            self.assertEqual((img.size, img.tobytes()), (source.size, source.tobytes()))

    def test_adaptive_coverage(self):
        s = self.session()
        self.assertEqual(s.meta['total'], 6)
        for _ in range(6):
            s.change(s.ticket, 'right')
        self.assertEqual(len({tuple(sorted(r['trial'][1:])) for r in s.rows}), 6)
        self.assertIn('ranking', s.public())

    def test_matched_scenes_and_reference(self):
        for name in ('alpha', 'beta', '_reference'):
            sub = self.root / 'matched' / name
            sub.mkdir(parents=True)
            for i in range(2):
                Image.new('RGB', (8, 5), (i, len(name), 0)).save(sub / f'{i}.png')
        cat = Catalog(self.root / 'matched')
        with closing(Session(cat, self.root / 'paired')) as s:
            self.assertEqual(s.meta['total'], 2)
            self.assertEqual(len(s.public()['images']), 3)
            s.change(s.ticket, 'tie')
            self.assertNotEqual(s.current[0], s.rows[0]['trial'][0])
        Image.new('L', (2, 2)).save(sub / 'extra.png')
        with self.assertRaisesRegex(ValueError, 'identical filenames'):
            Catalog(self.root / 'matched')

    def test_tie_undo_reload(self):
        s = self.session(1)
        first = s.current
        stale = s.ticket
        s.change(stale, 'tie')
        matrix = wins_matrix(4, s.rows)
        _, a, b = first
        self.assertEqual((matrix[a, b], matrix[b, a]), (.5, .5))
        np.testing.assert_array_equal(fit(matrix)[0], np.zeros(4))
        with self.assertRaises(Stale):
            s.change(stale, 'undo')
        s.close()
        reopened = self.session()
        self.assertEqual(json.loads(reopened.path.read_text().splitlines()[1])['choice'], 'tie')
        reopened.change(reopened.ticket, 'undo')
        self.assertEqual(len(reopened.path.read_text().splitlines()), 1)
        reopened.close()
        self.assertEqual(self.session().current, first)

    def test_resume_and_lock(self):
        s = self.session(8)
        with self.assertRaises(OSError):
            self.session()
        s.change(s.ticket, 'left')
        before = s.public()
        s.close()
        after = self.session().public()
        self.assertEqual((after['images'], after['done'], after['total']),
                         (before['images'], 1, 8))

    def test_changed_inputs_rejected(self):
        self.session().close()
        Image.new('L', (2, 3)).save(self.folder / '1.png')
        self.cat = Catalog(self.folder)
        with self.assertRaisesRegex(ValueError, 'catalog or trial budget changed'):
            self.session()

    def test_write_failure_preserves_vote(self):
        s = self.session()
        s.change(s.ticket, 'right')
        before = s.path.read_bytes()
        view = s.public()
        with patch('session.os.replace', side_effect=OSError('storage unavailable')):
            with self.assertRaises(OSError):
                s.change(s.ticket, 'undo')
        self.assertEqual(s.path.read_bytes(), before)
        self.assertEqual(s.public(), view)

    def test_plain_http(self):
        with make_server(self.session(), 0) as server:
            host, port = server.server_address
            self.assertEqual(host, '127.0.0.1')
            self.assertGreater(port, 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with build_opener(ProxyHandler({})).open(f'http://{host}:{port}/trial') as r:
                    self.assertEqual(json.load(r)['done'], 0)
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    unittest.main()
