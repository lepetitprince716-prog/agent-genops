"""Plain HTTP, real headless browser. No screenshots or binary fixtures in the project."""
import json
import os
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

from test_eye import fixture

# Observe transitions in the renderer, not Playwright polling or Python wall time.
PROBE = """
window.samples = [];
let start = null;
addEventListener('keydown', e => {
  if (document.body.dataset.state === 'ready' && ['a','b','t'].includes(e.key))
    start = performance.now();
}, true);
new MutationObserver(() => {
  const phase = document.body?.dataset.state;
  if (!['ready','done'].includes(phase)) return;
  if (start !== null) {
    samples.push(performance.now() - start);
    start = null;
  }
  if (phase === 'ready' && window.burst) {
    window.sent++;
    window.dispatchEvent(new KeyboardEvent('keydown', {key:'a'}));
  }
}).observe(document, {subtree:true, attributes:true, attributeFilter:['data-state']});
"""


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = cls.pw.chromium.launch(channel=os.getenv('EYE_BROWSER_CHANNEL') or None,
                                             args=['--disable-gpu', '--no-proxy-server'])
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='eye-browser-'))
        folder = fixture(self.root)
        self.out = self.root / 'session'
        cmd = [sys.executable, '-B', str(Path(__file__).with_name('eye.py')), str(folder),
               '--trials', '40', '--out', str(self.out), '--port', '0']
        child = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait, 10)
        self.addCleanup(child.terminate)
        self.url = child.stdout.readline().strip()
        self.assertRegex(self.url, r'^http://127\.0\.0\.1:\d+$')
        self.ctx = self.browser.new_context(viewport={'width': 1920, 'height': 1080},
                                            device_scale_factor=1)
        self.addCleanup(self.ctx.close)
        self.ctx.add_init_script(PROBE)
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(4000)
        self.errors = []
        self.page.on('pageerror', lambda err: self.errors.append(str(err)))
        self.assertTrue(self.page.goto(self.url).ok)
        self.phase(0)

    def phase(self, done):
        self.page.wait_for_function("""n => document.querySelector('progress').value === n &&
            document.body.dataset.state === (n === 40 ? 'done' : 'ready')""", arg=done)

    def rows(self):
        return [json.loads(s) for s in (self.out / 'votes.jsonl').read_text().splitlines()[1:]]

    def latency(self, label):
        samples = self.page.evaluate('samples')
        self.assertEqual(len(samples), 40)
        median, peak = statistics.median(samples), max(samples)
        p95 = sorted(samples)[37]
        print(f'{label} | {self.browser.version} | n=40 p50={median:.2f} '
              f'p95={p95:.2f} max={peak:.2f} ms', flush=True)
        self.assertLess(median, 100)
        self.assertLess(peak, 300)
        self.assertFalse(self.errors)

    def test_rapid_keyboard(self):
        keys = ['a', 'b', 't']
        for i in range(40):
            self.page.keyboard.press(keys[i % 3])
            self.phase(i + 1)
        self.assertEqual([r['choice'] for r in self.rows()], [['left','right','tie'][i % 3]
                                                               for i in range(40)])
        self.latency('physical key protocol')
        self.page.keyboard.press('Backspace')
        self.phase(39)
        self.assertEqual(len(self.rows()), 39)

    def test_ready_observer_burst(self):
        # No driver round trip: dispatch at the first microtask that observes ready.
        self.page.evaluate("""() => {
          window.burst = true; window.sent = 1;
          window.dispatchEvent(new KeyboardEvent('keydown', {key:'a'}));
        }""")
        self.phase(40)
        self.assertEqual(self.page.evaluate('window.sent'), 40)
        self.assertEqual([r['choice'] for r in self.rows()], ['left'] * 40)
        self.latency('ready observer')

    def test_inspect_undo_tie_reload(self):
        images = self.page.locator('main img')
        sources = lambda: images.evaluate_all('(imgs) => imgs.map(i => i.src)')
        first = sources()
        self.page.keyboard.press('z')
        self.assertTrue(images.first.evaluate('i => i.clientWidth === i.naturalWidth'))
        images.first.click()
        self.assertFalse(self.page.locator('main').evaluate("e => e.classList.contains('inspect')"))
        self.page.keyboard.press('Space')
        self.phase(1)
        second = sources()
        self.page.reload()
        self.phase(1)
        self.assertEqual(sources(), second)
        self.assertEqual([r['choice'] for r in self.rows()], ['tie'])
        self.page.keyboard.press('u')
        self.phase(0)
        self.assertEqual(sources(), first)
        self.page.reload()
        self.phase(0)
        self.assertEqual(self.rows(), [])
        self.assertFalse(self.errors)


if __name__ == '__main__':
    unittest.main(verbosity=2)
