# stage: set it up before it is drawn

Grey shapes, jointed people, one camera, one lamp. A person pushes them about on the page, an AI writes them down, Blender changes them, and all mean the same few lines of JSON. The card `set_the_stage` draws from it.

| File | Holds |
|---|---|
| `scene.py` | the stage as it is written down: read, checked and made whole here and nowhere else |
| `setting.py` | where everything stands: on the floor or on another thing, who sits on which edge, whose hand is where |
| `aiming.py`, `words.py` | camera and lamp in the words of somebody who takes photographs |
| `figure.py`, `body.json` | the joints, and the skin as rings around the bones |
| `poses.json` | poses, and pairs of them |
| `shapes.py` | everything that is no figure |
| `drawing.py`, `pictures.py` | the stage without a graphics card: grey, depth, bodies, one colour each, skeletons |
| `telling.py` | what one sees, in words, and what is probably not meant |
| `wording.py` | the sentences for the prompt: which way large things run and what lies on what |
| `ways.py`, `ways.json` | one way of drawing for the whole picture; a new one is a line with the words people have for it |
| `blending.py` | Blender on this computer: found, opened, heard when somebody saves there. A save that cannot be read lies on the sheet as a failed version until one can; `solid/` uses it too |
| `blender.py`, `in_blender.py` | the stage as a Blender file and back; the second runs inside Blender |
| `photo.py`, `posing.py`, `graphs/pose.json` | a pose out of a photograph or a drawing |
| `../desk/page/stage/` | the stage on the page: `stage.js` the hands on it, `panel.js` what lies beside it, `plan.js` the view from above, `places.js` where things land and new ones stand, `draw.js` WebGL and a plain way without |
| `desk.py`, `nodes.py` | the operations and the nodes |
| `letters.py`, `letter.md` | the stage for an AI that can only chat: what is copied into the chat, and its answer |

## The words

```json
{
 "format": 1,
 "size": [1216, 832],
 "camera": {"at": [0, 4.2], "height": 1.4, "lens": 35, "looks_at": [0, 0.95, 0]},
 "lamp": {"comes_from": -50, "height": 40, "strength": 0.75},
 "things": [
  {"name": "bench", "shape": "box", "at": [0, 0], "turn": 0, "size": [1.6, 0.45, 0.5]},
  {"name": "her", "shape": "figure", "at": [0, 0], "turn": 20, "on": "bench", "build": "woman", "height": 1.65, "pose": "sit_edge", "joints": {"left_arm": [30, 10, 0]}}
 ],
 "held": ["her", "camera.lens"]
}
```

A thing with `"of": "k7dq"` is the 3D model of that sheet (`solid/`); with joints it takes a `"pose"` too. What only people take, such as `joints`, is refused for anything else. Metres and degrees. x goes right, z comes towards the first viewer, `at` is `[x, z]`, `size` is `[width, height, depth]`. A turn of 0 looks along z, 90 along x. `lens` is in millimetres for a picture whose long side is 36 mm. `held` is what the person moved by hand.

Reading also takes wishes, and writes down what they come to: `on` without `at`, `faces`, `looks_at`, `left_hand_on` and the like for people; `from`, `distance`, `behind`, `shows` for the camera; directions in words. The list for an AI is `card.set_the_stage.how`.

## Another door into this room

A card of its own that begins with a certain stage adds no second room. `BEGINS` in `desk.py` holds those stages by name, and `open_stage(begins=...)` puts one up: `cards/pose_first` begins with one person near and the poses beside. `solid/` comes in with a model (`draw_from_here`).

- On the page: `setUp('', '', given)` of `desk/page/stage/mount.js`. `given` is what an operation of yours answers: `{**stage.opened(call, stage.read_stage({...})), "title": ...}`. With `"picked": "figure 1"` that person is in the hand at once: joints on the body, poses beside it. The sheet begins with the first change. The bare room is `setUp()`, a stage that lies on a sheet `setUp(sheet, version)`.
- In a chat: `set_stage` with a `figure`, a `pose` and `joints`; `take_pose(picture, person, sheet)` for the pose in a picture; then `make(card="set_the_stage")`. A wish that becomes another card's door ends in these same calls.
- One person, near: `{"things": [{"name": "figure 1", "shape": "figure", "pose": "at_ease", "turn": 15}], "camera": {"looks_at": "figure 1", "shows": "whole", "from": 0, "height": 1.2}, "size": [832, 1216]}`. `shows` is `whole`, `knees`, `half`, `face` or `everything`, and the camera comes as near as that needs. Two who talk are `pairs.talking` in `poses.json`.
- The words of the panel are `desk/page/stage/texts/`, the sentences of the operations `stage/texts/`, five languages each.

## Adding something

- A pose is a line in `poses.json`. Turns are in the words of `figure.py`; what is left out is straight. Look at it from two sides before it stays.
- A shape needs its boxes or its outline in `shapes.py` and `desk/page/stage/shapes.js`, a size in `scene.SHAPES` and a place in `PIECES` of `shelf.js`. Poses and shapes have their names in `desk/page/stage/texts/`.

## How it behaves under the hand

- A click on the shelf puts the new thing whole into the picture, clear of the others. From too near the camera goes back until there is room.
- A box the camera stands in is left out of the pictures, and a line says so. With something else in it, it is a room and stays.
- What is dragged from the shelf never lands where one cannot see it. A thing whose place lies behind something larger is put on top of that; what would lie over the horizon comes nearer. People step onto what is up to 0.7 m high and onto the step the hand is over; behind a counter or a table they stand, and never in a thing. Who began behind a low box stays behind it.
- A new wall stands behind everything one looks at, the next one closes a side, and what comes later stays on our side of them.
- A second person looks at the first. "Two people talking" turns two who are there to each other; whoever sits goes on sitting.
- Light through a window behind somebody falls to their feet, so that it is seen on the floor; from the side it reaches the chest.
- A thing that fills a fifth of the picture, or a person who fills a third, is ground to the hand, like a wall, until touched.
- Lower or higher keeps the head of whom one looks at where it was, so from low down one looks up at them. From above their head it keeps the whole body in place instead. The camera goes back for a head that rises over the edge on a step or in a talk of two.
- While the control strength is turned, `strength/` shows one stage and what Anima drew from it at 0, 0.25, 0.5, 0.75 and 1, same words and seed. The other models have no such row yet.
- Yellow is what differs from the AI's. What a person put up themselves has yellow too, but not on its name.
- `mount.js` tells the page through `desk.speaks` what the AI is asked while the stage is up. `standsNew` puts a stage that an AI has just set up onto the table by itself, unless the table is in use.
- A hand and an AI change one stage at the same time. `desk/page/stage/joined.js` keeps what each of them did, and `keep_stage` takes `since`, the newest stage the page knows, and writes nothing over a newer one.

## What the models do with it

- The fast MOSS-Image draws for whoever has it on the disk, Anima for everybody else (`when_here` in `card.json`). With the same words the fast MOSS drew ten scenes of twelve better: Anima put white paper edges into four, false writing into one, and a person or a thing too many into two. MOSS left small faces empty in one. Anima is by far the smaller download, and nobody is sent for the other.
- Each model has a strength of its own: 0.8 for Anima, 0.5 for the fast MOSS-Image. MOSS at 0.6 and 0.7 made a dwarf of the man behind the counter, from 0.8 on clothes take over the round shoulders of the grey figures, at 0.4 people no longer keep their size. A new model gets its value in `card.json` and in its graph; page and editor read it from there.
- Without a named way of drawing MOSS makes the room a photograph and leaves the people dolls. So the words of the desk begin with one: the person's, else that of the sheet before, else `USUAL` in `ways.py`. Gouache tore the edges of the paper in both models, ink filled Anima's shadows with black hatching.
- Words cure what strength does not. "Stands free on open ground, rising from the lower left to the upper right" put the steps of a bare idea the right way round with Anima in seven pictures of nine. Naming a side wall built one, and "one single jar" beside the jar of the person was drawn as a second jar.
- What words do not cure in Anima: in a kitchen or a shop she adds a counter or a third person in most pictures, and two people may change places. The fast MOSS kept places, steps and shelf in twenty pictures of twenty at 0.5, and added somebody to a talk of two in two of them.
- A stage changed in Blender (somebody moved aside, a new pose, another lens) came back as a true picture both times.
- Krea 2 is not offered: with a pose add-on the pictures had black blotches, with the depth picture as a reference they broke into a mosaic, and from the grey picture it did not keep the places.

## What bites

- `hear` in the page's `server.js` keeps one listener for each kind of news. Whoever needs `sheet` too is called from `desk.js`.
- Nothing on the page may lie over the stage while it is up. The first save lifts the new sheet onto the table, and with a view transition the page took no click for 0.4 s; `lay` in `actions.js` leaves it out.
- `draw.js` lights the stage by the same rule as `pictures.py`, so that the page shows what the model is given. Change both.
- What is saved in Blender comes back while ComfyUI runs; after a restart `bring_from_blender` reads the file. A file somebody saved in is never written over: opened again, it stays beside the new one as `<sheet> 1.blend` (`blending.make_way`), because not everything made there can come back. Files are opened with their scripts switched off.
- The hands' part gives the stage element no class named like one of its parts: a class `joint` on the whole stage once made it 32 px wide while a joint was held.
- The page draws the same figures and shapes with the same numbers (`desk/page/stage/figure.js`, `shapes.js`, `setting.js`). Change both; `test_page.py` compares them with Node.
- The legs are turned from the whole body and not from the hips, so that hips can tilt while the feet stay.
- Words such as "left" for the lamp are meant as one sees the picture, a number is a turn on the stage.
- When the person moves something, their own stage is changed where it lies. One that an AI or Blender set, or that something was drawn from, stays, and the change is a new version.

This part alone sets shapes, people, a camera and a lamp, and draws the picture from them.
Along come the page and the chat with Text to image.
`python cli.py take stage --into <ComfyUI>`
