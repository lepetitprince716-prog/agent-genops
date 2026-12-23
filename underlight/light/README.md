# light: a lamp over the picture

One or two lamps, moved by hand or placed by an AI with the same six numbers. Only light and shade change: every pixel is multiplied by a soft field, so lines, small marks and the colours of things stay.

| File | Holds |
|---|---|
| `lamps.py` | a lamp, its limits, and its words |
| `forms.py` | depth becomes forms: where every surface looks, what stands before what, what is far away |
| `shade.py` | the rule for light |
| `store.py`, `door.py` | the forms, kept once per picture and read by the page |
| `nodes.py`, `desk.py` | the nodes; what the page asks |
| `../cards/light/`, `../desk/page/lamp/` | the card; the lamp on the page |

## The rule is written twice

`shade.py` and `desk/page/lamp/shade.js` say the same, one for the finished picture and one for the graphics card while the lamp moves. Change both. `python light/beside.py` lights one picture with both and prints how far they are apart.

## What bites

- `forms.RULE` goes up whenever `forms` answers differently, or the kept ones stay in use.
- `Feel the forms` asks for depth only when the forms of this very file are not there yet. A picture that does not come straight from a loader is felt every time.
- Lit versions start from the picture without lamps, never from a lit one.
- What is far away is found by its outline: nearly all of it is a jump in depth, and it does not reach the lower edge. A room has no such place and is lit to its back wall.
