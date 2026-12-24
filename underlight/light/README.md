# light: a lamp over the picture

One or two lamps, moved by hand or placed by an AI with the same six numbers. Only light and shade change: every pixel is multiplied by a soft field, so lines, small marks and the colours of things stay.

| File | Holds |
|---|---|
| `lamps.py` | a lamp, its limits, and its words |
| `forms.py` | depth becomes forms: where every surface looks, what stands before what, what is far away |
| `shade.py` | the rule for light |
| `store.py`, `door.py` | the forms, kept once per picture and read by the page |
| `nodes.py`, `desk.py` | the nodes; what the page asks |
| `letter.md` | what an AI without a way to the desk is told; its answer puts the lamps on the page, where they can still be moved |
| `../cards/light/`, `../desk/page/lamp/` | the card; the lamp on the page |

An AI may send one number, `{"warm": -0.8}`: it changes the first lamp and leaves the rest as it is. What it turns opens the lamp on the page. A lamp that says where it hangs is a new one, and the lamps sent are then all there are.

## The rule is written twice

`shade.py` and `desk/page/lamp/shade.js` say the same, one for the finished picture and one for the graphics card while the lamp moves. Change both. `test_light.py` lights one picture with both and compares them; it needs Edge or Chrome and is skipped without.

## What it cannot do

It adds light and shade; it does not take away light that is painted in. A noon picture does not become night, and shadows that lie in the picture stay where they are. The lamp casts none of its own.

## What bites

- `forms.RULE` goes up whenever `forms` answers differently, or the kept ones stay in use.
- `Feel the forms` asks for depth only when the forms of this very file are not there yet. A picture that does not come straight from a loader is felt every time.
- Lit versions start from the picture without lamps, never from a lit one.
- What is far away is found by its outline: nearly all of it is a jump in depth, and it does not reach the lower edge. A room has no such place and is lit to its back wall.
- A rim belongs on the nearer side of an outline only. On the wall behind it is a halo.
- Beside a thing the model lets the wall swell towards it. `_off_the_shoulder` does not believe that; a glow around things on a wall is its fault or its absence.
- The depth model answers nonsense where it sees sky, and wavers inside water and evening light. The sky is put behind everything, and `_one_answer` lets an area between two drawn edges decide as a whole.
- Depth is a staircase at outlines. `_Outline` moves what changes there onto the drawn edge, hairs included; without it the rim has teeth.
- Beyond an outline before the far distance, `lean` and `height` carry on what stands before it, so that half a pixel of hair is not lit as half a sky. The far distance itself is a flat sheet, `shade.FAR`.
- Out of doors the lamp ends a little behind what is nearest. In a room it reaches the back wall.

This part alone lights a picture anew with one or two lamps.
Along come the page and the chat with Text to image, and what it leans on: `circle`, `keep`.
`python cli.py take light --into <ComfyUI>`
