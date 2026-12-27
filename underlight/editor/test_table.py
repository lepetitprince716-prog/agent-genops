import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
TRY = """
import { app } from './page.js'
import { sheets } from './table.js'

const root = { extra: { underlight: {} } }
const inner = { isRootGraph: false, rootGraph: root, links: new Map([[7, { origin_id: 3 }]]), outputs: [{ type: 'IMAGE', linkIds: [7] }] }
inner.nodes = [{ id: 2, type: 'subgraph', subgraph: { nodes: [] }, graph: inner }, { id: '3', type: 'VAEDecode', graph: inner }]
app.canvas.graph = inner
console.log(JSON.stringify(sheets().map(({ role }) => role)))
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Table(unittest.TestCase):
    def test_inside_a_card_with_a_card_in_it_the_sheet_the_picture_leaves_by_gives(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "table.js").write_text((HERE / "table.js").read_text(encoding="utf-8").replace("/scripts/app.js", "./page.js").replace("/scripts/api.js", "./page.js"), encoding="utf-8")
            Path(folder, "page.js").write_text("export const app = { canvas: {} }, api = {}\nglobalThis.document = { querySelector: () => null }\n", encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(TRY, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
        self.assertEqual(done.stderr, "")
        self.assertEqual(json.loads(done.stdout), ["step", "gives"])


if __name__ == "__main__":
    unittest.main()
