from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.cards import shelf, timing
from underlight.hub import Trouble, sheets, texts
from underlight.hub.call import Call
from underlight.hub.places import Places
from underlight.solid import bones, desk, drawing, form, glb, keeping, likeness, made
from underlight.stage import blending, scene
from underlight.stage import desk as stage_desk
from underlight.stage.setting import figure_in


ADDS = """
import bpy
bpy.ops.mesh.primitive_cube_add(size=0.1, location=(0.3, 0, 0.05))
green = bpy.data.materials.new("green")
green.use_nodes = True
green.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02, 0.6, 0.05, 1)
bpy.context.object.data.materials.append(green)
bpy.ops.wm.save_mainfile()
"""


def ball(high: int = 24, around: int = 32) -> glb.Solid:
    """Closed, but cut open along one seam for its colours, as every coloured thing is."""
    down, turn = np.meshgrid(np.linspace(0, np.pi, high), np.linspace(0, 2 * np.pi, around + 1), indexing="ij")
    points = np.stack([np.sin(down) * np.cos(turn), 1 + np.cos(down), np.sin(down) * np.sin(turn)], -1).reshape(-1, 3)
    points[np.arange(high) * (around + 1) + around] = points[np.arange(high) * (around + 1)]
    row, step = (grid.ravel() for grid in np.meshgrid(range(high - 1), range(around), indexing="ij"))
    here, under = row * (around + 1) + step, (row + 1) * (around + 1) + step
    return glb.Solid(points, np.concatenate([np.stack([here, here + 1, under], 1), np.stack([here + 1, under + 1, under], 1)]))


def person() -> glb.Solid:
    """Bones with Mixamo's names where a standing figure has its joints, and a point of skin on each."""
    figure = figure_in("stand")
    straight = type(figure)("woman", 1.7, {})
    order = [("Hips", "hips", ""), ("Spine", "waist", "Hips"), ("Spine1", "chest", "Spine"), ("Neck", "neck", "Spine1"), ("Head", "head", "Neck")]
    for side in ("Left", "Right"):
        order += [(f"{side}{name}", f"{side.lower()}_{joint}", before if before in ("Hips", "Spine1") else f"{side}{before}") for name, joint, before in (("Arm", "arm", "Spine1"), ("ForeArm", "elbow", "Arm"), ("Hand", "hand", "ForeArm"), ("UpLeg", "leg", "Hips"), ("Leg", "knee", "UpLeg"), ("Foot", "foot", "Leg"))]
    numbers = {name: number for number, (name, *_) in enumerate(order)}
    places = np.array([straight.places[joint] for _, joint, _ in order])
    lift = -places[:, 1].min()
    places[:, 1] += lift
    rests = np.tile(np.eye(4), (len(order), 1, 1))
    rests[:, :3, 3] = -places
    skeleton = tuple(glb.Bone(f"mixamorig:{name}", numbers.get(before, -1), tuple((places[n] - (places[numbers[before]] if before else 0)).tolist())) for n, (name, _, before) in enumerate(order))
    held_by = np.zeros((len(order), 4), int)
    held_by[:, 0] = range(len(order))
    held = np.tile((1.0, 0, 0, 0), (len(order), 1)).astype(np.float32)
    return glb.Solid(places, np.array([[0, 1, 2], [2, 3, 4]]), np.tile((0, 0, 1.0), (len(order), 1)), bones=skeleton, held_by=held_by, held=held, rests=rests)


def upwards(solid: glb.Solid) -> glb.Solid:
    """The same bones named from the last to the first."""
    last = len(solid.bones) - 1
    return replace(solid, bones=tuple(replace(bone, before=last - bone.before if bone.before >= 0 else -1) for bone in solid.bones[::-1]), rests=solid.rests[::-1], held_by=np.where(solid.held > 0, last - solid.held_by, 0))


def under_a_scale(raw: bytes, times: float) -> bytes:
    """The same thing as other programs write it: its bones hang on a node with a scale and are told in the measure below it."""
    document, data = glb._parts(raw)
    first = [bone for bone in document["skins"][0]["joints"] if bone in document["scenes"][0]["nodes"]]
    for bone in document["skins"][0]["joints"]:
        document["nodes"][bone]["translation"] = [value / times for value in document["nodes"][bone]["translation"]]
    document["nodes"].append({"name": "Armature", "scale": [times] * 3, "children": first})
    document["scenes"][0]["nodes"] = [*(node for node in document["scenes"][0]["nodes"] if node not in first), len(document["nodes"]) - 1]
    lies = document["bufferViews"][document["accessors"][document["skins"][0]["inverseBindMatrices"]]["bufferView"]]
    rests = np.frombuffer(data, "<f4", lies["byteLength"] // 4, lies["byteOffset"]).reshape(-1, 4, 4) * np.float32([1 / times] * 3 + [1])
    return glb._whole(document, data[: lies["byteOffset"]] + rests.astype("<f4").tobytes() + data[lies["byteOffset"] + lies["byteLength"] :])


def beside(raw: bytes, other: bytes, on: str = "") -> bytes:
    """Two files in one: the second thing hangs on a node of the first, or stands free. When both have bones, its skin is bound to those of the first with the same names."""
    (one, data), (two, more) = glb._parts(raw), glb._parts(other)
    views, values = len(one["bufferViews"]), len(one["accessors"])
    one["bufferViews"] += [{**view, "byteOffset": view["byteOffset"] + len(data)} for view in two["bufferViews"]]
    one["accessors"] += [{**told, "bufferView": told["bufferView"] + views} for told in two["accessors"]]
    part = two["meshes"][0]["primitives"][0]
    one["meshes"].append({"primitives": [{"attributes": {name: number + values for name, number in part["attributes"].items()}, "indices": part["indices"] + values, "material": 0}]})
    known = {node["name"]: number for number, node in enumerate(one["nodes"])}
    one["nodes"].append({"name": "more", "mesh": 1, **({"skin": 1} if "skins" in two else {})})
    if "skins" in two:
        one["skins"].append({"joints": [known[two["nodes"][joint]["name"]] for joint in two["skins"][0]["joints"]], "inverseBindMatrices": two["skins"][0]["inverseBindMatrices"] + values})
    (one["nodes"][known[on]].setdefault("children", []) if on else one["scenes"][0]["nodes"]).append(len(one["nodes"]) - 1)
    return glb._whole(one, data + more)


class Files(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        output = mock.patch.object(keeping, "_output", return_value=self.folder)
        output.start()
        self.addCleanup(output.stop)
        self.jug = form.standing(form.with_looks(made.jug()), 24)
        glb.write(self.jug, self.folder / "jug.glb", "jug")

    def test_a_coarser_thing_is_expected_sooner(self) -> None:
        card = shelf.card("make_it_solid")
        coarse, fine = (timing.work(card, card.choices[0], [{"detail": detail}]) for detail in (1024, 1536))
        self.assertEqual((round(76 * fine), 22 < 76 * coarse < 32), (76, True))

    def test_a_file_comes_back_as_it_was_written(self) -> None:
        bent = form.standing(form.with_looks(made.with_bones(made.jug())), 24)
        glb.write(bent, self.folder / "bent.glb", "jug")
        back = glb.read(self.folder / "bent.glb")
        np.testing.assert_allclose(back.points, bent.points, atol=1e-6)
        np.testing.assert_array_equal(back.faces, bent.faces)
        np.testing.assert_allclose(back.spots, bent.spots, atol=1e-6)
        np.testing.assert_allclose(back.rests, bent.rests, atol=1e-6)
        self.assertEqual([(bone.name, bone.before) for bone in back.bones], [("low", -1), ("high", 0)])
        self.assertLess(np.abs(back.skins["colour"].astype(int) - bent.skins["colour"]).mean(), 4)

    def test_bones_under_a_scale_are_as_long_as_they_look(self) -> None:
        """Figures of Mixamo hang on a hundredth in Blender, and whoever makes one larger there gives its bones a scale."""
        her = person()
        turns = bones.turns(bones.poses(her)["wave"])
        for times in (0.01, 2.0):
            with self.subTest(times=times):
                came = glb.read(under_a_scale(glb.told(her, "her"), times))
                again = glb.read(glb.told(came, "her"))
                np.testing.assert_allclose(again.points, her.points, atol=1e-5)
                np.testing.assert_allclose([bone.place for bone in came.bones], [bone.place for bone in her.bones], atol=1e-5)
                np.testing.assert_allclose(form.posed(came, turns).points, form.posed(her, turns).points, atol=1e-5)

    def test_a_hat_without_bones_goes_with_the_one_it_hangs_on(self) -> None:
        her, hat = person(), form.with_looks(form.standing(ball(8, 12), 20))
        turns = bones.turns(bones.poses(her)["crouch"])
        head = [bone.name for bone in her.bones].index("mixamorig:Head")
        for on, stood in (("mixamorig:Head", her.points[head]), ("", np.zeros(3))):
            with self.subTest(on=on):
                came = glb.read(beside(glb.told(her, "her"), glb.told(hat, "hat"), on))
                mine, hers = ([int(np.linalg.norm(came.points - point, axis=1).argmin()) for point in points] for points in (hat.points + stood, her.points))
                np.testing.assert_allclose(came.points[mine], hat.points + stood, atol=1e-6)
                np.testing.assert_allclose(came.held.sum(1), 1, atol=1e-6)
                after = form.posed(came, turns).points
                np.testing.assert_allclose(np.linalg.norm(after[mine] - after[mine[40]], axis=1), np.linalg.norm(hat.points - hat.points[40], axis=1), atol=1e-6, err_msg="it is as large as before")
                if on:
                    np.testing.assert_allclose(np.linalg.norm(after[mine] - after[hers[head]], axis=1), np.linalg.norm(hat.points, axis=1), atol=1e-6)

    def test_every_skin_in_a_file_keeps_to_its_own_bones(self) -> None:
        her = person()
        turns = bones.turns(bones.poses(her)["sit"])
        came = glb.read(beside(glb.told(her, "her"), glb.told(replace(upwards(her), held=her.held / 2), "coat")))
        self.assertEqual(sorted(bone.name for bone in came.bones), sorted(bone.name for bone in her.bones))
        np.testing.assert_allclose(came.held.sum(1), 1, atol=1e-6)
        np.testing.assert_allclose(form.posed(came, turns).points, np.tile(form.posed(her, turns).points, (2, 1)), atol=1e-6)

    def test_a_file_whose_parts_hang_on_each_other_in_a_circle_is_refused(self) -> None:
        document, data = glb._parts(glb.told(self.jug, "thing"))
        document["nodes"][0]["children"] = [0]
        with self.assertRaises(glb.NotRead):
            glb.read(glb._whole(document, data))

    def test_a_broken_model_file_is_refused_with_its_reason(self) -> None:
        document, data = glb._parts(glb.told(self.jug, "thing"))

        def spoilt(spoil) -> bytes:
            copy = json.loads(json.dumps(document))
            spoil(copy)
            return glb._whole(copy, data)

        points = document["meshes"][0]["primitives"][0]["attributes"]["POSITION"]
        for name, raw in (
            ("half a text", b"glTF" + struct.pack("<II", 2, 24) + struct.pack("<I4s", 4, b"JSON") + b"{bad"),
            ("cut short", glb._whole(document, data)[:-100]),
            ("Draco", spoilt(lambda told: told.update(extensionsRequired=["KHR_draco_mesh_compression"]))),
            ("another file", spoilt(lambda told: told["buffers"][0].update(uri="thing.bin"))),
            ("no points", spoilt(lambda told: told["accessors"][points].update(count=0))),
            ("points that are not there", spoilt(lambda told: told["accessors"][points].update(count=3))),
        ):
            with self.subTest(name):
                (self.folder / "spoilt.glb").write_bytes(raw)
                with self.assertRaises(Trouble) as said:
                    keeping.kept("spoilt.glb")
                self.assertEqual(said.exception.code, "solid_not_read")
                if name in ("Draco", "another file"):
                    self.assertNotIn("text", said.exception.told("ja")["say"])

        with self.subTest("a huge picture"), mock.patch("PIL.Image.MAX_IMAGE_PIXELS", 1):
            (self.folder / "huge.glb").write_bytes(glb.told(self.jug, "thing"))
            with self.assertRaises(Trouble) as said:
                keeping.kept("huge.glb")
            self.assertEqual(said.exception.code, "solid_not_read")

    def test_another_name_changes_nothing_else(self) -> None:
        raw = (self.folder / "jug.glb").read_bytes()
        other = glb.named(raw, "水壶")
        self.assertIn("水壶 skin".encode(), other)
        self.assertEqual(glb.named(other, "jug"), raw)

    def test_only_a_model_below_the_output_folder_is_opened(self) -> None:
        for wanted in ("../jug.glb", "nothing.glb", str(self.folder.parent / "jug.glb"), "jug.png"):
            with self.subTest(wanted), self.assertRaises(Trouble) as said:
                keeping.kept(wanted)
            self.assertEqual(said.exception.code, "solid_gone")
        (self.folder / "broken.glb").write_bytes(b"glTF" + b"\0" * 40)
        with self.assertRaises(Trouble) as said:
            keeping.kept("broken.glb")
        self.assertEqual(said.exception.code, "solid_not_read")

    def test_it_is_drawn_in_its_own_colours_and_stands_on_the_floor(self) -> None:
        seen = drawing.shown("jug.glb", size=(256, 256)).astype(int)
        blue, red = seen[..., 2] - seen[..., 0], seen[..., 0] - seen[..., 2]
        self.assertGreater((blue > 40).mean(), 0.05)
        self.assertGreater((red > 60).mean(), 0.01)
        middle = np.flatnonzero((red > 60).any(0)).mean()
        self.assertGreater(middle, 140, "the handle is on its right, seen from the front")
        behind = drawing.shown("jug.glb", drawing.stand("jug.glb", 180), (256, 256)).astype(int)
        self.assertLess(np.flatnonzero((behind[..., 0] - behind[..., 2] > 60).any(0)).mean(), 116)

    def test_on_a_stage_it_is_a_metre_high_or_as_large_as_wanted(self) -> None:
        stage = scene.read({"things": [{"name": "jug", "of": "jug.glb"}, {"name": "small", "of": "jug.glb", "size": 0.24, "at": [2, 0]}]})
        self.assertAlmostEqual(max(stage.thing("jug").size), 1, 2)
        self.assertAlmostEqual(max(stage.thing("small").size), 0.24, 2)
        self.assertEqual(scene.read(stage.told()), stage)

    def test_what_was_saved_in_blender_while_nobody_listened_is_noticed(self) -> None:
        file = self.folder / "solid-abcd.blend"
        self.assertFalse(blending.changed_there(file))
        file.write_bytes(b"one")
        blending.seen_there(file)
        self.assertFalse(blending.changed_there(file))
        os.utime(file, ns=(1, 1))
        self.assertTrue(blending.changed_there(file))

    def test_blender_takes_it_and_gives_it_back(self) -> None:
        if not blending.find():
            self.skipTest("Blender is not on this computer")
        from underlight.solid.desk import into_blender, out_of_blender

        into_blender(self.folder / "jug.glb", self.folder / "jug.blend")
        out_of_blender(self.folder / "jug.blend", self.folder / "back.glb")
        back = keeping.kept("back.glb")
        np.testing.assert_allclose(back.size, self.jug.size, atol=1e-5)
        self.assertEqual(len(back.faces), len(self.jug.faces))
        self.assertIn("colour", back.skins)

    def test_what_was_added_in_blender_keeps_its_own_colour(self) -> None:
        if not blending.find():
            self.skipTest("Blender is not on this computer")
        from underlight.solid.desk import into_blender, out_of_blender

        into_blender(self.folder / "jug.glb", self.folder / "jug.blend")
        script = self.folder / "add.py"
        script.write_text(ADDS, encoding="utf-8")
        blending.run([str(self.folder / "jug.blend"), "--python", str(script)])
        out_of_blender(self.folder / "jug.blend", self.folder / "back.glb")
        back = glb.read(self.folder / "back.glb")
        glb.write(form.with_looks(back), self.folder / "again.glb")
        self.assertAlmostEqual(back.points[:, 0].max(), 0.35, 3)
        seen = drawing.shown("again.glb", size=(256, 256)).astype(int)
        self.assertGreater((seen[..., 1] - seen[..., [0, 2]].max(-1) > 60).mean(), 0.01, "the green box")
        self.assertGreater((seen[..., 2] - seen[..., 0] > 40).mean(), 0.02, "the blue stripes")


class Forms(unittest.TestCase):
    def test_it_stands_on_its_foot_in_the_wanted_size(self) -> None:
        stood = form.standing(ball(), 12)
        np.testing.assert_allclose([stood.points[:, 1].min(), stood.size.max(), stood.points[:, 0].max() + stood.points[:, 0].min()], [0, 0.12, 0], atol=1e-9)

    def test_seams_of_the_colours_are_no_openings_and_holes_are(self) -> None:
        whole = ball()
        self.assertEqual((form.facts(whole)["closed"], form.facts(whole)["parts"]), (True, 1))
        self.assertFalse(form.facts(replace(whole, faces=np.delete(whole.faces, 500, 0)))["closed"])
        turned_over = whole.faces.copy()
        turned_over[100] = turned_over[100][::-1]
        self.assertFalse(form.facts(replace(whole, faces=turned_over))["closed"])
        two = glb.Solid(np.concatenate([whole.points, whole.points + 5]), np.concatenate([whole.faces, whole.faces + len(whole.points)]))
        self.assertEqual(form.facts(two)["parts"], 2)

    def test_a_printer_gets_millimetres_with_z_up(self) -> None:
        body = form.stl(form.standing(ball(), 12))
        count = struct.unpack_from("<I", body, 80)[0]
        self.assertEqual(len(body), 84 + 50 * count)
        corners = np.frombuffer(body, np.dtype([("look", "<f4", 3), ("corners", "<f4", (3, 3)), ("extra", "<u2")]), count, 84)["corners"].astype(float)
        self.assertAlmostEqual(corners[..., 2].min(), 0, 3)
        self.assertAlmostEqual(corners[..., 2].max(), 120, 2)
        volume = np.einsum("ni,ni->n", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])).sum() / 6
        self.assertAlmostEqual(volume / (4 / 3 * np.pi * 60**3), 1, 1, "the faces look outward")

    def test_another_size_takes_the_bones_along(self) -> None:
        bent = form.sized(form.with_looks(made.with_bones(made.jug())), 50)
        turn = {"high": glb.turned((0, 0, np.sin(0.3), np.cos(0.3)))}
        before = form.with_looks(made.with_bones(made.jug()))
        np.testing.assert_allclose(form.posed(bent, turn).points, form.posed(before, turn).points * (0.5 / before.size.max()), atol=1e-6)


    def test_who_stands_on_two_legs_is_told_from_a_jug_and_a_table(self) -> None:
        def upright(*feet: tuple[float, float]) -> glb.Solid:
            post, body = ball(), ball()
            parts = [replace(post, points=(post.points - (0, 1, 0)) * (0.1, 0.5, 0.1) + (x, 0.5, z)) for x, z in feet] + [replace(body, points=(body.points - (0, 1, 0)) * (0.4, 0.6, 0.4) + (0, 1.4, 0))]
            count = np.cumsum([0, *(len(part.points) for part in parts)])
            return glb.Solid(np.concatenate([part.points for part in parts]), np.concatenate([part.faces + first for part, first in zip(parts, count)]))

        self.assertEqual(form.facts(upright((-0.2, 0), (0.2, 0)))["legs"], 2)
        # ComfyUI 0.49 ends itself when a node hands it a number of numpy's.
        self.assertEqual(json.loads(json.dumps(form.facts(upright((-0.2, 0), (0.2, 0)))))["legs"], 2)
        self.assertEqual(form.facts(upright((-0.2, -0.2), (0.2, -0.2), (-0.2, 0.2), (0.2, 0.2)))["legs"], 4)
        self.assertEqual(form.facts(upright((0, 0)))["legs"], 1)
        self.assertEqual(form.facts(form.with_looks(made.jug()))["legs"], 0)


class Likeness(unittest.TestCase):
    """A jug has a handle on one side only, so a picture of it tells from where it was seen."""

    def setUp(self) -> None:
        self.jug = form.with_looks(made.jug())

    def cut_out(self, turn: float, up: float) -> np.ndarray:
        cloud = likeness._cloud(self.jug)
        colour, there = likeness._seen(cloud, turn, up)
        large = np.kron(np.where(there[..., None], np.maximum(colour, 0.05), 0), np.ones((5, 5, 1)))
        return np.pad((large * 255).astype(np.uint8), ((40, 90), (130, 20), (0, 0)))

    def test_it_begins_from_the_side_the_picture_shows(self) -> None:
        for turn, up in ((40, 12), (285, 25)):
            with self.subTest(turn=turn):
                shown = likeness.like(self.jug, self.cut_out(turn, up)).shown
                self.assertLess(abs((shown["turn"] - turn + 180) % 360 - 180), 8)
                self.assertLess(abs(shown["up"] - up), 10)

    def test_its_colours_go_back_to_those_of_the_picture_and_keep_their_brightness(self) -> None:
        cut = self.cut_out(40, 12)
        faded = self.jug.skins["colour"].astype(float) @ np.array([[0.9, 0.1, 0], [0.1, 0.9, 0], [0.25, 0, 0.6]])
        worn = replace(self.jug, skins={"colour": faded.clip(0, 255).astype(np.uint8)})
        back = likeness.like(worn, cut).skins["colour"].astype(float)
        tint = lambda skin: skin / np.maximum(skin.sum(-1, keepdims=True), 1)  # noqa: E731
        true = tint(self.jug.skins["colour"].astype(float))
        self.assertLess(np.abs(tint(back) - true).mean(), np.abs(tint(faded) - true).mean() * 0.6)
        self.assertLess(np.abs(back @ likeness._BRIGHT - faded @ likeness._BRIGHT).mean(), 4)

    def test_specks_in_a_tint_the_picture_has_nowhere_take_one_it_has(self) -> None:
        cut = self.cut_out(40, 12)
        specked = self.jug.skins["colour"].copy()
        specked[::9, ::9] = (190, 90, 190)
        back = likeness.like(replace(self.jug, skins={"colour": specked}), cut).skins["colour"].astype(int)
        purple = back[::9, ::9]
        self.assertLess((np.minimum(purple[:, :, 0], purple[:, :, 2]) - purple[:, :, 1]).mean(), 40, "it was 100")

    def test_a_picture_of_something_else_changes_nothing(self) -> None:
        other = np.zeros((300, 300, 3), np.uint8)
        other[140:160, 20:280] = (40, 200, 40)
        after = likeness.like(self.jug, other, np.full((100, 100, 3), (200, 40, 40), np.uint8))
        self.assertIs(after.skins, self.jug.skins)
        self.assertEqual([*after.shown], ["ground"])

    def test_how_it_was_shown_lies_in_the_file(self) -> None:
        shown = {"turn": 300.0, "up": 5.0, "ground": [0.9, 0.7, 0.2]}
        self.assertEqual(glb.read(glb.told(form.sized(replace(self.jug, shown=shown), 30), "jug")).shown, shown)


class OnTheWay(unittest.TestCase):
    def test_what_is_there_so_far_can_be_made_out(self) -> None:
        cells = np.stack(np.meshgrid(*[np.arange(12)] * 3), -1).reshape(-1, 3)
        steps = cells[cells[:, 1] < 12 - cells[:, 0]]
        for name, seen in (("blocks", drawing.first_blocks(steps, 200)), ("form", drawing.first_sight(np.random.default_rng(0).normal(size=(200_000, 3)) * (0.3, 1, 0.3), 200))):
            with self.subTest(name):
                there = seen[..., 0] > 50
                self.assertTrue(0.08 < there.mean() < 0.7)
                self.assertFalse(there[0].any() or there[-1].any())
        there = drawing.first_blocks(steps, 200)[..., 0] > 50
        high = [np.flatnonzero(column).min() for column in there.T if column.any()]
        self.assertLess(high[len(high) // 4], high[-len(high) // 8], "the stairs go down to the right")


class Posed(unittest.TestCase):
    """A figure with joints on a sheet, and a jug without on another."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for patch in (mock.patch.object(keeping, "_output", return_value=self.folder), mock.patch.object(texts, "computers", return_value="en")):
            patch.start()
            self.addCleanup(patch.stop)
        self.call = Call("en", "chat", Places(self.folder / "pack", self.folder, self.folder / "user", self.folder / "input", self.folder, {}), mock.Mock())
        self.diver, self.jug = self.on_a_sheet("diver", form.sized(person(), 18)), self.on_a_sheet("jug", form.standing(form.with_looks(made.jug()), 24))

    def on_a_sheet(self, name: str, solid: glb.Solid) -> str:
        glb.write(solid, self.folder / f"{name}.glb", name)
        paper = sheets.new(self.call, name)
        sheets.add(self.call, paper.id, card="make_it_solid", choice="", idea=name, settings={}, state="done", picture=f"{name}.png", pieces=(sheets.Piece(f"{name}.png"), sheets.Piece(f"{name}.glb", "model", form.facts(solid))), width=64, height=64)
        return paper.id

    def staged(self, *things: dict, **more: object) -> dict:
        return stage_desk.set_stage(self.call, {"size": [256, 256], "things": [*things]}, **more).result

    def test_a_pose_asked_for_in_the_chat_stands_on_the_stage(self) -> None:
        there = self.staged({"name": "diver", "of": self.diver, "pose": "wave"})
        thing = there["stage"]["things"][0]
        self.assertEqual(thing["pose"], "wave")
        wanted = form.posed(keeping.kept("diver.glb"), bones.turns(bones.poses(keeping.kept("diver.glb"))["wave"]))
        np.testing.assert_allclose(np.array(thing["size"]) / thing["size"][1], wanted.size / wanted.size[1], atol=0.02)
        self.assertEqual(scene.read(there["stage"]).told(), there["stage"], "what was written down reads back the same")

    def test_another_pose_keeps_the_place_and_how_large_it_is(self) -> None:
        first = self.staged({"name": "diver", "of": self.diver, "size": 1.8, "at": [1, 0.5], "turn": 40})
        tall = keeping.kept("diver.glb")
        for pose in ("sit", "crouch", "straight"):
            there = self.staged({"name": "diver", "pose": pose}, sheet=first["sheet"])["stage"]["things"][0]
            self.assertEqual((there["at"], there["turn"], there.get("pose", "straight")), ([1, 0.5], 40, pose))
            now = keeping.kept(there["of"]).size[1] / tall.size[1]
            self.assertAlmostEqual(there["size"][1], 1.8 * now, 2)
        self.assertEqual(there["of"], first["stage"]["things"][0]["of"])
        np.testing.assert_allclose(there["size"][:2], first["stage"]["things"][0]["size"][:2], atol=0.003)
        moved = self.staged({"name": "diver", "of": self.diver, "pose": "sit"}, sheet=first["sheet"])
        self.assertEqual(self.staged({"name": "diver", "of": self.diver, "at": [0, 0]}, sheet=moved["sheet"])["stage"]["things"][0]["pose"], "sit")

    def test_a_size_is_that_of_the_figure_standing(self) -> None:
        sitting = self.staged({"name": "diver", "of": self.diver, "pose": "sit", "size": 1.8})["stage"]["things"][0]
        self.assertLess(sitting["size"][1], 1.6)

    def test_what_cannot_be_done_is_said_and_what_can(self) -> None:
        for given, code, known in (
            ({"name": "diver", "of": self.diver, "pose": "waving"}, "not_a_choice", "wave"),
            ({"name": "jug", "of": self.jug, "pose": "wave"}, "no_joints_here", self.jug),
            ({"name": "diver", "of": self.diver, "joints": {"left_arm": [90, 0, 0]}}, "stage_not_for_it", "pose"),
            ({"name": "crate", "shape": "box", "pose": "sit"}, "stage_not_for_it", "size"),
            ({"name": "crate", "shape": "box", "looks_at": "camera"}, "stage_not_for_it", "size"),
        ):
            with self.subTest(given), self.assertRaises(Trouble) as said:
                self.staged(given)
            told = said.exception.told("en")
            self.assertEqual(told["code"], code)
            self.assertIn(known, json.dumps(told))

    def test_a_save_that_cannot_be_read_lies_on_the_sheet_until_it_can(self) -> None:
        file = desk._blend(self.call, self.jug)
        file.parent.mkdir(parents=True)
        file.write_bytes(b"saved")
        with mock.patch.object(desk, "out_of_blender", side_effect=Trouble("blender_failed", detail="no Blender file")):
            with self.assertRaises(Trouble) as raised:
                desk.bring_solid_from_blender(self.call, self.jug)
        blending.did_not_come(self.call, self.jug, raised.exception)
        lies = sheets.read(self.call, self.jug).version()
        self.assertEqual((lies.state, [one["say"] for one in lies.trouble["repairs"]]), ("failed", ["Read it again"]))
        with mock.patch.object(desk, "out_of_blender", lambda saved, given: given.write_bytes((self.folder / "jug.glb").read_bytes())):
            came = desk.bring_solid_from_blender(self.call, self.jug).result["version"]
        self.assertEqual([(one.id, one.state) for one in sheets.read(self.call, self.jug).versions], [("v1", "done"), (came, "done")])

    def test_the_size_told_is_that_of_the_pose(self) -> None:
        seen = desk.see_solid(self.call, self.diver, pose="crouch").result["size"]
        self.assertEqual(seen, desk.save_solid(self.call, self.diver, folder=str(self.folder / "saved"), pose="crouch").result["size"])
        self.assertNotEqual(seen, desk.see_solid(self.call, self.diver).result["size"])


class Bones(unittest.TestCase):
    def test_poses_spare_what_a_made_skin_cannot_do(self) -> None:
        her = person()
        numbers = {bone.name.split(":")[1]: number for number, bone in enumerate(her.bones)}
        waves, crouches = (form.posed(her, bones.turns(bones.poses(her)[pose])).points for pose in ("wave", "crouch"))
        self.assertLess(waves[numbers["RightForeArm"], 1], waves[numbers["RightArm"], 1], "an elbow above the shoulder tears the armpit")
        self.assertAlmostEqual(crouches[numbers["LeftFoot"], 1], crouches[numbers["RightFoot"], 1], 2)
        for side in ("Left", "Right"):
            knee, hand, wrist = (crouches[numbers[side + limb]] for limb in ("Leg", "Hand", "ForeArm"))
            self.assertGreater(np.linalg.norm(hand - knee), 0.1 * her.size[1], side)

    def test_a_figure_takes_the_poses_of_the_stage(self) -> None:
        her = person()
        self.assertTrue(bones.bends(her))
        given = bones.poses(her)
        self.assertEqual([*given], [*bones.SHOWN])
        after = form.posed(her, bones.turns(given["wave"])).points
        numbers = {bone.name.split(":")[1]: number for number, bone in enumerate(her.bones)}
        wanted = bones._figure("wave").places
        for one, two, joints in (("RightArm", "RightForeArm", ("right_arm", "right_elbow")), ("RightForeArm", "RightHand", ("right_elbow", "right_hand")), ("LeftUpLeg", "LeftLeg", ("left_leg", "left_knee"))):
            way, meant = after[numbers[two]] - after[numbers[one]], wanted[joints[1]] - wanted[joints[0]]
            self.assertGreater(way @ meant / np.linalg.norm(way) / np.linalg.norm(meant), 0.999, one)
        self.assertGreater(after[numbers["RightHand"], 1], after[numbers["Head"], 1])

    def test_an_arm_without_a_hand_of_its_own_bends_at_the_elbow(self) -> None:
        her = person()
        numbers = {bone.name.split(":")[1]: number for number, bone in enumerate(her.bones)}
        left = [number for name, number in numbers.items() if not name.endswith("Hand")]
        now = {number: place for place, number in enumerate(left)}
        held_by = her.held_by.copy()
        for side in ("Left", "Right"):
            held_by[numbers[f"{side}Hand"], 0] = numbers[f"{side}ForeArm"]
        without = replace(her, bones=tuple(replace(her.bones[number], before=now.get(her.bones[number].before, -1)) for number in left), rests=her.rests[left], held_by=np.vectorize(now.get)(held_by))
        after = form.posed(without, bones.turns(bones.poses(without)["wave"])).points
        wanted = bones._figure("wave").places
        way, meant = after[numbers["RightHand"]] - after[numbers["RightForeArm"]], wanted["right_hand"] - wanted["right_elbow"]
        self.assertGreater(way @ meant / np.linalg.norm(way) / np.linalg.norm(meant), 0.999)

    def test_arms_that_are_named_one_joint_too_low_get_their_own_names(self) -> None:
        her = person()
        lower = {"Arm": "Shoulder", "ForeArm": "Arm", "Hand": "ForeArm"}

        def moved(name: str) -> str:
            side = next((side for side in ("Left", "Right") if f":{side}" in name), "")
            limb = name.split(f":{side}")[1] if side else ""
            return name.replace(limb, lower[limb]) if limb in lower else name

        wrong = replace(her, bones=tuple(replace(bone, name=moved(bone.name)) for bone in her.bones))
        self.assertIn("mixamorig:RightShoulder", [bone.name for bone in wrong.bones])
        self.assertEqual([bone.name for bone in bones.named(wrong).bones], [bone.name for bone in her.bones])
        self.assertIs(bones.named(her), her)
        numbers = {bone.name.split(":")[1]: number for number, bone in enumerate(wrong.bones)}
        close = wrong.rests.copy()
        for side in ("Left", "Right"):
            close[numbers[f"{side}Shoulder"], 0, 3] *= 0.2
        collar = replace(wrong, rests=close)
        self.assertIs(bones.named(collar), collar, "a joint beside the neck is a collar bone, and the paw has no joint")

    def test_a_sleeve_that_was_made_fast_to_the_side_leaves_no_flap(self) -> None:
        her = person()
        numbers = {bone.name.split(":")[1]: number for number, bone in enumerate(her.bones)}
        armpit = her.points[numbers["RightArm"]] - (0, 0.15, 0)
        row, column = (grid.ravel() for grid in np.mgrid[0:60, 0:60])
        corner = (row * 60 + column).reshape(60, 60)[:-1, :-1].ravel()
        cloth = armpit + np.stack([(column - 29.5) * -0.005, (row - 29.5) * 0.005, 0 * row], 1)
        held_by = np.zeros((len(cloth), 4), int)
        held_by[:, 0] = np.where(column > 29, numbers["RightArm"], numbers["Spine1"])
        fast = replace(her, points=np.concatenate([her.points, cloth]), looks=None, held_by=np.concatenate([her.held_by, held_by]), held=np.concatenate([her.held, np.tile((1.0, 0, 0, 0), (len(cloth), 1))]).astype(np.float32), faces=np.concatenate([np.stack([corner, corner + 1, corner + 60], 1), np.stack([corner + 1, corner + 61, corner + 60], 1)]) + len(her.points))
        turns = bones.turns(bones.poses(fast)["wave"])

        def longest(solid: glb.Solid) -> float:
            after = form.posed(solid, turns).points
            return float(np.linalg.norm(after[solid.faces[:, 0]] - after[solid.faces[:, 1]], axis=1).max())

        eased = bones.eased(fast)
        self.assertLess(longest(eased), longest(fast) / 4)
        np.testing.assert_allclose(eased.held.sum(1), 1, atol=1e-5)
        np.testing.assert_array_equal(eased.held_by[: len(her.points), 0], her.held_by[:, 0], "the rest of her stays as it was")

    def test_another_program_gets_the_pose_and_bones_that_still_bend(self) -> None:
        her = person()
        turns = bones.turns(bones.poses(her)["sit"])
        given = form.bending(her, turns)
        np.testing.assert_array_equal(given.points, her.points)
        self.assertEqual([bone.name for bone in given.bones], [bone.name for bone in her.bones])
        np.testing.assert_allclose(glb.read(glb.told(given, "her")).points, form.posed(her, turns).points, atol=1e-5)

    def test_a_file_may_name_its_bones_in_any_order(self) -> None:
        her = person()
        turns = bones.turns(bones.poses(her)["sit"])
        other = glb.read(glb.told(upwards(her), "her"))
        self.assertEqual(other.bones[0].before, 1, "a foot comes before its knee")
        np.testing.assert_allclose(other.rests[::-1], her.rests, atol=1e-6)
        np.testing.assert_allclose(form.posed(other, turns).points, form.posed(her, turns).points, atol=1e-6)
        np.testing.assert_allclose(glb.read(glb.told(form.bending(other, turns), "her")).points, form.posed(her, turns).points, atol=1e-5)
        self.assertEqual({name: turn.round(5).tolist() for name, turn in bones._turned(other, "sit").items()}, {name: turn.round(5).tolist() for name, turn in bones._turned(her, "sit").items()})

    def test_poses_hold_after_she_came_back_sitting(self) -> None:
        her = person()
        sat = glb.read(glb.told(form.bending(her, bones.turns(bones.poses(her)["sit"])), "her"))
        before, after = (form.posed(one, bones.turns(bones.poses(one)["walk"])).points for one in (her, sat))
        limbs = [n for n, bone in enumerate(her.bones) if any(part in bone.name for part in ("Arm", "Leg"))]
        np.testing.assert_allclose((after - after[0])[limbs], (before - before[0])[limbs], atol=0.09)

    def test_vroid_names_are_known_and_a_thing_without_legs_has_no_poses(self) -> None:
        her = person()
        vroid = {"Hips": "C_Hips", "Spine": "C_Spine", "Spine1": "C_Chest", "Neck": "C_Neck", "Head": "C_Head", "Arm": "UpperArm", "ForeArm": "LowerArm", "Hand": "Hand", "UpLeg": "UpperLeg", "Leg": "LowerLeg", "Foot": "Foot"}

        def named(name: str) -> str:
            name = name.split(":")[1]
            side = "L" if name.startswith("Left") else "R" if name.startswith("Right") else ""
            return f"J_Bip_{side}_{vroid[name.removeprefix('Left').removeprefix('Right')]}" if side else f"J_Bip_{vroid[name]}"

        self.assertTrue(bones.bends(replace(her, bones=tuple(replace(bone, name=named(bone.name)) for bone in her.bones))))
        self.assertEqual(bones.poses(made.with_bones(made.jug())), {})


if __name__ == "__main__":
    unittest.main()
