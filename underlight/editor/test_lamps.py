import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
SHEET = """
const NAMES = ['x', 'y', 'front', 'strength', 'warm', 'hard']
export const rows = Object.fromEntries(['', 'second_'].flatMap(before => NAMES.map((name, at) => [before + name, { value: before && name === 'strength' ? 0 : at / 10 }])))
export const bind = Object.fromEntries(Object.keys(rows).map(name => [name, [`light.${name}`]]))
export const current = () => ({ recipe: { bind } })
export const fields = name => rows[name] ? [rows[name]] : []
"""


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Lamps(unittest.TestCase):
    def played(self, scene: str):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            shutil.copy(HERE / "lamps.js", place)
            place.joinpath("sheet.js").write_text(SHEET, encoding="utf-8")
            place.joinpath("package.json").write_text('{"type": "module"}')
            place.joinpath("scene.js").write_text(f"import {{ lampRows, lampsHere, inRows }} from './lamps.js'\nimport {{ rows, bind }} from './sheet.js'\n{scene}", encoding="utf-8")
            done = subprocess.run(["node", "scene.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return json.loads(done.stdout)

    def test_twelve_rows_are_one_or_two_lamps(self):
        one, two = self.played("const one = lampsHere(); rows.second_strength.value = .7; console.log(JSON.stringify([one, lampsHere()]))")
        self.assertEqual(one, [{"x": 0, "y": 0.1, "front": 0.2, "strength": 0.3, "warm": 0.4, "hard": 0.5}])
        self.assertEqual((len(two), two[1]["strength"]), (2, 0.7))

    def test_what_is_written_into_the_rows_reads_the_same_again(self):
        same, off = self.played("""
const lay = lamps => { for (const [row, to] of Object.entries(inRows(lamps))) rows[row].value = to; return lampsHere() }
const two = [{ x: 1, y: .2, front: -.5, strength: .4, warm: 0, hard: 1 }, { x: 0, y: .3, front: .5, strength: .6, warm: 1, hard: 0 }]
console.log(JSON.stringify([JSON.stringify(lay(two)) === JSON.stringify(two), lay([two[1]])]))""")
        self.assertTrue(same)
        self.assertEqual(off, [{"x": 0, "y": 0.3, "front": 0.5, "strength": 0.6, "warm": 1, "hard": 0}])

    def test_a_sheet_without_lamps_has_none(self):
        self.assertEqual(self.played("delete bind.second_strength; console.log(JSON.stringify([lampsHere(), lampRows()]))"), [None, []])
