import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
TRY = """
import { boxes, expect, keptOf, remember } from './places.js'
import assert from 'node:assert/strict'

const node = (id, ...box) => ({ id, pos: box.slice(0, 2), size: box.slice(2), flags: {} })
const panel = (...box) => ({ pos: box.slice(0, 2), size: box.slice(2) })
const slot = (id, ...pos) => ({ id, pos })
const said = places => ({ underlight: { sheet: 'a', ...(places ? { places } : {}) } })

/** A graph as ComfyUI has it, with one opened sheet in it, and what it writes. */
function build(file, places) {
  const inner = { id: 'inner', nodes: [node(11, 0, 0, 300, 200)], inputNode: panel(-400.5, 20, 260, 60), outputNode: panel(900, 20, 140, 60), inputs: [slot('p', -150.25, 80)], outputs: [slot('q', 910, 80)] }
  const graph = { nodes: file.map(box => node(...box)), subgraphs: new Map([['inner', inner]]), extra: said(places) }
  graph.write = () => {
    const nodes = level => level.nodes.map(({ id, pos, size }) => ({ id, pos: [...pos], size: [...size] })), bounding = ({ pos, size }) => ({ bounding: [...pos, ...size] })
    const data = { nodes: nodes(graph), extra: structuredClone(graph.extra), definitions: { subgraphs: [{ id: 'inner', nodes: nodes(inner), inputNode: bounding(inner.inputNode), outputNode: bounding(inner.outputNode), inputs: structuredClone(inner.inputs), outputs: structuredClone(inner.outputs) }] } }
    graph.onSerialize(data)
    return data
  }
  expect(graph)
  graph.onConfigure({ ...graph.write(), nodes: file.map(([id, ...box]) => ({ id, pos: box.slice(0, 2), size: box.slice(2) })) })
  return { graph, inner }
}
const lay = (graph, beside, ...moves) => {
  const its = keptOf(graph)
  moves.forEach(([left, top, wide, high], index) => Object.assign(graph.nodes[index], { pos: [left, top], size: [wide, high] }))
  Object.assign(its, { beside, put: boxes(graph) })
}
const places = data => data.nodes.map(({ pos, size }) => [...pos, ...size])
const FILE = [[1, 0, 0, 440, 480], [2, 496, 0, 955, 760]], WAS = FILE.map(box => box.slice(1))

{
  const { graph, inner } = build(FILE)
  graph.nodes[1].size = [955, 106]
  remember(graph)
  const first = graph.write()
  for (const beside of [false, true, false]) {
    lay(graph, beside, [0, 52, 560, 300], [616, 52, 900, 700])
    assert.deepEqual(places(graph.write()), WAS, 'our places got into the file')
  }
  lay(inner, true, [0, 300, 354, 180])
  inner.inputNode.pos = [0, 22]
  inner.inputs[0].pos = [240, 83]
  keptOf(inner).put = boxes(inner)
  assert.deepEqual(graph.write().definitions.subgraphs[0].inputs[0].pos, [-150.25, 80])
  assert.deepEqual({ ...graph.write(), nodes: 0 }, { ...first, nodes: 0 }, 'a look inside changed the file')
}
{
  const { graph } = build(FILE)
  remember(graph)
  lay(graph, true, [0, 52, 728, 300], [0, 400, 728, 500])
  graph.nodes[1].pos = [40, 430]
  const data = graph.write()
  assert.deepEqual(places(data), WAS, 'moved beside a chat, and the wide places changed')
  assert.deepEqual(data.extra.underlight.places.pane[2], [40, 430, 728, 500])
  const again = build(FILE, data.extra.underlight.places).graph
  remember(again)
  assert.deepEqual(keptOf(again).own.pane.get('2'), [40, 430, 728, 500])
  assert.deepEqual(again.write().extra, data.extra)
}
{
  const { graph } = build(FILE)
  remember(graph)
  lay(graph, false, [0, 52, 560, 300], [616, 52, 900, 700])
  graph.nodes[1].size = [900, 704]
  assert.deepEqual(places(graph.write()), WAS, 'ComfyUI made a sheet higher, and that counted as the person')
  graph.nodes[1].pos = [700, 90]
  const data = graph.write()
  assert.deepEqual(places(data), [[0, 52, 560, 300], [700, 90, 900, 704]], 'what the person moved is lost')
  assert.equal(data.extra.underlight.places.wide, true)
}
{
  const { graph, inner } = build(FILE)
  remember(graph)
  lay(inner, false, [0, 0, 300, 140])
  assert.deepEqual(graph.write().definitions.subgraphs[0].nodes[0].size, [300, 200], 'what we laid inside got into the file')
  inner.nodes[0].pos = [40, 10]
  const data = graph.write()
  assert.deepEqual(data.definitions.subgraphs[0].nodes[0].pos, [40, 10])
  const again = build(FILE, data.extra.underlight.places)
  remember(again.graph)
  assert.equal(keptOf(again.inner).own.wide, true, 'a part the person moved would be laid anew')
}
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Places(unittest.TestCase):
    def test_the_file_keeps_its_places_and_what_the_person_moved(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(HERE / "places.js", folder)
            Path(folder, "table.js").write_text("export const markOf = graph => graph?.extra?.underlight", encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "try.js").write_text(TRY, encoding="utf-8")
            done = subprocess.run(["node", "try.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.stderr, "")


if __name__ == "__main__":
    unittest.main()
