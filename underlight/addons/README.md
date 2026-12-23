# addons: switching an add-on on and off

An add-on is a folder with code, texts and a page of its own for something that costs money on somebody else's computer. The pack knows only "an add-on"; the name of a service stands nowhere in it, and a test says so.

| File | Does |
|---|---|
| `finding.py` | the add-ons that lie beside the pack (`addons/`) or inside it (`extras/`, put there by `setup`) |
| `loading.py` | takes one in while ComfyUI runs, and out again: its module, operations, cards and texts |
| `desk.py` | `list_addons`, `switch_addon`, `forget_addon`, for the page only, and the address of its page |
| `outside.py` | `OutsideCard`, the card whose picture comes from outside, and the folder an add-on may keep things in |
| `trying.py` | what the tests of an add-on stand on |
| `test_services.py` | runs the tests that lie with the add-ons |

How to write one stands in [addons/README.md](../../addons/README.md).

## What bites

- Off means off: no module, no operation, no card, no text. Only the name and the one sentence are read, for the drawer. `test_addons.py` compares everything before and after.
- A sheet outlives its add-on. A trouble that is written down keeps its words for that day (`hub/troubles.py`), and the page says that the sheet waits for something that is switched off.
- `switch_addon` refuses while a picture is on its way: whoever takes it in would be gone.
- `OutsideCard` has no graph and `_file` raises `only_by_hand`. This is what keeps five at once, drawing on letting go, the editor and steps of a person's own card from starting a picture. Do not give it one.

This part alone switches add-ons on and off in the page; it brings none itself.
Along come the page and the chat with New picture, and what it leans on: `circle`.
`python cli.py take addons --into <ComfyUI>`
