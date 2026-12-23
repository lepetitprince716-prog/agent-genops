# Training

Teaches a model a style, or a character of your own, from pictures you may use. Six steps, one operation each, and each can be left and picked up again:

| Step | Operation | What it does |
|---|---|---|
| Choose | `train_pictures` | copies pictures out of a folder; yours are never changed |
| Look over | `train_check` | shows copies, small and odd ones, with the reason; you decide |
| Describe | `train_words` | your AI looks at a handful at a time and writes; or the describer on this computer |
| Train | `train_run` | starts, pauses, goes on |
| Compare | `train_compare` | the same words and seeds, without the style and with each version |
| Keep | `train_keep` | one clean file in the styles folder, ready for the first card |

`train_status` says where a training stands and what comes next.

`train_again` begins one more attempt with the same pictures and words. A training that has run is never changed.

## The page

`/underlight/training/`, in `desk/page/training/`: one sheet for each step, all on one table, one of them lit. The page asks `open_training` every second and a half and draws only what changed; a click never falls between two drawings, because the lines that grow are changed in place. Each step is one file with `edge` (what its sheet says while it lies beside) and `draw`. `mount.js` is all the desk knows of it.

Descriptions are the text the model learns with, so they stand in English in every language and can be changed there; what they mean may stand below. Somebody who writes a correction in another language gets it kept as a wish, and their AI turns it into words for the model, also an AI that may not see the pictures. Until then the old line counts, and the page says so. Who writes can be changed at any time.

A question an AI has for the person is shown here as well as on the desk, and can be answered in either place.

`on_the_page.py` holds what only the page needs. `train_recipe` shows every setting with its reason beside the value that was tried, and lets six of them be changed before the first step.

## Where things are

One training is one folder, `user/underlight/training/<id>`, and `job.json` in it holds everything there is to know. `keeper.py` runs apart from ComfyUI, so a training goes on when ComfyUI is closed. It ends the trainer when you draw, start a game or pause, and goes on from the saved step. If the keeper is killed, the trainer ends with it.

Trainers live in Python folders of their own (`get_trainer`, `remove_trainer`). Versions, sizes and hashes are in `trainers/pins.json`, the Python packages in `trainers/wheels.json`.

`get_trainer` loads every file itself through `hub/nearest.py` and then lets `uv` put the packages together without the network, with `--require-hashes`. The files come from github.com, codeload.github.com, files.pythonhosted.org, download.pytorch.org, modelscope.cn and huggingface.co, or from the places `hub/nearest.json` names for them. Nothing else goes online, and nothing before the person said yes. A second trainer takes the packages both share from the first.

After a change to `trainers/python-3.12.txt` run `python underlight/training/trainers/renew.py`. It writes `wheels.json` anew. `source.own` in `pins.json` has room for a copy of our own.

## A new recipe

Add a file to `recipes/`. It names the base, the trainer, the models, how descriptions are written, the settings for each card size, and what the comparison draws with. `state` stays `trial` until a person has looked at a comparison and said yes; `source` says where the numbers come from. A measured time carries the name of the card it was measured on.

## A new trainer

Add a module to `trainers/` with `command`, `seen` and `ask_to_stop`, and an entry in `pins.json`. The rest of this folder knows no trainer and no model by name.

## Good to know

- An exit code of 0 does not mean that the trainer finished. `seen` reads what it wrote.
- Going on needs `skip_until_initial_step` beside `resume`; without it the whole length is trained again.
- A stop sent before the first step is thrown away by the trainer. The keeper waits, then ends it.
- Pictures on the way come from the trainer itself, for recipes with `shows` and cards with a size for them. Where nobody has tried whether they fit into the card, there is none, and the page waits for the comparison.
- The time before a training is this computer's own once it has trained the same recipe on the same card. Before that it is told only if somebody measured that card.
- The trainers are pinned for Windows. The keeper was only tried there.

## Rehearsing

`UNDERLIGHT_PRACTICE=1` walks the whole way with a stand-in for trainer and model, without a graphics card. `UNDERLIGHT_PRACTICE_PACE` is its seconds per step. The page and every answer say that it is a rehearsal, and nothing goes into the styles folder. The describer on this computer has a stand-in too, whose words say that nobody looked. `practice/painting.py <folder> 60 --odd` draws a set of pictures nobody else owns, with copies and odd ones among them.

For a real training on the card, with ComfyUI running:

    python underlight/training/practice/painting.py <folder> 60
    python underlight/training/practice/walk.py http://127.0.0.1:8188 <folder>

It fetches what is missing, describes the pictures truthfully, trains, draws the comparison, prints the time of every step, and says what to look at.

Tests: `python underlight/check.py training`.
