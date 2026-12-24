from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.cards import drawing, knobs, pretend, shelf
from underlight.hub import Trouble, jobs, operations, sheets
from underlight.hub.call import Call
from underlight.hub.places import Places
from underlight.machine import Computer
from underlight.models import choosing
from underlight.stage import blender, blending, desk, figure, letters, photo, pictures, posing, scene, setting, telling, ways

COUNTER = {
    "size": [608, 416],
    "things": [
        {"name": "counter", "shape": "box", "size": [2.6, 1.0, 0.6]},
        {"name": "shop girl", "shape": "figure", "at": [-0.2, 0.62], "turn": "away", "pose": "listen", "height": 1.62},
        {"name": "guest", "shape": "figure", "build": "man", "height": 1.8, "at": [0.15, -0.75], "pose": "reach_out"},
    ],
    "camera": {"behind": "shop girl", "distance": 1.5, "height": 0.9, "lens": 28},
    "lamp": {"comes_from": "left", "height": 22},
}
pretend.NODES.update(json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8")))


def call(folder: Path, door: str = "chat") -> Call:
    return Call("en", door, Places(folder / "pack", folder, folder / "user", folder / "input", folder / "output", {}), pretend.comfy())


def low(one: setting.Placed) -> float:
    return float(one.out(one.figure.points)[:, 1].min())


class FigureTest(unittest.TestCase):
    def test_everybody_is_as_tall_as_they_should_be(self) -> None:
        for build in ("woman", "man"):
            for height in (1.05, 1.62, 1.9):
                points = figure.Figure(build, height, {}).points
                self.assertAlmostEqual(np.ptp(points[:, 1]), height, delta=0.012 * height)

    def test_words_for_a_turn_are_found_again(self) -> None:
        for joint in figure.JOINTS:
            side, _, limb = joint.rpartition("_")
            given = [35.0, 20.0, -15.0][: figure.SIZES[joint]]
            again = figure.turn_of(figure.turned(joint, given), limb, side)
            np.testing.assert_allclose(figure.turned(joint, again), figure.turned(joint, given), atol=0.01, err_msg=joint) if limb not in ("hand", "foot") else None

    def test_forward_is_forward_and_out_is_out_on_both_sides(self) -> None:
        for side, sign in (("left", 1), ("right", -1)):
            ahead = figure.Figure("man", 1.8, {f"{side}_arm": [90, 0, 0]})
            aside = figure.Figure("man", 1.8, {f"{side}_arm": [0, 90, 0]})
            shoulder = f"{side}_arm"
            self.assertGreater((ahead.places[f"{side}_hand"] - ahead.places[shoulder])[2], 0.5)
            self.assertGreater(sign * (aside.places[f"{side}_hand"] - aside.places[shoulder])[0], 0.5)

    def test_a_hand_arrives_where_it_is_sent(self) -> None:
        body = figure.Figure("woman", 1.7, {"chest": [10, 0, 20]})
        for limb, off in (("left_hand", (0.1, 0.2, 0.35)), ("right_hand", (-0.2, -0.1, 0.3)), ("left_foot", (0.1, -0.5, 0.3))):
            to = body.places[limb.replace("hand", "arm").replace("foot", "leg")] + off
            moved = figure.Figure("woman", 1.7, {"chest": [10, 0, 20], **figure.reach(body, limb, to)})
            self.assertLess(np.linalg.norm(moved.places[limb] - to), 0.03, limb)

    def test_every_pose_stands_on_the_floor(self) -> None:
        for name in scene.poses():
            with self.subTest(name):
                one = setting.placed(scene.read({"things": [{"name": "x", "shape": "figure", "pose": name}]}))["x"]
                self.assertAlmostEqual(low(one), 0, places=3)


class SceneTest(unittest.TestCase):
    def test_what_is_written_down_reads_the_same_again(self) -> None:
        told = scene.read(COUNTER).told()
        self.assertEqual(scene.read(json.loads(json.dumps(told))).told(), told)

    def test_a_change_leaves_everything_else(self) -> None:
        before = scene.read(COUNTER)
        after = scene.read({"things": [{"name": "guest", "pose": "at_ease"}], "camera": {"height": 0.4}}, before)
        self.assertEqual((after.thing("guest").pose, after.thing("guest").at, after.camera.height), ("at_ease", (0.15, -0.75), 0.4))
        self.assertEqual((after.thing("shop girl"), after.camera.at, after.lamp), (before.thing("shop girl"), before.camera.at, before.lamp))
        self.assertEqual([one.name for one in scene.read({"take_away": ["Guest"]}, before).things], ["counter", "shop girl"])

    def test_somebody_sits_on_the_edge_they_look_away_from(self) -> None:
        stage = scene.read({"things": [{"name": "bench", "shape": "box", "size": [2, 0.45, 0.8], "at": [1, 1], "turn": 90}, {"name": "her", "shape": "figure", "pose": "sit_edge", "on": "bench", "turn": 90}]})
        her = setting.placed(stage)["her"]
        seat = her.out(her.figure.points[her.figure.seat])[:, 1].min()
        self.assertAlmostEqual(seat, 0.45, places=2)
        self.assertGreater(her.joint("left_knee")[0], 1.4)
        self.assertGreater(low(her), -0.03)

    def test_a_thing_on_a_thing_stands_on_its_top(self) -> None:
        stage = scene.read({"things": [{"name": "table", "shape": "table", "at": [2, 0]}, {"name": "cup", "shape": "cylinder", "size": [0.08, 0.1, 0.08], "on": "table"}, {"name": "steps", "shape": "stairs", "size": [1, 0.9, 1.5]}, {"name": "he", "shape": "figure", "on": "steps", "at": [0, -0.7]}]})
        there = setting.placed(stage)
        self.assertAlmostEqual(there["cup"].foot[1], 0.74)
        self.assertEqual(stage.thing("cup").at, (2, 0))
        self.assertAlmostEqual(low(there["he"]), 0.9, places=3)

    def test_people_face_and_reach_what_is_named(self) -> None:
        stage = scene.read({"things": [{"name": "shelf", "shape": "box", "size": [1, 0.05, 0.3], "up": 1.6, "at": [0, 1]}, {"name": "her", "shape": "figure", "faces": "shelf", "at": [0.2, 0.55], "right_hand_on": "shelf", "pose": "reach_up"}, {"name": "him", "shape": "figure", "at": [2, 0], "looks_at": "her"}]})
        her = setting.placed(stage)["her"]
        self.assertAlmostEqual(stage.thing("her").turn, -24, delta=1)
        self.assertLess(abs(her.joint("right_hand")[1] - 1.65), 0.2)
        self.assertLess(stage.thing("him").joints["head"][2], -20)

    def test_from_behind_one_sees_past_her_to_the_guest(self) -> None:
        stage = scene.read(COUNTER)
        seen = telling.told(stage)
        self.assertEqual(seen["look_out"], [])
        self.assertIn("its face turned away", seen["you_see"][1])
        self.assertIn("its face to us", seen["you_see"][2])
        for word in ("1 girl and 1 boy", "from behind", "low light from the left"):
            self.assertIn(word, seen["say_in_prompt"])

    def test_somebody_who_is_hardly_in_the_picture_is_named(self) -> None:
        stage = scene.read({"things": [{"name": "far", "shape": "figure"}, {"name": "near", "shape": "figure", "at": [0.4, 1.8], "turn": 180}], "camera": {"looks_at": "far", "from": 0, "distance": 4, "height": 3.4, "lens": 50}})
        told = telling.told(stage)
        self.assertEqual([line.split(" is in")[0] for line in told["look_out"]], ["only a small part of near"])
        self.assertIn("from the front", told["say_in_prompt"])

    def test_the_words_say_which_way_large_things_run(self) -> None:
        def said(thing: dict, **camera) -> str:
            return telling.in_prompt(scene.read({"things": [{"name": "x", "at": [0, 0], **thing}], "camera": {"shows": "everything", "from": 0, "height": 1.8, **camera}}))

        steps = {"name": "steps 1", "shape": "stairs", "size": [2.4, 1.6, 2.7]}
        for turn, words in ((0, "The short flight of steps faces us"), (-35, "stands free on open ground, rising from the lower left to the upper right, nothing beside it"), (35, "rising from the lower right to the upper left, nothing beside it"), (90, "seen from the side, rising to the left"), (180, "seen from behind"), (-140, "its high end nearer to us, coming down towards the left")):
            with self.subTest(turn):
                self.assertIn(words, said({**steps, "turn": turn}))
                self.assertIn(words, said({**steps, "turn": turn + 70}, **{"from": 70}), "it is what one sees that counts")
        for turn, words in ((0, "The train stands straight across the picture"), (35, "its left end nearer to us"), (-35, "its right end nearer to us"), (90, "narrow end towards us")):
            with self.subTest(turn):
                self.assertIn(words, said({"name": "train", "shape": "box", "size": [9, 2.8, 1.4], "turn": turn}))
        room = telling.in_prompt(scene.read({"things": [{"name": "back wall", "shape": "wall", "at": [0, -2.5], "size": [6, 3, 0.1]}, {**steps, "turn": -35}], "camera": {"shows": "everything", "from": 0, "height": 1.8}}))
        self.assertIn("The back wall is bare", room)
        self.assertIn("stands at an angle, rising from the lower left to the upper right.", room, "steps in a house stand on no open ground")
        self.assertIn("with one window in it", said({"shape": "wall", "window": [1, 1, 0.9]}))
        self.assertEqual(said({"shape": "box"}), "from above, light from the left", "a box nobody named may be anything")

    def test_the_words_say_what_lies_on_what(self) -> None:
        def said(shelf: str, jar: str, child: str) -> str:
            return telling.in_prompt(scene.read({"things": [
                {"name": "wall 1", "shape": "wall", "at": [0, -0.55], "size": [5, 2.8, 0.1]}, {"name": shelf, "shape": "box", "size": [1.8, 0.05, 0.3], "up": 1.45, "at": [0, -0.35]},
                {"name": jar, "shape": "cylinder", "size": [0.14, 0.22, 0.14], "on": shelf}, {"name": child, "shape": "figure", "at": [0.4, 0.4], "turn": 180}], "camera": {"shows": "everything", "from": 0, "height": 1}}))

        self.assertIn("The wall at the back is bare, the floor before it is empty. The shelf hangs high up on the wall, straight across the picture. The jar stands on the shelf.", said("shelf", "jar", "child"))
        nameless = said("箱子 1", "圆柱 1", "人 1")
        self.assertIn("The shelf hangs high up on the wall, straight across the picture.", nameless)
        self.assertIn("There is only one thing on the shelf.", nameless, "else it fills with jars")
        self.assertNotIn("stands on", nameless, "a thing nobody named is drawn as one more of what the person did name")
        self.assertNotIn("One ", nameless, "the person has named the shelf already, and one more is a second shelf")
        plank = {"name": "箱子 1", "shape": "box", "size": [4, 0.08, 0.4], "up": 1.2}
        self.assertNotIn("shelf", telling.in_prompt(scene.read({"things": [plank], "camera": {"shows": "everything", "from": 0}})), "away from a wall it may be a ladder that two people carry")
        for wide, seat in ((1.7, "long bench"), (6, "low wall")):
            self.assertIn(f"She sits on the {seat}.", telling.in_prompt(scene.read({"things": [{"name": "箱子 1", "shape": "box", "size": [wide, 0.6, 0.6]}, {"name": "人 1", "shape": "figure", "pose": "sit_edge", "on": "箱子 1"}], "camera": {"shows": "everything", "from": 0}})))
        pier = [{"name": "pier", "shape": "box", "size": [2, 0.4, 5]}, {"name": "old man", "shape": "figure", "build": "man", "on": "pier"}, *({"name": f"bucket {n}", "shape": "cylinder", "size": 0.3, "on": "pier", "at": [n - 1.5, 1]} for n in (1, 2))]
        self.assertIn("The old man stands on the pier. Two buckets stand on the pier.", telling.in_prompt(scene.read({"things": pier, "camera": {"shows": "everything", "from": 0, "height": 2}})))
        two = [{"name": "bench", "shape": "box", "size": [2, 0.45, 0.5]}, *({"name": f"人 {n}", "shape": "figure", "pose": "sit_edge", "on": "bench", "at": [n - 1.5, 0]} for n in (1, 2)), {"name": "人 3", "shape": "figure", "at": [0, 1.4]}]
        self.assertIn("Two of them sit on the bench.", telling.in_prompt(scene.read({"things": two, "camera": {"shows": "everything", "from": 0, "height": 2}})))
        self.assertIn("One of them sits on the bench.", telling.in_prompt(scene.read({"things": [two[0], two[1], two[3]], "camera": {"shows": "everything", "from": 0, "height": 2}})))
        sits = {"things": [{"name": "steps", "shape": "stairs"}, {"name": "Mia", "shape": "figure", "pose": "sit_edge", "on": "steps", "at": [0, 0]}, {"name": "boxes", "shape": "box", "size": 0.3, "on": "steps", "at": [0.4, 0.3]}], "camera": {"shows": "everything", "from": 0}}
        self.assertIn("Mia sits on the steps. The boxes stand on the steps.", telling.in_prompt(scene.read(sits)))

    def test_from_inside_a_box_one_sees_what_is_outside(self) -> None:
        things = [{"name": "her", "shape": "figure"}, {"name": "box", "shape": "box", "size": [1.2, 2, 1.2], "at": [0, 3]}]
        camera = {"at": [0, 3], "height": 1.2, "looks_at": [0, 1, 0]}
        stage = scene.read({"size": [304, 256], "things": things, "camera": camera})
        whose = pictures.drawn(stage).seen.whose
        self.assertFalse((whose == 1).any())
        self.assertGreater((whose == 0).mean(), 0.05)
        self.assertEqual(telling.told(stage)["look_out"], ["the camera stands inside box, which is left out of the picture"])
        room = scene.read({"size": [304, 256], "things": [things[0], {"name": "room", "shape": "box", "size": [6, 3, 9]}], "camera": camera})
        self.assertGreater((pictures.drawn(room).seen.whose == 1).mean(), 0.3, "with somebody else in it, it is a room")

    def test_left_is_left_in_the_picture_wherever_the_camera_stands(self) -> None:
        for around in (0, 90, 180, -120):
            stage = scene.read({"size": [320, 320], "things": [{"name": "ball", "shape": "ball", "size": 1}], "camera": {"looks_at": "ball", "from": around, "distance": 4, "height": 0.5}, "lamp": {"comes_from": "left", "height": 10}})
            grey = pictures.grey(stage)[..., 0].astype(int)
            self.assertGreater(grey[160, 132], grey[160, 188] + 40, around)

    def test_what_cannot_be_meant_is_said(self) -> None:
        for given, code in (({"thing": []}, "stage_unknown_word"), ({"things": [{"shape": "cat"}]}, "not_a_choice"), ({"camera": {"lens": "long"}}, "stage_not_read"), ({"format": 9}, "stage_newer"), ({"camera": {"looks_at": "nobody"}}, "stage_no_such_thing"), ("{", "stage_not_read"), ({"things": [{"shape": "box", "at": [1, "x"]}]}, "stage_not_read")):
            with self.assertRaises(Trouble) as raised:
                scene.read(given)
            self.assertEqual(raised.exception.code, code)


class PicturesTest(unittest.TestCase):
    def test_near_is_white_and_a_window_lets_the_light_in(self) -> None:
        stage = scene.read({"size": [480, 320], "things": [{"name": "near", "shape": "box", "at": [-0.7, 1]}, {"name": "far", "shape": "box", "at": [1.2, -2]}]})
        depth, colours = pictures.depth(stage)[..., 0], pictures.regions(stage)
        near, far = (np.all(colours == pictures.colour_of(n), axis=-1) for n in (0, 1))
        self.assertGreater(depth[near].mean(), depth[far].mean() + 60)
        room = {"size": [480, 320], "things": [{"name": "wall", "shape": "wall", "size": [6, 3, 0.1], "at": [-1.5, 0], "turn": 90}], "camera": {"at": [0.5, 3], "height": 2, "looks_at": [0, 0, 0]}, "lamp": {"comes_from": -90, "height": 40}}
        shut = pictures.grey(scene.read(room))
        room["things"][0]["window"] = [1.2, 1.2, 0.9]
        self.assertGreater((pictures.grey(scene.read(room)).astype(int) - shut).max(), 60)

    def test_only_people_are_on_the_picture_of_bodies(self) -> None:
        stage = scene.read(COUNTER)
        bodies = pictures.bodies(stage).any(-1)
        people = np.any([np.all(pictures.regions(stage) == pictures.colour_of(n), axis=-1) for n in (1, 2)], axis=0)
        self.assertLess((bodies != people).mean(), 0.002)
        self.assertEqual(pictures.skeletons(stage).shape, (416, 608, 3))

    def test_a_shape_half_behind_the_camera_is_cut_and_not_thrown_away(self) -> None:
        stage = scene.read({"size": [320, 208], "things": [{"name": "wall", "shape": "wall", "size": [12, 3, 0.1], "at": [-1, 0], "turn": 90}], "camera": {"at": [0, 3], "height": 1.5, "looks_at": [0, 1.5, 0]}})
        left = pictures.regions(stage)[:, :60]
        self.assertGreater(left.any(-1).mean(), 0.9)


    def test_a_wide_wall_lit_from_the_side_has_no_stripes(self) -> None:
        stage = scene.read({"size": [608, 416], "things": [{"name": "train", "shape": "box", "size": [9, 2.8, 1.4]}], "camera": {"at": [-3, 9], "height": 1.4, "looks_at": [0, 1.4, 0.7], "lens": 60}, "lamp": {"comes_from": 65, "height": 20}})
        middle = pictures.grey(stage)[150:260, 200:400, 0].astype(float)
        self.assertLess(np.abs(np.diff(middle, axis=1)).max(), 3)


class PhotoTest(unittest.TestCase):
    def test_a_pose_is_found_again_in_its_own_picture(self) -> None:
        for name, around, most in (("at_ease", 0, 0.24), ("reach_up", -60, 0.2), ("run", 35, 0.2), ("sit", -60, 0.3), ("talk", 160, 0.24)):
            with self.subTest(name):
                camera = {"from": around, "shows": "everything", "height": 1.2, "lens": 50}
                stage = scene.read({"size": [400, 400], "things": [{"name": "x", "shape": "figure", "pose": name}], "camera": camera})
                found = pictures.drawn(stage)
                ((places, there),) = pictures.keypoints(stage, found)
                pose = photo.pose(places, there.astype(float), np.where(found.seen.near > 0, 1 / np.maximum(found.seen.near, 1e-6), 50))
                again = scene.read({"things": [{"name": "x", "shape": "figure", "pose": "sit" if pose.sits else "stand", "joints": pose.joints, "turn": pose.turn + around}]})
                one, two = (setting.placed(those)["x"] for those in (stage, again))
                off = [np.linalg.norm((one.joint(joint) - one.joint("hips")) - (two.joint(joint) - two.joint("hips"))) for joint in ("head", *(f"{side}_{limb}" for side in ("left", "right") for limb in ("elbow", "hand", "knee", "foot")))]
                self.assertLess(np.mean(off), most)
                self.assertEqual(pose.sits, name == "sit")

    def test_without_shoulders_there_is_no_pose(self) -> None:
        with self.assertRaises(photo.NobodySeen):
            photo.pose(np.zeros((18, 2)), np.zeros(18))


class DeskTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.chat, self.page = call(self.folder), call(self.folder, "page")

    def test_an_ai_sets_a_stage_and_changes_it(self) -> None:
        first = desk.set_stage(self.chat, COUNTER, idea="Two people at a counter").result
        self.assertTrue((self.folder / "output" / sheets.read(self.chat, first["sheet"]).version().picture).is_file())
        second = desk.set_stage(self.chat, {"camera": {"height": 0.5}}, first["sheet"]).result
        self.assertEqual((second["version"], second["stage"]["camera"]["height"], len(second["stage"]["things"])), ("v2", 0.5, 3))

    def test_what_somebody_made_in_blender_is_brought_back_and_never_written_over(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        theirs = scene.read({**COUNTER, "camera": {**COUNTER["camera"], "lens": 50}})
        with mock.patch.object(blender, "write", lambda stage, file: file.write_bytes(b"ours")), mock.patch.object(blender, "read", lambda file: theirs), mock.patch.object(blending, "show"), mock.patch.object(blending, "is_open", return_value=False):
            file = Path(desk.open_in_blender(self.chat, made["sheet"]).result["file"])
            desk.open_in_blender(self.chat, made["sheet"])
            self.assertEqual([path.name for path in file.parent.glob("*.blend")], [file.name], "nobody had saved in it")
            for number, work in enumerate((b"an hour of work", b"another hour"), 1):
                file.write_bytes(work)
                os.utime(file, ns=(number, number))
                desk.open_in_blender(self.chat, made["sheet"])
                self.assertEqual(file.with_name(f"{file.stem} {number}.blend").read_bytes(), work)
        paper = sheets.read(self.chat, made["sheet"])
        self.assertEqual((paper.now, desk.stage_of(paper).camera.lens), ("v2", 50))

    def test_a_file_that_cannot_be_read_makes_way_and_the_sheet_says_so(self) -> None:
        sheet = desk.set_stage(self.chat, COUNTER).result["sheet"]
        reads = mock.Mock(side_effect=Trouble("blender_failed", detail="no Blender file"))
        with mock.patch.object(blender, "write", lambda stage, file: file.write_bytes(b"ours")), mock.patch.object(blender, "read", reads), mock.patch.object(blending, "show"), mock.patch.object(blending, "is_open", return_value=False):
            file = Path(desk.open_in_blender(self.chat, sheet).result["file"])
            file.write_bytes(b"broken")
            os.utime(file, ns=(1, 1))
            desk.open_in_blender(self.chat, sheet)
        self.assertEqual((file.read_bytes(), file.with_name(f"{file.stem} 1.blend").read_bytes()), (b"ours", b"broken"))
        paper = sheets.read(self.chat, sheet)
        self.assertEqual(([one.state for one in paper.versions], desk.stage_of(paper).camera.lens), (["done", "failed"], scene.read(COUNTER).camera.lens))

    def saved_in_blender(self, sheet: str, writes) -> None:
        """Opens the sheet in a Blender that is none, and lets `writes` save there."""
        shown = {}
        with mock.patch.object(blender, "write", lambda stage, file: file.write_bytes(b"ours")), mock.patch.object(blending, "show", lambda *given: shown.update(zip(("file", "changed", "wrong"), given))):
            desk.open_in_blender(self.chat, sheet)
        steps = iter(writes)

        def going_on() -> bool:
            if (step := next(steps, None)) is None:
                return False
            shown["file"].write_bytes(step)
            return True

        blending.watch(shown["file"], shown["changed"], going_on, shown["wrong"], every=0.02, moment=0.05)

    def test_a_save_that_cannot_be_read_lies_on_the_sheet_until_it_can(self) -> None:
        sheet = desk.set_stage(self.chat, COUNTER).result["sheet"]
        reads = mock.Mock(side_effect=Trouble("blender_failed", detail="no Blender file"))
        with mock.patch.object(blender, "read", reads):
            self.saved_in_blender(sheet, [b"broken", b"broken again"])
            paper = sheets.read(self.chat, sheet)
            self.assertEqual([one.state for one in paper.versions], ["done", "failed"], "two saves, one trouble")
            sheets.update(self.chat, sheet, lambda paper: sheets.on_top(paper, "v1"))
            told = Trouble.again(paper.version().trouble).told("en")
            self.assertIn("no Blender file", told["details"])
            self.assertEqual([(one["do"], one["with"], one["say"]) for one in told["repairs"]], [("bring_from_blender", {"sheet": sheet}, "Read it again")])
            self.assertEqual(operations.run("bring_from_blender", {"sheet": sheet}, self.chat)["trouble"]["code"], "not_from_blender")
            reads.side_effect = KeyError("things")
            self.assertIn("KeyError", operations.run("bring_from_blender", {"sheet": sheet}, self.chat)["trouble"]["details"])
            reads.side_effect, reads.return_value = None, scene.read(COUNTER)
            self.assertEqual(desk.bring_from_blender(self.chat, sheet).result["version"], "v1", "nothing was changed there")
            self.assertEqual([one.state for one in sheets.read(self.chat, sheet).versions], ["done"])

    def test_nobody_is_told_of_a_sheet_that_was_put_away_meanwhile(self) -> None:
        sheet = desk.set_stage(self.chat, COUNTER).result["sheet"]
        kept = next(self.folder.rglob(f"{sheet}.json"))

        def put_away(file: Path) -> scene.Stage:
            kept.unlink(missing_ok=True)
            return scene.read(COUNTER)

        with mock.patch.object(blender, "read", put_away):
            self.saved_in_blender(sheet, [b"saved"])
        self.assertFalse(kept.exists())

    def test_a_file_that_blender_is_still_writing_is_no_trouble(self) -> None:
        sheet = desk.set_stage(self.chat, COUNTER).result["sheet"]
        theirs = scene.read({**COUNTER, "camera": {**COUNTER["camera"], "lens": 50}})

        def read(file: Path) -> scene.Stage:
            if file.read_bytes() != b"the whole file":
                file.write_bytes(b"the whole file")
                raise Trouble("blender_failed", detail="half a file")
            return theirs

        with mock.patch.object(blender, "read", read), mock.patch.object(blending, "did_not_come") as wrong:
            self.saved_in_blender(sheet, [b"half of it"])
        wrong.assert_not_called()
        paper = sheets.read(self.chat, sheet)
        self.assertEqual(([one.state for one in paper.versions], desk.stage_of(paper).camera.lens), (["done", "done"], 50))

    def test_what_the_person_moved_stays_where_it_is(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        moved = {**made["stage"], "held": ["guest", "camera.lens"]}
        moved["camera"] = {**moved["camera"], "lens": 50}
        kept = desk.keep_stage(self.page, moved, made["sheet"]).result
        self.assertEqual(kept["version"], "v2")
        self.assertEqual(desk.keep_stage(self.page, {**moved, "size": [512, 512]}, made["sheet"]).result["version"], "v2")
        opened = desk.open_stage(self.page, made["sheet"]).result
        self.assertEqual((opened["starts"]["camera.lens"], opened["starts"]["guest"]["pose"]), (28, "reach_out"))
        with self.assertRaises(Trouble) as raised:
            desk.set_stage(self.chat, {"things": [{"name": "guest", "pose": "wave"}], "camera": {"lens": 24, "height": 1}}, made["sheet"])
        self.assertEqual((raised.exception.code, raised.exception.facts["names"]), ("stage_held", "guest, camera.lens"))
        repair = raised.exception.repairs[0]
        after = operations.run(repair.do, repair.given, self.chat)["result"]["stage"]
        self.assertEqual((after["things"][2]["pose"], after["camera"]["lens"], after["held"]), ("wave", 24, ["guest", "camera.lens"]))
        self.assertEqual(desk.set_stage(self.chat, {"camera": {"height": 2}}, made["sheet"]).result["stage"]["camera"]["height"], 2)

    def test_a_page_that_has_not_seen_the_newest_stage_writes_nothing_over_it(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        cup = desk.set_stage(self.chat, {"things": [{"name": "cup", "shape": "cylinder"}]}, made["sheet"]).result
        self.assertEqual(desk.open_stage(self.page, made["sheet"]).result["newest"], "v2")
        late = desk.keep_stage(self.page, {**made["stage"], "size": [512, 512]}, made["sheet"], since="v1").result
        self.assertEqual(late, {"sheet": made["sheet"], "version": "v2", "newer": True})
        self.assertEqual(sheets.read(self.page, made["sheet"]).now, "v2")
        self.assertEqual(desk.keep_stage(self.page, {**cup["stage"], "size": [512, 512]}, made["sheet"], since="v2").result, {"sheet": made["sheet"], "version": "v3"})

    def test_a_stage_with_nothing_on_it(self) -> None:
        with self.assertRaises(Trouble) as raised:
            desk.set_stage(self.chat, {})
        self.assertEqual((raised.exception.code, raised.exception.repairs[0].do), ("stage_missing", "set_stage"))
        self.assertTrue(operations.run("set_stage", raised.exception.repairs[0].given, self.chat)["ok"])
        made = desk.set_stage(self.chat, COUNTER).result
        self.assertEqual(desk.keep_stage(self.page, {**made["stage"], "things": []}, made["sheet"]).result["version"], "v2")
        self.assertEqual(desk.see_stage(self.chat, made["sheet"]).result["you_see"], [])

    def test_a_stage_that_was_drawn_from_is_never_written_over(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        sheets.add(self.chat, made["sheet"], card=desk.CARD, choice="anima", source="v1", state="done", settings={"stage": made["stage"]})
        self.assertEqual(desk.keep_stage(self.page, {**made["stage"], "size": [512, 512]}, made["sheet"]).result["version"], "v3")
        self.assertEqual(desk.see_stage(self.chat, made["sheet"]).result["stage"]["size"], [512, 512])

    def test_letting_go_leaves_what_was_drawn(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        drawn = {**made["stage"], "size": [512, 512], "held": ["size", "camera.lens"], "camera": {**made["stage"]["camera"], "lens": 50}}
        sheets.add(self.chat, made["sheet"], card=desk.CARD, choice="anima", source="v1", state="done", settings={"stage": drawn})
        desk.keep_stage(self.page, {**drawn, "camera": {**drawn["camera"], "lens": 90}}, made["sheet"])
        self.assertEqual(desk.open_stage(self.page, made["sheet"]).result["starts"], {"size": (512, 512), "camera.lens": 50})

    def test_the_card_draws_with_the_stage_and_says_in_words_what_it_shows(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        for model in ("anima", "moss-turbo", "moss"):
            with self.subTest(model), mock.patch.object(drawing, "missing", return_value=[]), mock.patch.object(jobs, "start") as start:
                drawing.draw(self.page, {"idea": "an old general store", "card": desk.CARD, "model": model, "sheet": made["sheet"], "settings": {"strength": 0.45}}, ("strength",))
                graph = start.call_args.args[1]
                node = {one["class_type"]: one["inputs"] for one in graph.values()}
                self.assertEqual(scene.read(node["UnderlightStage"]["stage"]).told(), made["stage"])
                self.assertEqual({one["inputs"]["strength"] for one in graph.values() if "strength" in one["inputs"]}, {0.45})
                version = sheets.read(self.chat, made["sheet"]).version()
                self.assertIn("an old general store, 1 girl and 1 boy, from behind", version.prompt)
                self.assertEqual(version.settings["stage"], made["stage"])

    def test_the_words_of_the_desk_begin_with_one_way_of_drawing(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        with mock.patch.object(drawing, "missing", return_value=[]), mock.patch.object(jobs, "start"):
            for model, idea, begins in (
                ("moss-turbo", "an old general store", f"{ways.USUAL}: an old general store, 1 girl"), ("anima", "an old general store", f"safe, {ways.USUAL}: an old general store, 1 girl"),
                ("moss-turbo", "a quiet store, watercolour", "A watercolour illustration with thin brown ink lines: a quiet store"), ("moss-turbo", "两个人在店里", "A watercolour illustration with thin brown ink lines: 两个人在店里"),
                ("moss-turbo", "照片，两个人在店里", "A photograph: "),
            ):
                with self.subTest(idea, model=model):
                    drawing.draw(self.page, {"idea": idea, "card": desk.CARD, "model": model, "sheet": made["sheet"]})
                    self.assertTrue((said := sheets.read(self.chat, made["sheet"]).version().prompt).startswith(begins), said)
            drawing.draw(self.page, {"idea": "a store", "prompt": "my own words", "written_by": "an AI", "card": desk.CARD, "sheet": made["sheet"]})
            self.assertEqual(sheets.read(self.chat, made["sheet"]).version().prompt, "my own words")

    def test_a_painting_in_the_scene_is_no_way_of_drawing_it(self) -> None:
        for idea in ("墙上挂着一幅油画，两个人在看", "a girl holding a photograph of her mother", "she reads a comic", "水彩笔放在桌上", "昔の写真を持つ少女"):
            with self.subTest(idea):
                self.assertEqual((ways.of(idea), ways.of(idea, dressed=True)), (ways.USUAL, ""))
        self.assertEqual(ways.of("a cat", ["two cats", "An oil painting. A cat on a chair."]), "An oil painting with visible brush strokes")

    def test_each_model_keeps_to_the_stage_with_a_strength_of_its_own(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        card = shelf.card(desk.CARD)
        for choice in card.choices:
            with self.subTest(choice.id):
                tested = {"anima": 0.8, "moss-turbo": 0.5}.get(choice.id, card.settings({}, choice)["strength"])
                graph = card.graph(choice, {})
                self.assertEqual({node["inputs"]["strength"] for node in graph.values() if "strength" in node["inputs"]}, {tested}, "the graph as it lies there")
        opened = desk.open_stage(self.page, made["sheet"]).result
        self.assertEqual({one["id"]: one["strength"] for one in opened["models"]}, {"anima": 0.8, "moss-turbo": 0.5})
        with mock.patch.object(drawing, "missing", return_value=[]), mock.patch.object(jobs, "start"):
            drawing.draw(self.page, {"idea": "a store", "card": desk.CARD, "model": "anima", "sheet": made["sheet"]}, ())
            for model, value in (("moss-turbo", 0.5), ("anima", 0.8)):
                ruler = next(knob for knob in knobs.knobs_of(self.page, made["sheet"], desk.CARD, model).result["knobs"] if knob["id"] == "strength")
                self.assertEqual(ruler["tested"], value, "the ruler of the editor")
                drawing.draw(self.page, {"idea": "a store", "card": desk.CARD, "model": model, "sheet": made["sheet"]}, ())
                self.assertEqual(sheets.read(self.chat, made["sheet"]).version().settings["strength"], value)
            drawing.draw(self.page, {"idea": "a store", "card": desk.CARD, "model": "anima", "sheet": made["sheet"], "settings": {"strength": 0.65}}, ("strength",))
            drawing.draw(self.page, {"idea": "a store", "card": desk.CARD, "model": "moss-turbo", "sheet": made["sheet"]}, ("strength",))
            self.assertEqual(sheets.read(self.chat, made["sheet"]).version().settings["strength"], 0.65, "what the person set goes along")

    def test_who_has_the_fast_moss_draws_with_it_and_nobody_is_sent_for_it(self) -> None:
        with mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64)):
            for here, wanted in ((("anima-stage", "moss-turbo-stage"), "moss-turbo"), (("anima-stage",), "anima"), ((), "anima"), (("anima-stage", "moss-stage"), "anima")):
                with self.subTest(here), mock.patch.object(choosing, "missing", side_effect=lambda call, model, known=None, here=here: [] if model in here else [1]):
                    opened = desk.open_stage(self.page).result
                    self.assertEqual((opened["model"], opened["strength"]["value"]), (wanted, {"anima": 0.8, "moss-turbo": 0.5}[wanted]))

    def test_a_moved_camera_changes_the_words_of_a_person_but_not_those_of_an_ai(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        with mock.patch.object(drawing, "missing", return_value=[]), mock.patch.object(jobs, "start"):
            for words, expected in (({}, "from above"), ({"prompt": "my own words", "written_by": "an AI"}, "my own words")):
                drawing.draw(self.page, {"idea": "a shop", "card": desk.CARD, "model": "anima", "sheet": made["sheet"], **words})
                desk.set_stage(self.chat, {"camera": {"height": 3.5 if not words else 1}}, made["sheet"])
                drawing.draw(self.page, {"idea": "a shop", "card": desk.CARD, "sheet": made["sheet"], "settings": {}})
                self.assertIn(expected, sheets.read(self.chat, made["sheet"]).version().prompt)

    def test_light_that_comes_through_a_window_is_said(self) -> None:
        room = [{"name": "her", "shape": "figure"}, {"name": "side", "shape": "wall", "at": [-1.4, 0], "turn": 90, "window": [1.2, 1.2, 0.9]}]
        for lamp, said in (({"comes_from": "left", "height": 12}, True), ({"comes_from": "left", "height": 70}, False), ({"comes_from": "right", "height": 12}, False)):
            with self.subTest(lamp):
                told = desk.set_stage(self.chat, {"things": room, "lamp": lamp}).result["say_in_prompt"]
                self.assertEqual("through a window" in told, said, told)

    def test_the_page_offers_the_quick_twin_and_keeps_the_slow_one_that_drew(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        self.assertEqual([one["id"] for one in desk.open_stage(self.page, made["sheet"]).result["models"]], ["anima", "moss-turbo"])
        with mock.patch.object(choosing, "missing", side_effect=lambda call, model, known=None: [1] if model == "moss-stage" else [1, 2]):
            self.assertEqual([one["id"] for one in desk.open_stage(self.page, made["sheet"]).result["models"]], ["anima", "moss"], "its painter lies here")
        sheets.add(self.chat, made["sheet"], card=desk.CARD, choice="moss", source="v1", state="done", settings={"stage": made["stage"]})
        self.assertIn("moss", [one["id"] for one in desk.open_stage(self.page, made["sheet"]).result["models"]])

    def test_a_pose_from_a_picture_goes_onto_the_stage(self) -> None:
        made = desk.set_stage(self.chat, COUNTER).result
        joints = scene.read({"things": [{"shape": "figure", "pose": "wave"}]}).things[0].turns
        with mock.patch.object(posing, "taken", side_effect=[None, {"joints": joints, "turn": 20, "sits": False, "sure": 1}]):
            waiting = desk.take_pose(self.chat, "somebody.jpg", "guest", made["sheet"])
            self.assertEqual((waiting.result, waiting.next.do, waiting.next.given["person"]), ({"ready": False}, "take_pose", "guest"))
            after = desk.take_pose(self.chat, "somebody.jpg", "guest", made["sheet"]).result["stage"]["things"][2]
        self.assertEqual((after["pose"], after["joints"]["right_arm"], after["at"]), ("stand", joints["right_arm"], [0.15, -0.75]))

    def test_an_ai_that_can_only_chat_sets_the_stage(self) -> None:
        letter = letters.write_stage_letter(self.page, "two at a counter", {}, "anima").result["letter"]
        for word in ("two at a counter", "stage.things", "stage.camera", "Nothing stands on it yet", "STAGE:"):
            self.assertIn(word, letter)
        for word in ("do_more", "see_stage", "{idea}", "{how}"):
            self.assertNotIn(word, letter)
        answer = f"Here it is!\n**STAGE:**\n```json\n{json.dumps(COUNTER, indent=1)}\n```\n\n**PROMPT:** two people at a counter\nBY: a chat"
        taken = letters.take_stage_answer(self.page, answer, "two at a counter").result
        self.assertEqual((taken["prompt"], taken["written_by"]), ("two people at a counter", "a chat"))
        stage = desk.stage_of(sheets.read(self.chat, taken["sheet"]))
        self.assertEqual(stage.told(), scene.read(COUNTER).told())
        changed = letters.take_stage_answer(self.page, 'STAGE: {“camera”: {“height”: 0.4}}', stage=stage.told(), sheet=taken["sheet"]).result
        after = desk.stage_of(sheets.read(self.chat, changed["sheet"]))
        self.assertEqual((after.camera.height, len(after.things), changed["version"]), (0.4, 3, "v2"))

    def test_an_answer_without_a_stage_says_so(self) -> None:
        for answer, code in (("I would love to help!", "answer_empty"), ("STAGE: {things: broken", "stage_not_read"), ("STAGE:\nBY: x", "answer_empty")):
            with self.subTest(answer), self.assertRaises(Trouble) as raised:
                letters.take_stage_answer(self.page, answer)
            self.assertEqual(raised.exception.code, code)

    def test_a_terminal_reads_its_own_names(self) -> None:
        card = shelf.card(desk.CARD)
        self.assertIn('do_more(what="set_stage"', shelf.told(self.chat, card)["how"])
        how = shelf.told(call(self.folder, "shell"), card)["how"]
        self.assertIn('First set the stage: set_stage {"stage": {...}, "idea": "..."}. You get', how)
        self.assertNotIn("_more(", how)

    def test_a_sheet_without_a_stage_offers_one(self) -> None:
        paper = sheets.new(self.chat, "x")
        self.assertEqual(desk.see_stage(self.chat, paper.id).result, {"stage": "none yet"})
        with self.assertRaises(Trouble) as raised:
            drawing.draw(self.page, {"idea": "x", "card": desk.CARD, "sheet": paper.id})
        repair = raised.exception.repairs[0]
        self.assertTrue(operations.run(repair.do, repair.given, self.chat)["ok"])


if __name__ == "__main__":
    unittest.main()
