"""Where things land under the hand on the page's stage, seen from as high as somebody's chest."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.stage import figure, scene, telling

PAGE = Path(__file__).resolve().parents[1] / "desk" / "page" / "stage"
SCENE = """
const { Places } = await import(process.argv[1] + '/places.js')
const { Setting, joint } = await import(process.argv[1] + '/setting.js')
const given = JSON.parse(await new Promise(done => { let all = ''; process.stdin.on('data', part => { all += part }).on('end', () => done(all)) }))
const setting = new Setting(given), { stage } = given, standing = setting.placed(stage), places = new Places({ stage, standing, setting })
const thing = name => stage.things.find(one => one.name === name), one = name => standing.find(there => there.thing.name === name)
const up = (name, across, from, to, past = '') => Array.from({ length: 23 }, (_, n) => places.landing(thing(name), [across, from + (to - from) * n / 22], past)).map(land => land && { on: land.on?.thing.name ?? '', at: land.at.map(value => +value.toFixed(3)) })
const spot = (...place) => places.seeing.spot(place)
"""


@unittest.skipUnless(shutil.which("node"), "node is not on this computer, so the page's hands cannot be tried")
class PlacesTest(unittest.TestCase):
    def asked(self, things: list[dict], script: str, **more: object) -> object:
        self.stage = scene.read({"things": things, "camera": {"at": [0, 4.2], "height": 1.2, "lens": 35, "looks_at": [0, 0.95, 0]}, **more})
        given = {"body": figure.body(), "poses": scene.poses(), "stage": self.stage.told()}
        answer = subprocess.run(["node", "--input-type=module", "-e", SCENE + f"console.log(JSON.stringify({script}))", PAGE.as_uri()], input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(answer.returncode, 0, answer.stderr[-2000:])
        return json.loads(answer.stdout)

    def test_somebody_pushed_over_a_box_steps_onto_it(self) -> None:
        lands = self.asked([{"name": "her", "shape": "figure", "at": [1.2, 0]}, {"name": "box", "shape": "box"}], "up('her', .5, spot(0, 0, .3)[1] - .01, spot(0, .6, -.3)[1] + .005)")
        self.assertEqual({land["on"] for land in lands}, {"box"})
        self.assertTrue(all(abs(land["at"][2]) <= 0.3 for land in lands), lands)

    def test_somebody_pushed_over_stairs_goes_up_step_by_step(self) -> None:
        lands = self.asked([{"name": "her", "shape": "figure", "at": [1.8, 0]}, {"name": "stairs", "shape": "stairs"}], "up('her', .5, spot(0, 0, .9)[1] - .01, spot(0, 1.08, -.9)[1] + .005)")
        self.assertEqual({land["on"] for land in lands}, {"stairs"})
        self.assertEqual(sorted({land["at"][1] for land in lands}), [0.18, 0.36, 0.54, 0.72, 0.9, 1.08])
        self.assertEqual([land["at"][1] for land in lands], sorted(land["at"][1] for land in lands))

    def test_somebody_stands_behind_a_counter_and_behind_what_they_began_behind(self) -> None:
        things = [{"name": "her", "shape": "figure", "at": [0, -1]}, {"name": "counter", "shape": "box", "size": [2.6, 1, 0.6]}]
        self.assertEqual({land["on"] for land in self.asked(things, "up('her', .5, spot(0, .3, .3)[1], spot(0, .9, .3)[1])") if land}, {""})
        things[1] = {"name": "box", "shape": "box"}
        self.assertEqual({land["on"] for land in self.asked(things, "up('her', .5, spot(0, .3, .3)[1], spot(0, .5, .3)[1], 'box')") if land}, {""})

    def test_nobody_on_the_floor_stands_in_a_thing(self) -> None:
        for shape in ("stairs", "table"):
            with self.subTest(shape):
                lands = self.asked([{"name": "her", "shape": "figure", "at": [1.8, 0]}, {"name": "it", "shape": shape}], "up('her', .5, .99, .5)")
                deep = scene.SHAPES[shape][2] / 2
                self.assertTrue(any(not land["on"] for land in lands if land))
                self.assertFalse([land for land in lands if land and not land["on"] and abs(land["at"][2]) < deep + 0.15])

    def test_a_ball_lies_on_the_step_it_is_pulled_over(self) -> None:
        lands = self.asked([{"name": "ball", "shape": "ball", "at": [1.8, 0]}, {"name": "stairs", "shape": "stairs"}], "up('ball', .5, spot(0, 0, .9)[1] - .01, spot(0, 1.08, -.9)[1] + .005)")
        self.assertEqual(sorted({land["at"][1] for land in lands}), [0.18, 0.36, 0.54, 0.72, 0.9, 1.08])

    def test_a_new_wall_stands_behind_everything_and_the_next_one_beside(self) -> None:
        things = [{"name": "table", "shape": "table", "at": [-0.5, -1.86]}, {"name": "ball", "shape": "ball", "on": "table", "at": [-0.5, -1.86]}]
        x, z = self.asked(things, "places.closing([3, 2.6, .12])")
        self.assertLess(z, -1.86 - 0.4 - 0.06)
        beside, _ = self.asked([*things, {"name": "wall", "shape": "wall", "at": [x, z]}], "places.closing([3, 2.6, .12])")
        self.assertLess(beside, -1.5)

    def test_a_new_table_stands_on_our_side_of_the_wall(self) -> None:
        things = [{"name": "her", "shape": "figure"}, {"name": "wall", "shape": "wall", "at": [0, -1.8], "window": [1.2, 1.2, 0.9]}]
        for _ in range(2):
            place = self.asked(things, "places.clearing({ size: [1.4, .74, .8] }) ?? null", camera={"at": [0, 6], "height": 1.2, "lens": 35, "looks_at": [0, 0.95, 0]})
            self.assertGreater(place[2] - 0.4, -1.74)
            things.append({"name": f"table {len(things)}", "shape": "table", "at": [place[0], place[2]]})

    def test_who_joins_somebody_looks_at_them(self) -> None:
        turns = self.asked([{"name": "her", "shape": "figure", "at": [-0.8, 0]}], "[places.turnTo([.8, 0], [-.8, 0]), places.turnTo([-.8, 0], [.8, 0]), places.turnTo([0, -1], [0, 1])]")
        self.assertEqual(turns, [-75, 75, 0])

    def test_who_joins_somebody_stands_next_to_them_as_one_sees_it(self) -> None:
        x, _, z = self.asked([{"name": "her", "shape": "figure", "at": [-0.6, -0.6]}], "places.clearing({}, one('her'))")
        self.assertLess(abs(z + 0.6), 0.35)
        self.assertTrue(0.7 < np.hypot(x + 0.6, z + 0.6) < 1.6, (x, z))

    def test_seen_from_above_somebody_stays_whole_in_the_middle(self) -> None:
        self.asked([{"name": "her", "shape": "figure"}], "0")
        head, foot = self.asked([{"name": "her", "shape": "figure"}], "(() => { const camera = { ...stage.camera, ...places.craned(2.94) }, seen = new Places({ stage: { ...stage, camera }, standing, setting }).seeing; return [seen.spot([0, 1.65, 0])[1], seen.spot([0, 0, 0])[1]] })()")
        self.assertAlmostEqual((head + foot) / 2, 0.5, delta=0.06)
        self.assertGreater(head, 0.1)

    def test_the_camera_goes_back_for_a_head_that_rose_over_the_edge(self) -> None:
        stairs = {"name": "stairs", "shape": "stairs", "at": [0, -0.5]}
        near = {"camera": {"at": [0, 2.7], "height": 1.2, "lens": 35, "looks_at": [0, 0.95, 0]}}
        back, top = self.asked([stairs, {"name": "her", "shape": "figure", "on": "stairs", "at": [0, -1.25]}], "(() => { const back = places.backFor('her'), seen = new Places({ stage: { ...stage, camera: { ...stage.camera, ...back } }, standing, setting }).seeing; return [back, seen.spot([0, 1.08 + 1.65, -1.25])[1]] })()", **near)
        self.assertGreater(back["at"][1], 2.7)
        self.assertGreater(top, 0)
        self.assertIsNone(self.asked([stairs, {"name": "her", "shape": "figure", "at": [0, 0.6]}], "places.backFor('her')", **near))
        two = [{"name": "her", "shape": "figure", "at": [-0.5, 0]}, {"name": "him", "shape": "figure", "build": "man", "height": 1.9, "at": [0.5, 0.4]}]
        self.assertGreater(self.asked(two, "places.backFor('her', 'him')", **near)["at"][1], 2.7)

    def test_light_through_a_window_reaches_her_and_the_floor(self) -> None:
        things = [{"name": "her", "shape": "figure"}, {"name": "wall", "shape": "wall", "at": [0, -1.8], "window": [1.2, 1.2, 0.9]}]
        lamp = self.asked(things, "places.lampThrough(one('wall'))")
        lies = [-1.8 + high / np.tan(np.radians(lamp["height"])) for high in (0.9, 2.1)]
        self.assertTrue(lies[0] < -0.4 and lies[1] > 0.4, lies)
        self.assertIn("through a window", telling.lamp_in_words(scene.read({"things": things, "lamp": lamp})))
        things[1] |= {"at": [-1.8, -0.3], "turn": 90}
        lamp = self.asked(things, "places.lampThrough(one('wall'))")
        self.assertIn("low light through a window from the left", telling.lamp_in_words(scene.read({"things": things, "lamp": lamp})))


if __name__ == "__main__":
    unittest.main()
