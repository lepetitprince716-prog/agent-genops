from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.hub import Trouble
from underlight.stage import aiming, blender, blending, scene, setting
from underlight.stage.test_stage import COUNTER

PUSH = """
import bpy, math
from mathutils import Matrix
guest = bpy.data.objects['guest']
guest.location.x += 0.4
bone = guest.pose.bones['left_arm']
bone.matrix_basis = bone.matrix_basis @ Matrix.Rotation(math.radians(40), 4, 'X')
bpy.data.objects['counter'].scale.x = 1.5
bpy.data.objects['counter'].location.z += 0.2
bpy.data.cameras['camera'].lens = 50
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.25, location=(1, 1, 0.25))
bpy.ops.wm.save_mainfile()
"""


@unittest.skipUnless(blending.find(), "Blender is not on this computer, so nothing can be sent there and back")
class BlenderTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "stage.blend"
        self.stage = scene.read({**COUNTER, "things": [*COUNTER["things"], {"name": "bench", "shape": "box", "size": [1, 0.45, 0.5], "at": [2, 0], "turn": 30}, {"name": "child", "shape": "figure", "height": 1.1, "pose": "sit_edge", "on": "bench", "turn": 30}]})
        blender.write(self.stage, self.file)

    def push(self) -> None:
        script = self.file.with_suffix(".py")
        script.write_text(PUSH, encoding="utf-8")
        blending.run([str(self.file), "--python", str(script)])

    def test_nothing_changes_on_the_way_there_and_back(self) -> None:
        self.assertEqual(blender.read(self.file).told(), self.stage.told())

    def test_what_was_pushed_in_blender_is_pushed_here(self) -> None:
        self.push()
        after = blender.read(self.file)
        self.assertEqual(set(after.held), {"guest", "counter", "camera.lens", "Sphere"})
        self.assertEqual((after.thing("guest").at, after.camera.lens), ((0.55, -0.75), 50))
        self.assertEqual((after.thing("counter").size, after.thing("counter").up), ((3.9, 1.0, 0.6), 0.2))
        self.assertEqual((after.thing("Sphere").shape, after.thing("Sphere").at), ("ball", (1.0, -1.0)))
        np.testing.assert_allclose(after.thing("Sphere").size, 0.5, atol=0.01)
        self.assertEqual({name for name in after.thing("guest").joints}, {"left_arm"})
        was, now = (setting.placed(stage)["guest"] for stage in (self.stage, after))
        turned = was.figure.frames["left_arm"].T @ now.figure.frames["left_arm"]
        self.assertAlmostEqual(float(np.degrees(np.arccos((np.trace(turned) - 1) / 2))), 40, delta=0.5)
        self.assertEqual(after.thing("child"), self.stage.thing("child"))
        np.testing.assert_allclose(aiming.view(after.camera)[1], aiming.view(self.stage.camera)[1], atol=1e-3)

    def test_a_save_in_blender_is_noticed(self) -> None:
        came, until = [], time.monotonic() + 60
        pushed = False

        def going_on() -> bool:
            nonlocal pushed
            if not pushed:
                pushed = True
                self.push()
            return not came and time.monotonic() < until

        blending.watch(self.file, lambda saved: came.append(blender.read(saved)), going_on, self.fail, every=0.1)
        self.assertEqual([stage.camera.lens for stage in came], [50])

    def test_a_file_that_is_no_blender_file_says_so_and_names_no_folder(self) -> None:
        self.file.write_bytes(b"no blend")
        with self.assertRaises(Trouble) as raised:
            blender.read(self.file)
        self.assertIn(self.file.name, raised.exception.facts["detail"])
        self.assertNotIn(self.file.parent.name, raised.exception.facts["detail"])


if __name__ == "__main__":
    unittest.main()
