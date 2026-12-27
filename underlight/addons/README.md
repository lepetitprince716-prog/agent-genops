# addons: switching an add-on on and off

An add-on is a folder with code, texts and a page of its own for something that costs money on somebody else's computer. The pack knows only "an add-on"; no file name, text or operation of it names a service, and a test says so.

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

- Off means off: no module, no operation, no card, no text. Only `addon.json` and the words for the drawer are read. `test_addons.py` compares everything before and after.
- A sheet outlives its add-on. A trouble that is written down keeps its words for that day (`hub/troubles.py`), and the page says that the sheet waits for something that is switched off.
- `switch_addon` refuses while a picture is on its way: whoever takes it in would be gone.
- Do not give `OutsideCard` a graph. `_file` raises `only_by_hand`, which keeps five at once and the editor from starting a picture; letting go of a ruler and steps of a person's own card end in `lay_out`.

This part alone switches add-ons on and off in the page; it brings none itself.
Along come the page and the chat with Text to image, and what it leans on: `circle`.
`python cli.py take addons --into <ComfyUI>`
