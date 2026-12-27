# Underlight Sketchiii

A drawing desk for the AI you already use. Say an idea, and your AI writes it out for the image model. Your own graphics card draws four pictures from it with ComfyUI, and each opens as a node graph.

This page is for people who want to build on it. Everybody else: [the first page](https://github.com/lepetitprince716-prog/agent-genops/tree/main/docs/sketchiii). For an AI that sets it up for somebody: [INSTALL.md](INSTALL.md).

It runs inside ComfyUI 0.46 or newer. It was tried on Windows 11 with an RTX 5080; Linux, Macs and AMD cards have not been tried.

## One piece alone

In this folder, with the Python that runs your ComfyUI:

```
E:\ComfyUI_windows_portable\python_embeded\python.exe cli.py take poster --into "E:\ComfyUI_windows_portable"
```

Put your own folder in both places. Then start ComfyUI again and open `http://127.0.0.1:8188/underlight/`. The piece brings what it needs. More pieces taken later join it, and what you built on it yourself stays. `--tests` brings the tests along.

Every piece with a page is 17 to 19 MB and holds the desk, Text to image, the doctor and the downloads. "Also brings" names what comes on top of that.

| Piece | What it does | Also brings |
|---|---|---|
| `cards` | Text to image, and Drafts: many small ones at once to choose from | |
| `circle` | changes one circled place, every other pixel stays | `finish` `keep` `poster` |
| `change` | changes a whole picture by one sentence | `circle` `finish` `keep` `poster` |
| `beyond` | lays larger paper around a picture and continues the picture onto it | `circle` `finish` `keep` `poster` |
| `finish` | makes a picture larger, draws its faces and hands more clearly; a wrong hand stays wrong | `circle` `keep` `poster` |
| `light` | one or two lamps over a picture | `circle` `keep` |
| `poster` | titles, times and places in real type | `circle` |
| `cast` | the same person again in another picture | `change` `circle` `finish` `flats` `keep` `poster` |
| `drawings` | lines from a picture, flat colours under lines | `change` `circle` `finish` `flats` `keep` `layers` `moving` `poster` `trace` |
| `ink` | a line drawing from words | `drawings` and what it brings |
| `apart` | takes a picture apart into layers | `drawings` and what it brings, `light` |
| `export` | the right file for a phone, a print shop, Photoshop | `drawings` and what it brings |
| `grade` | other colours for a picture or a clip | `export` and what it brings |
| `solid` | a drawn thing as a 3D model | `export` and what it brings, `stage` |
| `stage` | shapes, people in poses, a camera and a lamp, set up before drawing | |
| `moving` | short clips | |
| `training` | a style from your own pictures | `circle` `poster` |
| `packs` | node packs of others, tried in a second ComfyUI first | |
| `workshop` | a card made of a workflow you found | `packs` |
| `addons` | the switch for NovelAI and Midjourney; the two themselves are in [`addons/`](https://github.com/lepetitprince716-prog/agent-genops/tree/main/addons) | `circle` |
| `doctor` | what is wrong with ComfyUI, and a repair where there is one | |

These have no page:

| Piece | What it is | Size |
|---|---|---|
| `moss` | the fast MOSS-Image nodes, for your own graphs | 210 KB |
| `skills` | the pages an AI reads before it works the desk, turns an idea into a prompt or trains a style | 150 KB |
| `trace`, `flats`, `keep`, `layers` | Python for picture work without a model | 140 to 210 KB |

`hub`, `desk`, `editor`, `canvas`, `models`, `machine`, `drawers`, `words`, `fonts`, `setup` and `connect` carry the others and come along by themselves. What each holds is listed in [ARCHITECTURE.md](ARCHITECTURE.md#parts), and most folders have a README.

## Another model

**For one picture:** choose it on the page, or `python cli.py make --model <id>`.

**A newer version of a file on the list:** write its facts into a JSON file and run, one folder above `underlight`:

```
python -m underlight.models.exchange moss-turbo-int8 facts.json --from "D:\models\new-version.safetensors"
python -m underlight.models.check --online moss-turbo-int8
```

`facts.json` holds `sources`, where the file can be loaded from, and, where the new version wants them, `steps`, `cfg`, `sampler`, `scheduler` or `shift`. `name`, `bytes` and `sha256` are read from the file. This changes the list and every graph that names the file. A graph with a value of its own keeps it, unless you add `--everywhere`. Then draw one picture with each card it touches.

**A new model:** its files and terms go into [`models/models.json`](models/models.json), its graph into `cards/<card>/graphs/`, and a choice into that card's `card.json`. The steps are in [cards/README.md](cards/README.md).

## Another sampler

**For one sheet:** change it on the page or in the node, or `python cli.py turn_values`. It takes every sampler and scheduler this ComfyUI knows.

**As the default of a model:** change it in the graph in `cards/<card>/graphs/`. The values offered first are in `card.json`:

```json
{"id": "sampler", "tried": ["euler", "er_sde"]}
```

**One with steps of its own** is a node that gives ComfyUI `SIGMAS` or a `SAMPLER`. [`moss/steps.py`](moss/steps.py) is an example.

## Another trainer

`python cli.py train_ways` lists the trainers this computer has or can fetch, and `python cli.py train_ways --look "D:\my-trainer"` adds one you have already. `python cli.py train_recipe --trainer <id>` takes another one for the same training.

A trainer that is not on the list needs one file and no code: `about.json` says how it is started, what its settings are called, and how it reports. `python cli.py train_connect` without anything gives an example and explains each part. To ship it with the pack, put the file into `training/trainers/<id>/`. A new recipe is one file in `training/recipes/`. More in [training/README.md](training/README.md).

How far each one was run:

| Trainer | Tried |
|---|---|
| sd-scripts | one full training: 40 drawings, 960 steps, an Anima style |
| musubi-tuner | one full training: 40 drawings, 640 steps, a Krea 2 style |
| kohya_ss, ai-toolkit, OneTrainer, DiffSynth-Studio, Fizgig | 30 to 80 steps |
| SimpleTuner, diffusion-pipe | connected, not run |
| ZenTrainer | cannot be started from Underlight; a style made with it can be brought in |

## Before you change something

- [ARCHITECTURE.md](ARCHITECTURE.md): how the parts fit, which may use which, and how to add an operation or a card.
- `python check.py` runs the tests, `python check.py doctor desk` those of two parts. The types, lint rules and scans of `tools/guards` run first; `python tools/guards --setup` fetches them once.
- [NOTICE](NOTICE): typefaces, code and pictures that come from others, and their licences.
