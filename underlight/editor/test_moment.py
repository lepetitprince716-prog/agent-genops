import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
CLOCK = HERE.parent / "desk" / "pretended_clock.js"
STAND_INS = {
    "app.js": "export const app = { nodeOutputs: {} }\n",
    "api.js": """
const acts = {}
export const api = {
  addEventListener: (event, act) => { (acts[event] ??= []).push(act) },
  tell: (event, detail) => acts[event].forEach(act => act({ detail })),
  queuePrompt: async () => ({ prompt_id: `run ${++api.asked}` }),
  asked: 0,
  apiURL: address => address,
}
""",
    "hub.js": "export const heard = []\nexport const hear = act => { heard.push(act) }\n",
    "table.js": """
export const graph = { id: 'g', mark: { sheet: 'a', version: 'v1', parts: {} } }
export const stands = []
export const standing = act => { stands.push(act) }
export const front = () => graph
export const markOf = its => its?.mark
""",
}
HEAD = """
import { rest } from './pretended_clock.js'
import { api } from './api.js'
import { graph, stands } from './table.js'
globalThis.document = { documentElement: { dataset: {} } }
const made = [], back = []
URL.createObjectURL = () => (made.push(`blob:${made.length + 1}`), made.at(-1))
URL.revokeObjectURL = address => { back.push(address) }
const { moment } = await import('./moment.js')
stands.forEach(act => act([], 'open'))
const run = () => api.queuePrompt(0, { workflow: { id: graph.id, extra: { underlight: graph.mark } } })
const small = id => api.tell('b_preview_with_metadata', { prompt_id: id, blob: {} })
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Moment(unittest.TestCase):
    """What the editor knows of a run while ComfyUI tells of it."""

    def played(self, scene: str):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            source = (HERE / "moment.js").read_text(encoding="utf-8").replace("'/scripts/", "'./")
            (place / "moment.js").write_text(source, encoding="utf-8")
            for name, script in STAND_INS.items():
                (place / name).write_text(script, encoding="utf-8")
            shutil.copy(CLOCK, place)
            (place / "package.json").write_text('{"type": "module"}')
            (place / "scene.js").write_text(HEAD + scene, encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=place, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def test_every_small_picture_is_given_back_also_when_run_is_pressed_again(self):
        made, back, shown = self.played("""
await run(); api.tell('execution_start', { prompt_id: 'run 1' })
small('run 1'); small('run 1')
await run(); const shown = moment().preview
small('run 1'); api.tell('execution_success', { prompt_id: 'run 1' })
api.tell('execution_start', { prompt_id: 'run 2' })
small('run 2'); api.tell('execution_success', { prompt_id: 'run 2' })
await rest(20000)
console.log(JSON.stringify([made, back, shown]))""")
        self.assertEqual((len(made), sorted(back)), (4, made))
        self.assertEqual(shown, "")


if __name__ == "__main__":
    unittest.main()
