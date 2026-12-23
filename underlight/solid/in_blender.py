"""Runs inside Blender, started by `desk.py`: takes in a GLB file and saves it as a Blender file, or writes such a file out as GLB again.

    blender --background --factory-startup --python in_blender.py -- take thing.glb thing.blend
    blender --background --disable-autoexec thing.blend --python in_blender.py -- give thing.glb
"""
import sys

import bpy


def take(source, target):
    for one in [*bpy.data.objects]:
        bpy.data.objects.remove(one)
    bpy.ops.import_scene.gltf(filepath=source)
    bpy.context.scene.unit_settings.length_unit = "CENTIMETERS"
    longest = max((max(one.dimensions) for one in bpy.context.scene.objects if one.type == "MESH"), default=1)
    for space in (area.spaces.active for screen in bpy.data.screens for area in screen.areas if area.type == "VIEW_3D"):
        space.shading.type, space.clip_start = "MATERIAL", longest / 1000
        space.region_3d.view_distance = longest * 2.2
        space.region_3d.view_location = (0, 0, longest / 3)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=target, compress=True)


def give(target):
    bpy.ops.export_scene.gltf(filepath=target, export_format="GLB", use_visible=True, export_animations=False, export_rest_position_armature=False, export_apply=not any(one.type == "ARMATURE" for one in bpy.context.scene.objects))


given = sys.argv[sys.argv.index("--") + 1:]
if given[0] == "take":
    take(*given[1:])
else:
    give(given[1])
