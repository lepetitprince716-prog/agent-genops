# tool

What all tools have in common, so that a person learns it once.

| | |
|---|---|
| `heading(name, away, say)` | the first line: the name on the envelope at the left, the arrow with "Never mind" at the right |
| `choice(words, { chosen, yours, onclick })` | one of several: a ring round what is chosen, yellow under it only when the person chose it |
| `act(sign, words, { onclick })` | every other button: a sign and its words on no ground of their own. Only the main button is filled |
| `input[type=checkbox]` | yes or no: one little box with a tick, never a ring |
| `.slip` | the words of the person, whole up to five lines |
| `.foot` with `.key` | the one main button, bottom right |
| `look`, `penned(root)` | the look and the rings for a tool with a root of its own |

The name, the way out and the main button are on the screen together, without rolling. On a phone the values between them go by. A tool that is left keeps what was begun, and what the person chose is yellow again when they come back.

The lamp lies on the sheet with these things. A picture beside it stays dark round its edge and true in its colours. `../table.js` and `../work.js` see to it with `liesBeside` of `../taking.js`.

A tool imports this folder with a relative path, so it comes along wherever the page goes.
