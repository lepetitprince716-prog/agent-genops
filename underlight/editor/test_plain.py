import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
TRY = """
const [parts, nodes, colours] = JSON.parse(process.argv[2])
globalThis.window = { LiteGraph: { vueNodesMode: true } }
globalThis.document = {
  head: { append() {} }, createElement: () => ({}),
  querySelector: wanted => { const part = /data-part=([\\w-]+)/.exec(wanted)?.[1]; return nodes && (!part || parts.includes(part)) ? { offsetWidth: 200 } : null },
}
class Canvas { static link_type_colors = {}; default_connection_color_byType = colours ? {} : undefined }
globalThis.app = { canvas: new Canvas(), graph: { nodes: Array(nodes) }, extensionManager: { colorPalette: { loadColorPalette() {} } }, registerExtension(it) { globalThis.extension = it } }
const { canWear } = await import('./plain.js')
let again = 0
const answer = await canWear(true, () => again++)
extension.nodeCreated()
await new Promise(done => setTimeout(done, 20))
console.log(answer, again)
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Plain(unittest.TestCase):
    def answer(self, *page):
        import json

        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "plain.js").write_text((HERE / "plain.js").read_text(encoding="utf-8").replace("import { app } from '/scripts/app.js'", ""), encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(TRY, encoding="utf-8")
            done = subprocess.run(["node", "try.js", json.dumps(page)], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        return done.stdout.strip()

    def test_a_page_with_every_part_wears_the_look(self):
        self.assertEqual(self.answer(["node-frame", "node-title"], 1, True), "true 0")

    def test_a_page_that_lacks_a_part_stays_plain(self):
        self.assertEqual(self.answer(["node-title"], 1, True), "false 0")
        self.assertEqual(self.answer([], 1, True), "false 0")

    def test_a_canvas_without_colours_stays_plain(self):
        self.assertEqual(self.answer(["node-frame", "node-title"], 1, False), "false 0")

    def test_an_empty_table_is_asked_again_when_a_node_comes(self):
        self.assertEqual(self.answer([], 0, True), "true 1")


if __name__ == "__main__":
    unittest.main()
