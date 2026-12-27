# solid: a drawn thing becomes a 3D model

One picture of one thing becomes one closed model with its colours. It turns under the hand on the page, is saved as GLB or STL, gets bones, goes to Blender and comes back, and stands on the stage, so that a new picture can be drawn from any of its sides.

| File | Holds |
|---|---|
| `glb.py` | GLB files, read and written with numpy; `Solid`, the thing itself |
| `form.py` | foot, size in centimetres, whether it is closed, how many legs, STL, bending at the bones |
| `likeness.py` | from which side the picture showed it, the colours of the picture, the ground it stood on |
| `bones.py` | which bone is what, the skin around raised arms, and the poses of the stage for them |
| `drawing.py` | the cover, any side of it, the first sight while it is being made |
| `keeping.py` | finds a model by its file or its sheet |
| `nodes.py` | first sight, like in the picture, keep, open |
| `desk.py`, `in_blender.py` | the operations; the second runs inside Blender |
| `made.py` | a small jug for tests |
| `../desk/page/turntable/` | the thing under the hand: `turntable.js` the hand and the light, `glb.js` the file, `mount.js` its place on the page |
| `../cards/make_it_solid/`, `../cards/give_it_bones/` | the two cards |

The picture is drawn by the stage: `stage/pictures.py` on the processor and `desk/page/stage/draw.js` in the browser, both with `painted`. There is no second renderer.

## A thing on the stage

`{"name": "boat", "of": "k7dq", "size": 0.4}` puts the model of the sheet `k7dq` there. Without a size nothing is smaller than a metre, because the light and the shadow of a stage are made for people. One with joints takes a `"pose"` as well (`in_pose` in `keeping.py`): the stage then holds a file frozen in it, `<name>.<pose>-<mark>.glb`, whose mark changes when the pose does. A size of one number is that of the thing as it was made, so somebody who sits down does not grow. `draw_from_here` does this for the page with the place one looks from and the lamp. It makes no sheet: one of its own begins when something on the stage is moved or drawn, and leaving the stage leads back to the model.

## How long it takes

On an RTX 5080 with 16 GB, in one job with the model loaded: 60 to 76 s for a model at `detail` 1536 with 100000 faces, 9 to 10 s for joints. As runs of their own at `detail` 1024 with 20000 faces: 44 s and then 23 s for a small doll, 5.6 s and then 4.4 s for its joints. A whole street scene with a bus at 1536 took 372 s: each step of the form took 9.4 s where one of the doll takes 0.2 s. The first model of a day takes about two minutes, loading included. All in all 14.3 GB of the card were in use at the peak. Smaller cards were not tried yet, so `smallest_card` is 16 in both cards.

## What bites

- Every GLB the desk keeps was written by `glb.py`: one surface, at most three pictures, no turns above the bones. `glb.js` reads only such files. Whatever comes from elsewhere is read by `glb.py` and written again.
- Where one stands at first, how near, the lamp and the ground are in `drawing.py` and in `turntable.js`, or the cover jumps when the model opens. The bending is in `form.py` and in `glb.js`. Change both.
- TRELLIS.2 turns a thing any way it likes and lets red drift to orange. `likeness.py` tries the thing from all sides against the cut-out; with less than 1.15 of 2 in common it concludes nothing. Where the picture shows nothing the texture model leaves specks in tints of its own; those are pulled to the nearest tint of the picture. `RemeshMesh` drops loose pieces below 8 percent of the largest. What it found is `shown`, in the extras of the GLB and in the facts, and goes along into another size, a pose, bones and Blender.
- SkinTokens names an arm with three joints one joint too low: its shoulder is called collar bone, its elbow upper arm. `bones.named` puts that right in the file, so Unity and Blender get it right too. An arm without a joint for its hand bends towards the middle of its skin.
- A sleeve that touches the side is one skin with it, and the bones change there from one point to the next. `bones.eased` spreads that over the neighbourhood, or a flap hangs from the raised arm to the belt. The armpit itself was never seen by anyone and tears when the upper arm goes above the shoulder, so `_GENTLER` in `bones.py` waves with a low elbow and crouches on both feet with the hands before the knees. What stays is said on the page beside the pose: `FLAWS` in `mount.js`.
- Bones know nothing of each other's skin. In `crouch` the trousers of somebody with a coat over the hips come through its hem.
- A posed GLB keeps its rest in the inverse bind matrices and has the pose in its nodes, so that Blender opens it posed and it bends on. `glb.py` works such a pose into the skin when it reads the file.
- `solid-<sheet>.seen` beside the Blender file says which save was taken. A newer one is offered on the page and is never written over (`stage/blending.py`).
- Joints are offered in the head only for something upright on two legs. The card in the envelope takes everything.
- Colours cut the skin open along seams. `welded` closes them before anything is counted or printed.
- STL has no unit. It is written in millimetres with z up, as slicers expect.
- Without a cut-out the background becomes flat panels, so the graph always cuts out first.
- A picture in flat colours holds no depth for an eyeball. Faces of people drawn that way come out blank; a toy with light and shadow on it kept its eyes.

This part alone makes a closed model of a thing in a picture and gives it bones.
Along come the page and the chat with Text to image, and what it leans on: `change`, `circle`, `drawings`, `export`, `finish`, `flats`, `keep`, `layers`, `moving`, `poster`, `stage`, `trace`.
`python cli.py take solid --into <ComfyUI>`
