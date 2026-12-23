"""Runs inside Blender, started by `blender.py`: makes a scene of what it is given, or reads one back. It knows nothing of stages; both
sides speak in places and turns. Blender has z up and looks along y, so (x, y, z) of the stage is (x, -z, y) here.

    blender --background --factory-startup --python in_blender.py -- make given.json scene.blend
    blender --background --disable-autoexec scene.blend --python in_blender.py -- read told.json
"""
import json
import math
import sys

import bpy
from mathutils import Matrix, Vector

SIDE = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))


def place(given):
    return SIDE @ Vector(given)


def turn(given):
    """A turn of the stage, nine numbers row by row, as Blender takes it."""
    return SIDE @ Matrix([given[0:3], given[3:6], given[6:9]]) @ SIDE.transposed()


def told_turn(matrix):
    back = SIDE.transposed() @ matrix @ SIDE
    return [value for row in back for value in row]


def told_place(vector):
    return list(SIDE.transposed() @ vector)


def make(given, target):
    for one in [*bpy.data.objects]:
        bpy.data.objects.remove(one)
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = given["size"]
    grey = bpy.data.materials.new("grey")
    grey.diffuse_color = (0.55, 0.55, 0.55, 1)
    for thing in given["things"]:
        if "bones" in thing:
            somebody(scene, thing, grey)
        else:
            made = solid(scene, thing["name"], thing["points"], thing["faces"], grey, thing.get("round", False))
            made.location, made.rotation_euler = place(thing["foot"]), turn(thing["frame"]).to_euler()
            made["underlight"] = thing["name"]
    floor = solid(scene, "floor", [[-20, 0, 20], [20, 0, 20], [20, 0, -20], [-20, 0, -20]], [[0, 1, 2], [0, 2, 3]], grey, False)
    floor.location.z, floor.hide_select, floor["underlight"] = -0.001, True, ""
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.lens, camera.data.sensor_width, camera.data.sensor_fit = given["lens"], 36, "AUTO"
    camera.data.passepartout_alpha = 0.85
    right, up, ahead = (place(row) for row in given["view"])
    camera.matrix_world = Matrix((right, up, -ahead)).transposed().to_4x4()
    camera.location = place(given["eye"])
    sun = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "SUN"))
    scene.collection.objects.link(sun)
    sun.data.energy, sun.data.angle = given["strength"] * 5, math.radians(2)
    sun.rotation_euler = place(given["lamp"]).to_track_quat("Z", "Y").to_euler()
    sun.location = place(given["lamp"]) * 5
    scene["underlight"] = given["stage"]
    for area in (area for screen in bpy.data.screens for area in screen.areas if area.type == "VIEW_3D"):
        area.spaces.active.region_3d.view_perspective = "CAMERA"
        area.spaces.active.shading.light = "STUDIO"
        area.spaces.active.shading.show_shadows = True
    bpy.ops.wm.save_as_mainfile(filepath=target, compress=True)


def solid(scene, name, points, faces, material, smooth):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([place(point) for point in points], [], faces)
    mesh.materials.append(material)
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    made = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(made)
    return made


def somebody(scene, thing, material):
    skeleton = bpy.data.objects.new(thing["name"], bpy.data.armatures.new(thing["name"]))
    scene.collection.objects.link(skeleton)
    skeleton["underlight"], skeleton.show_in_front = thing["name"], True
    skeleton.location, skeleton.rotation_euler = place(thing["foot"]), turn(thing["frame"]).to_euler()
    bpy.context.view_layer.objects.active = skeleton
    bpy.ops.object.mode_set(mode="EDIT")
    for bone in thing["bones"]:
        made = skeleton.data.edit_bones.new(bone["name"])
        made.head, made.tail = place(bone["from"]), place(bone["to"])
        made.parent = skeleton.data.edit_bones.get(bone["before"]) if bone["before"] else None
    bpy.ops.object.mode_set(mode="POSE")
    for bone in thing["bones"]:
        posed = skeleton.pose.bones[bone["name"]]
        posed.rotation_mode = "QUATERNION"
        stands = turn(bone["frame"]) @ posed.bone.matrix_local.to_3x3()
        posed.matrix = Matrix.Translation(place(bone["place"])) @ stands.to_4x4()
        bpy.context.view_layer.update()
    bpy.ops.object.mode_set(mode="OBJECT")
    skin = solid(scene, f"{thing['name']} skin", thing["points"], thing["faces"], material, True)
    skin.parent, skin.hide_select = skeleton, True
    skin["underlight"] = ""
    for name, weights in thing["weights"].items():
        group = skin.vertex_groups.new(name=name)
        for weight, points in weights:
            group.add(points, weight, "REPLACE")
    skin.modifiers.new("bones", "ARMATURE").object = skeleton


def read(target):
    scene, things = bpy.context.scene, []
    bpy.context.view_layer.update()
    for one in scene.objects:
        known = one.get("underlight")
        if known == "" or one.type not in ("MESH", "ARMATURE") or one.hide_render or known is None and (one.type != "MESH" or one.parent):
            continue
        where, spun, scale = one.matrix_world.decompose()
        thing = {"name": known or one.name, "new": known is None, "foot": told_place(where), "frame": told_turn(spun.to_matrix()), "scale": [scale.x, scale.z, scale.y]}
        if one.type == "ARMATURE":
            thing["frames"] = {bone.name: told_turn(bone.matrix.to_3x3().normalized() @ bone.bone.matrix_local.to_3x3().inverted()) for bone in one.pose.bones}
        elif known is None:
            corners = [one.matrix_world @ Vector(corner) for corner in one.bound_box]
            low, high = (Vector(map(pick, zip(*corners))) for pick in (min, max))
            size, kind = one.dimensions, one.data.name.lower()
            thing |= {"shape": "ball" if "sphere" in kind else "cylinder" if "cylinder" in kind else "box", "size": [size.x, size.z, size.y], "foot": told_place(Vector(((low.x + high.x) / 2, (low.y + high.y) / 2, low.z)))}
        things.append(thing)
    camera = scene.camera
    lamp = next((one for one in scene.objects if one.type == "LIGHT"), None)
    told = {
        "stage": scene.get("underlight", ""), "size": [scene.render.resolution_x, scene.render.resolution_y], "things": things,
        "camera": camera and {"eye": told_place(camera.matrix_world.translation), "ahead": told_place(-camera.matrix_world.col[2].to_3d()), "lens": camera.data.lens},
        "lamp": lamp and {"way": told_place(lamp.matrix_world.col[2].to_3d() if lamp.data.type == "SUN" else lamp.matrix_world.translation), "strength": lamp.data.energy / 5 if lamp.data.type == "SUN" else None},
    }
    with open(target, "w", encoding="utf-8") as file:
        json.dump(told, file)


given = sys.argv[sys.argv.index("--") + 1:]
if given[0] == "make":
    with open(given[1], encoding="utf-8") as file:
        make(json.load(file), given[2])
else:
    read(given[1])
