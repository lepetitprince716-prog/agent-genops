# packs

Brings node packs made by others to a person with one click, and takes them back with one click. Every version is first tried in a second ComfyUI that lives for half a minute. ComfyUI, its Python and its `custom_nodes` are never written to.

## How a pack arrives

1. `add_pack` fetches the archive named in `offers.json` through `hub/nearest.py` (cdn.comfy.org; codeload.github.com or a copy; Python packages from files.pythonhosted.org or a copy), checks the hash of its files before one of them reaches the disk, and lays it into `user/underlight/packs/nodes/`. Python packages it needs lie unpacked beside it in `python/`. `pip` is never run.
2. `fitting.py` opens the set in use and the new one on the processor: does it start, do all nodes load, do the cards and the person's saved graphs still find what they use, does the page open without new errors, does the pack's proof run. When the graphics card has room, `drawing.py` draws small pictures too. What was broken before is not held against the new version.
3. `sets.py` writes the new set down for the next start. A set is the exact version of every pack. Taking back points at another set, nothing is deleted.
4. `at_start.py` runs before ComfyUI loads packs. It shows ComfyUI the folders of the chosen set, and notes that this set is being started. `settling.py` clears the note when ComfyUI answers. If the note is still there at the next start, the set before comes back by itself.

A person's own older copy of a pack stays where it is and is left out while ours runs.

## Offer another pack

1. Read what it does when it is imported and when it runs. A pack that installs or downloads code is not offered.
2. Add an entry with `id`, `url` and `needs` to `offers.json`, then run `packs/renew.py <id>` with the newest ComfyUI's Python. It fills in the hash and the Python packages for 3.10 to 3.13.
3. Fill in the other fields of `Offer` and write `packs.does.<id>` and `packs.terms.<id>` in the five languages.
4. Put a small graph into `proofs/` that makes a picture with the pack's own nodes, `"on": "processor"` if it needs no model.
5. Add it on a real ComfyUI and write the version into `tried_with`.

`holes.json` lists published holes in packs that people install themselves, each with its source.

## Try it

```
python check.py packs
python packs/stories --comfyui <folder> --work <new folder>                  arrives, is refused, comes back, steps in for an own copy
python packs/stories --comfyui <a copy> --work <new folder> untouched        every file is compared
```

## What bites

- The second ComfyUI is no sandbox. A pack runs there with all the rights of the person. It shows that something works, not that it is harmless. That is what reading, the fixed hash and the registry's word are for.
- A pack can behave in the trial and end ComfyUI afterwards. Only the watched start catches that.
- Packs of the person are loaded in the trial from where they lie, so one that writes into its own folder at import does it there too.
- ComfyUI's page tells of a script that failed as a warning, not as an error (since 1.61).
- Some packs run `pip install` when they are imported. The trial forbids it (`PIP_NO_INDEX`), the person's own start does not. Compare files only after the packs of that ComfyUI have started once.
- The number of steps is tied to other settings in some graphs. `trying.small` lowers it for `KSampler` only.
- Some packs swallow their own import error and load without nodes. `nodes` in the offer is what notices it.
- A port from the range for outgoing connections can answer the one who asks it. `free_port` stays below that range.
- `standing.py` asks api.comfy.org about the offered versions when the list opens or ComfyUI starts with a pack of ours, once a day at most, and before each adding. It answers for a version, not a pack. A version can be withdrawn after it was added: the desk then asks whether to take it back.

This part alone fetches node packs made by others and tries each one first.
Along come the page and the chat with Text to image.
`python cli.py take packs --into <ComfyUI>`
