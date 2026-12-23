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
| `desk.py`, `nodes.py` | the operations and the node |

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

Metres and degrees. x goes right, z comes towards the first viewer, `at` is `[x, z]`, `size` is `[width, height, depth]`. A turn of 0 looks along z, 90 along x. `lens` is in millimetres for a picture whose long side is 36 mm. `held` is what the person moved by hand.

Reading also takes wishes, and writes down what they come to: `on` without `at`, `faces`, `looks_at`, `left_hand_on` and the like for people; `from`, `distance`, `behind`, `shows` for the camera; directions in words. The full list for an AI is `card.set_the_stage.how`.

## Adding something

- A pose is a line in `poses.json`. Turns are in the words of `figure.py`; what is left out is straight. Look at it from two sides before it stays.
- A shape needs its boxes or its outline in `shapes.py`, a size in `scene.SHAPES`, and the same in `desk/page/stage/shapes.js`.

## What bites

- The page draws the same figures and shapes with the same numbers (`desk/page/stage/figure.js`, `shapes.js`, `setting.js`). Change both; `test_page.py` compares them in a browser.
- The legs are turned from the whole body and not from the hips, so that hips can tilt while the feet stay.
- Words such as "left" for the lamp are meant as one sees the picture, a number is a turn on the stage.
- A stage nobody drew from yet is changed where it lies when the person moves something. Once something was drawn from it, it stays, and the next change is a new version.
