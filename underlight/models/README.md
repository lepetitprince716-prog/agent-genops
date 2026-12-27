# Models

Which models Underlight knows, which of them suits a computer, and how they get there.

`models.json` holds everything that is known about them. The rest reads it:

| File | What it does |
|---|---|
| `model_list.py` | reads the list, builds download links |
| `folders.py` | finds files in ComfyUI's folders, in another ComfyUI on the same computer and in Downloads; decides where a new file goes |
| `choosing.py` | `suits`, `why`, `fit` |
| `fetch.py` | one file from the nearest of its sources (`hub/nearest.py`), or from another ComfyUI on this computer |
| `ready.py` | `get_ready` and `list_models` |
| `first_start.py` | `propose_setup` and `start_setup`, for the page |
| `damage.py` | `check_model_files`, for the computer check |

Other parts import `missing`, `suits`, `why`, `as_comfy_names`, `names_in_comfy` and `check_model_files` from the package. A part that sends a graph to ComfyUI passes it through `as_comfy_names` first: a person may keep models in subfolders.

## Add a model

1. Add its files to `files`: ComfyUI's folder kind, the plain file name, size, SHA-256, and up to two sources. A Civitai source names its `version`, and its `file` when the version holds several. A file behind a login gets `login`, the page where the person signs in. When an open place gets the same file, put it first and take `login` out; the closed one may stay as the last.
2. Add an entry to `bundles` (a model with all it needs) or `styles` (a LoRA or a set of words for one `base`). Styles without files are words only and are called by `models.for.<id>`; one with a file has a `name`, the one its maker gave it, and `models.for.<id>` says below it what it looks like.
   - `offer`: `yes`; `marked` when it needs a login, newer ComfyUI or special terms; `reserve` keeps it out of the lists people see.
   - `instead`: another model that does the same work and comes from elsewhere. Who has that one is not made to load this one, and a download that breaks off offers it (`get_instead`). It stands in until this one arrives. Every bundle with a file that only one place has needs one, and each card that draws with the bundle needs a choice for both: `offered` keeps the one with fewer files left to load. Styles that only the closed place has are left out of the queue, and the page says which.
   - `needs` is our estimate and decides what is offered: below `card_gb` or `memory_gb` nobody is asked to load it, below `easy_memory_gb` the person is told to close other programs. That a model fits is only said where a card with `smallest_card` was run (`choosing.ran`); everything else reads as untried.
   - `page`: where the terms of this one style stand, when they differ from page to page.
3. Add `models.for.<id>` to all five files in `texts/`, and `models.terms.<id>` if the licence is new.
4. Run `python -m underlight.models.check`, then `python -m underlight.models.check --online <file id>`. The second asks every source for the size and hash without downloading.

## Exchange a file for its newer version

Write its new `name`, `bytes`, `sha256` and `sources` into a small JSON file and run `python -m underlight.models.exchange <file id> <that file>`. With `--from <the new file>` the first three are read from the file you have, and only `sources` is left to write. It changes the list and every graph that names the file. A version that wants to be drawn with otherwise gets `steps`, `cfg`, `sampler`, `scheduler` or `shift` in the same file: they go wherever the file draws, and the rulers show them as the tested values. What a card has on purpose for itself is named and left alone; `--everywhere` changes it too. Seconds measured with the old version are taken out, and the command says which cards to measure anew. Then ask the sources with `check --online`, run the tests of `cards`, `drawers` and `models`, and look at one real drawing. Whoever has the old version should not be made to load the new one: keep the old one as a bundle with `offer: reserve` and name it in `instead`.

## Good to know

- Files come from modelscope.cn, huggingface.co, civitai.com and in one case github.com, and from the copies `hub/nearest.json` names for them (hf-mirror.com, gh-proxy.org, gh-proxy.com). Nothing is asked for before the person said yes to its size. A file behind a login is never looked for elsewhere.
- ComfyUI has two folders for some kinds, such as `unet` and `diffusion_models`. A new file goes to the drive where the person's models already are, never simply to the first folder.
- A download is written to `<name>.part` and renamed when its hash is right. Leave a `.part` alone: the next try continues it, also after a restart. The lock on it belongs to the system, so a second ComfyUI waits for it.
- Windows does not replace a file that a loaded model has open. ComfyUI is asked to free its models first, and the damaged file stays beside the new one as `<name>.damaged`.
- A file from another ComfyUI on the same drive becomes a hard link and takes no space. The two names are then one file: a program that writes into it changes both.
- Most Civitai files need a login even when their page opens without one. The check tells you.
- `missing` compares sizes only, so it is quick. The hash is read once after a download, and in `check_model_files(call, hashes=True)`.
- With `UNDERLIGHT_DEV=1`, `UNDERLIGHT_PRETEND` describes another computer: `{"card_gb": 8, "memory_gb": 16, "model_folders": []}`. An empty `model_folders` hides other installations, a `card_gb` of 0 is a computer without a card, and `free_gb` is the room on every disk. `UNDERLIGHT_PRACTICE_MODELS` names another list to use instead of `models.json`, for example one with small files on a local server.

This part alone finds, fetches and checks models for Text to image.
Along come the page and the chat with Text to image.
`python cli.py take models --into <ComfyUI>`
