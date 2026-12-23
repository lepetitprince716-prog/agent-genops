"""The page draws the same people and shapes as the node, or what one sets up is not what is drawn."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.stage import aiming, figure, pictures, scene, setting, shapes
from underlight.stage.test_stage import COUNTER

PAGE = Path(__file__).resolve().parents[1] / "desk" / "page" / "stage"
ASK = """
const { Setting, aroundCamera, view, zoomOf, lampWay, inside } = await import(process.argv[1] + '/setting.js')
const { reach } = await import(process.argv[1] + '/figure.js')
const given = JSON.parse(await new Promise(done => { let all = ''; process.stdin.on('data', part => { all += part }).on('end', () => done(all)) }))
const made = new Setting(given)
const told = given.stages.map(stage => ({
  zoom: zoomOf(stage), view: view(stage.camera), lamp: lampWay(stage.lamp), around: aroundCamera(stage, made.placed(stage)).map(one => one.thing.name),
  things: made.placed(stage).map(one => {
    const skin = one.figure ?? made.shape(one.thing)
    return { foot: one.foot, points: [...skin.points], faces: [...skin.faces], ...(one.figure && { hold: made.hold(one, 'left_hand', [0.3, 1.2, 0.4]), reach: reach(one.figure, 'right_foot', [-0.1, -0.5, 0.3]) }), ...(skin.looks && { looks: [...skin.looks] }) }
  })
}))
console.log(JSON.stringify(told))
"""


@unittest.skipUnless(shutil.which("node"), "node is not on this computer, so the page's figures cannot be compared")
class PageTest(unittest.TestCase):
    def test_the_page_and_the_node_set_the_same_stage(self) -> None:
        crowd = [{"name": pose, "shape": "figure", "build": build, "height": 1.1 + n * 0.05, "pose": pose, "turn": n * 25, "at": [n, 0]} for n, (pose, build) in enumerate(zip(scene.poses(), ["woman", "man"] * 20))]
        things = [{"name": "low", "shape": "box", "size": [2, 0.3, 1], "turn": 30}, {"name": "sitting", "shape": "figure", "pose": "sit", "on": "low", "turn": 30}, *({"shape": shape} for shape in scene.SHAPES), {"shape": "wall", "window": [1, 1.2, 0.9]}, {"shape": "stairs", "size": [1, 0.99, 2], "turn": -20}]
        stages = [scene.read(COUNTER), scene.read({"things": crowd}), scene.read({"things": things, "size": [832, 1216], "camera": {"lens": 85, "height": 5}, "lamp": {"comes_from": 120, "height": 70}})]
        stages += [scene.read({"things": [{"name": "her", "shape": "figure"}, {"name": "box", "shape": "box", "size": size, "at": at, "turn": 30}], "camera": {"at": [0, 3], "height": 1}}) for size, at in (([1, 2, 1], [0, 3.2]), ([1, 2, 1], [0, 4.2]), ([9, 3, 9], [0, 0]))]
        given = {"body": figure.body(), "poses": scene.poses(), "stages": [stage.told() for stage in stages]}
        answer = subprocess.run(["node", "--input-type=module", "-e", ASK, PAGE.as_uri()], input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(answer.returncode, 0, answer.stderr[-2000:])
        for stage, page in zip(stages, json.loads(answer.stdout)):
            eye, frame = aiming.view(stage.camera)
            np.testing.assert_allclose([page["view"][name] for name in ("eye", "right", "up", "ahead")], [eye, *frame], atol=1e-6)
            np.testing.assert_allclose(page["lamp"], pictures.lamp_way(stage), atol=1e-6)
            self.assertEqual(page["around"], aiming.around_camera(stage))
            self.assertAlmostEqual(page["zoom"], aiming.zoom(stage), places=4)
            for one, there in zip(setting.placed(stage).values(), page["things"], strict=True):
                with self.subTest(one.thing.name):
                    np.testing.assert_allclose(there["foot"], one.foot, atol=1e-3)
                    points = np.array(there["points"]).reshape(-1, 3)
                    if one.figure:
                        np.testing.assert_allclose(points, one.figure.points, atol=1e-3)
                        np.testing.assert_array_equal(np.sort(np.array(there["faces"]).reshape(-1, 3), 0), np.sort(one.figure.faces, 0))
                        self.same(there["reach"], figure.reach(one.figure, "right_foot", np.array([-0.1, -0.5, 0.3])))
                    else:
                        own, _, looks = shapes.skin(one.thing.shape, one.thing.size, one.thing.window)
                        np.testing.assert_allclose(points, own, atol=1e-4)
                        np.testing.assert_allclose(np.array(there["looks"]).reshape(-1, 3), looks, atol=1e-3)

    def test_a_hand_and_somebody_else_on_one_stage_both_keep_what_they_did(self) -> None:
        known = scene.read(COUNTER).told()
        turned = {**known, "camera": {**known["camera"], "at": [3, 1]}, "held": ["camera.at"], "things": [{**thing, "at": [2, 2]} if thing["name"] == "guest" else thing for thing in known["things"] if thing["name"] != "counter"]}
        cup = scene.read({"things": [{"name": "cup", "shape": "cylinder"}, {"name": "guest", "pose": "wave"}, {"name": "shop girl", "pose": "wave"}], "camera": {"lens": 85}, "lamp": {"height": 70}}, scene.read(COUNTER)).told()
        gone = scene.read({"take_away": ["shop girl", "guest"]}, scene.read(COUNTER)).told()
        both, less, same = self.joined([turned, known, cup], [turned, known, gone], [known, known, cup])
        self.assertEqual(same, cup)
        self.assertEqual((both["camera"]["at"], both["camera"]["lens"], both["lamp"]["height"], both["held"]), ([3, 1], 85, 70, ["camera.at"]))
        self.assertEqual({thing["name"]: (thing["at"], thing["pose"]) for thing in both["things"] if "pose" in thing}["guest"], ([2, 2], "reach_out"))
        self.assertEqual([thing["name"] for thing in both["things"]], ["shop girl", "guest", "cup"], "what was taken off by hand stays off")
        self.assertEqual(next(thing["pose"] for thing in both["things"] if thing["name"] == "shop girl"), "wave")
        self.assertEqual([thing["name"] for thing in less["things"]], ["guest"], "what lies in the hand is not taken out of it")

    def joined(self, *stages: list[dict[str, object]]) -> list[dict[str, object]]:
        script = "const { joined } = await import(process.argv[1])\nconst given = JSON.parse(await new Promise(done => { let all = ''; process.stdin.on('data', part => { all += part }).on('end', () => done(all)) }))\nconsole.log(JSON.stringify(given.map(three => joined(...three))))"
        answer = subprocess.run(["node", "--input-type=module", "-e", script, (PAGE / "joined.js").as_uri()], input=json.dumps(stages), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(answer.returncode, 0, answer.stderr[-2000:])
        return json.loads(answer.stdout)

    def same(self, page: dict[str, list[float]], node: dict[str, list[float]]) -> None:
        for joint, turns in node.items():
            np.testing.assert_allclose(figure.turned(joint, page[joint]), figure.turned(joint, turns), atol=0.01, err_msg=joint)


if __name__ == "__main__":
    unittest.main()
