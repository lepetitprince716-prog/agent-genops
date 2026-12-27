import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from underlight.cards import shelf
from underlight.machine import Computer
from underlight.models import choosing

PAGE = Path(__file__).parents[1] / "desk" / "page"
STAGE = """
globalThis.document = { documentElement: { lang: 'en' }, createElement: () => ({ setAttribute() {}, append(...inside) { this.inside = [...this.inside ?? [], ...inside] } }) }
globalThis.fetch = async () => ({ json: async () => ({ ok: true, result: { model: 'klein' } }) })
const { desk } = await import('./state.js'), lines = await import('./tracing.js')
const card = CARD, picture = { id: 'v1', state: 'done', picture: 'v1.png', settings: {} }
const drawn = { id: 'v2', state: 'done', picture: 'v2.png', card: card.id, choice: 'photo', source: 'v1', settings: { detail: 0.8, weight: 0.5 } }
desk.cards = [card]
desk.sheet = { id: 'a', now: 'v1', versions: [picture, drawn] }
const seen = place => place.inside.map(({ dial, held }) => [dial.id, dial.step, held])
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Rulers(unittest.TestCase):
    def played(self, scene):
        with mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64)):
            card = shelf.card("picture_to_lines")
        numbers = [{"id": control.id, "kind": "number", "default": control.default, "step": 0.05} for control in card.controls if control.kind == "number"]
        with tempfile.TemporaryDirectory() as folder:
            for script in PAGE.glob("*.js"):
                shutil.copy(script, folder)
            Path(folder, "finish").mkdir()
            Path(folder, "finish", "beside.js").write_text("export const styled = () => {}, ruler = (dial, held, set) => ({ dial, held, set })", encoding="utf-8")
            Path(folder, "taking.js").write_text("import { desk } from './state.js'\nexport const linesCard = () => desk.cards[0]", encoding="utf-8")
            Path(folder, "package.json").write_text('{"type": "module"}', encoding="utf-8")
            Path(folder, "scene.js").write_text(STAGE.replace("CARD", json.dumps({"id": card.id, "settings": numbers})) + scene + "\nprocess.exit(0)", encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)

    def test_what_is_turned_goes_into_the_order_and_what_is_put_back_does_not(self):
        there, turned, back = self.played("""
const [detail, weight] = lines.linesRulers(card, picture, 'photo').inside
detail.set(0.2); weight.set(0.9)
const turned = lines.turnedFor(card)
detail.set(null)
console.log(JSON.stringify([seen(lines.linesRulers(card, picture, 'photo')), turned, lines.turnedFor(card)]))""")
        self.assertEqual(there, [["detail", 0.05, None], ["weight", 0.05, 0.9]])
        self.assertEqual((turned, back), ({"detail": 0.2, "weight": 0.9}, {"weight": 0.9}))

    def test_over_drawn_lines_the_card_stands_as_they_were_drawn(self):
        way, rulers, other = self.played("""
const way = lines.wayFor(card, [{ id: 'drawn' }, { id: 'photo' }, { id: 'klein' }], drawn)
console.log(JSON.stringify([way, seen(lines.linesRulers(card, drawn, way)), lines.turnedFor({ id: 'enlarge' })]))""")
        self.assertEqual((way, rulers, other), ("photo", [["detail", 0.05, 0.8], ["weight", 0.05, None]], {}))

    def test_the_model_is_offered_the_three_steps_it_knows(self):
        self.assertEqual(self.played("console.log(JSON.stringify(seen(lines.linesRulers(card, picture, 'klein'))))"), [["detail", 0.5, None], ["weight", 0.05, None]])


if __name__ == "__main__":
    unittest.main()
