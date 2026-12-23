# solid: a drawn thing becomes a 3D model

One picture of one thing becomes one closed model with its colours. It turns under the hand on the page, is saved as GLB or STL, gets bones, goes to Blender and comes back, and stands on the stage, so that a new picture can be drawn from any of its sides.

| File | Holds |
|---|---|
| `glb.py` | GLB files, read and written with numpy; `Solid`, the thing itself |
| `form.py` | foot, size in centimetres, whether it is closed, STL, bending at the bones |
| `bones.py` | which bone is what, and the poses of the stage for them |
| `drawing.py` | the cover, any side of it, the first sight while it is being made |
| `keeping.py` | finds a model by its file or its sheet |
| `nodes.py` | first sight, keep, open |
| `desk.py`, `in_blender.py` | the operations; the second runs inside Blender |
| `made.py` | a small jug for tests |
| `../desk/page/turntable/` | the thing under the hand: `turntable.js` the hand and the light, `glb.js` the file, `mount.js` its place on the page |
| `../cards/make_it_solid/`, `../cards/give_it_bones/` | the two cards |

The picture is drawn by the stage: `stage/pictures.py` on the processor and `desk/page/stage/draw.js` in the browser, both with `painted`. There is no second renderer.

## A thing on the stage

`{"name": "boat", "of": "k7dq", "size": 0.4}` puts the model of the sheet `k7dq` there. Without a size nothing is smaller than a metre, because the light and the shadow of a stage are made for people. `draw_from_here` does this for the page with the place one looks from and the lamp.

## What bites

- Every GLB the desk keeps was written by `glb.py`: one surface, at most three pictures, no turns above the bones. `glb.js` reads only such files. Whatever comes from elsewhere is read by `glb.py` and written again.
- Where one stands at first is in `drawing.py` and in `turntable.js`, or the cover jumps when the model opens. The bending is in `form.py` and in `glb.js`. Change both.
- Colours cut the skin open along seams. `welded` closes them before anything is counted or printed.
- STL has no unit. It is written in millimetres with z up, as slicers expect.
- Without a cut-out the background becomes flat panels, so the graph always cuts out first.
- A flat drawing holds no depth for an eyeball. Faces of drawn people come out blank.
