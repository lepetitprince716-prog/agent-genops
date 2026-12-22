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

## Where things are

One training is one folder, `user/underlight/training/<id>`, and `job.json` in it holds everything there is to know. `keeper.py` runs apart from ComfyUI, so a training goes on when ComfyUI is closed. It ends the trainer when you draw, start a game or pause, and goes on from the saved step. If the keeper is killed, the trainer ends with it.

Trainers live in Python folders of their own (`get_trainer`, `remove_trainer`). Versions, sizes and hashes are in `trainers/pins.json`.

## A new recipe

Add a file to `recipes/`. It names the base, the trainer, the models, how descriptions are written, the settings for each card size, and what the comparison draws with. `state` stays `trial` until a person has looked at a comparison and said yes; `source` says where the numbers come from. A measured time carries the name of the card it was measured on.

## A new trainer

Add a module to `trainers/` with `command`, `seen` and `ask_to_stop`, and an entry in `pins.json`. The rest of this folder knows no trainer and no model by name.

## Good to know

- An exit code of 0 does not mean that the trainer finished. `seen` reads what it wrote.
- Going on needs `skip_until_initial_step` beside `resume`; without it the whole length is trained again.
- A stop sent before the first step is thrown away by the trainer. The keeper waits, then ends it.
- `UNDERLIGHT_PRACTICE=1` walks the whole way with a stand-in for trainer and model, without a graphics card. `UNDERLIGHT_PRACTICE_PACE` is its seconds per step.
- The trainers are pinned for Windows. The keeper was only tried there.

Tests: `python underlight/check.py training`.
