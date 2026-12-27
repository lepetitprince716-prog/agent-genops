English | [中文](README.zh-CN.md)

# ComfyUI helper

A command line and an agent skill for the daily work around a ComfyUI server: is it running, will
this workflow run, why did it fail, which settings to start from, render one image, then a batch.
Every answer ends in `NEXT:` lines that are complete commands, so a small model can follow them as
printed.

```text
$ python3 comfy.py --url http://127.0.0.1:8188 doctor --workflow illustrious.json
== comfy.py doctor
OK   ComfyUI 0.45.0 at http://127.0.0.1:8188
     python 3.12.4, pytorch 2.9.0+cu128, os posix
     system RAM 32.0 GB total, 20.0 GB free
     launch flags: --lowvram
     device cuda:0 NVIDIA GeForce RTX 4060 Ti (cuda): VRAM 16.0 GB total, 15.0 GB free
     which models fit 16 GB: python3 ~/.agents/skills/model-picker/scripts/pick.py --vram 16 --ram 32
OK   queue idle
OK   17 node types loaded
     models visible: 2 checkpoints, 1 diffusion models, 0 VAEs, 0 text encoders, 1 LoRAs
OK   every node type in the workflow is installed
FAIL node #1 CheckpointLoaderSimple.ckpt_name = 'Illustrious-XL-v2.0.safetensors' is not available
NEXT: download Illustrious-XL-v2.0.safetensors (illustrious-xl-v2, 6.9 GB) from https://huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0/blob/main/Illustrious-XL-v2.0.safetensors into ComfyUI/models/checkpoints/, then press R in the ComfyUI page
```

## Install

It needs Python 3.10 or newer and nothing else.

| You use | Do this |
|---|---|
| Claude Code (also with DeepSeek as the model, see [DeepSeek's guide](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code)) | `/plugin marketplace add lepetitprince716-prog/agent-genops`, then `/plugin install genops-comfyui@agent-genops` |
| An agent that loads skills from a folder | copy `skills/comfyui/` into the agent's skills folder, for example `.agents/skills/comfyui/` in your project |
| pi | `pi --skill path/to/comfyui/skills/comfyui` |
| No agent | `python3 skills/comfyui/scripts/comfy.py doctor` |

## Commands

| Command | What it does |
|---|---|
| `doctor` | server, devices, memory, queue, models and nodes; `--workflow F` checks a workflow against the server; `--comfy-dir D` checks an install folder without a server (models in the wrong folder, half-downloaded files, node packs that failed to import) |
| `run F` | renders a workflow with changes by role: `--prompt --negative --seed --steps --cfg --size --sampler --scheduler --denoise --batch`, or `--set NODE.INPUT=VALUE`; downloads the images; batches of 3 or more render one image first and stop when the whole batch would pass `--max-minutes` |
| `sweep F --vary cfg=4,5,6` | the same seed over a grid of settings, with a contact sheet |
| `fix IMAGE.png --at X,Y` | repaints a square around a point of a finished image (`--at 0.5,0.5` is the centre; `--where bottom-left` takes a whole tile of a 3x3 grid) with the image's own workflow at the model family's size, and pastes it back with soft edges into a new file (core nodes only) |
| `explain` | known cause and fix steps for an error text, a failed job (`--prompt-id`) or a console log (`--log`) |
| `preset` | starting settings for a model family; `--guess` finds the family from a model file name |
| `models`, `nodes`, `inspect` | the model files the server can load, the node packs a workflow needs, the nodes that hold a workflow's prompt, seed and size |
| `queue`, `cancel`, `free` | queue counts, stop the current job (`--all` also clears the queue), unload models |

`F` is an API-format workflow (in ComfyUI: Comfy menu, File, Export (API)) or a PNG that ComfyUI saved.
`--url` sets the server, else `COMFY_URL`, else `http://127.0.0.1:8188`. When nothing answers
there, `doctor` also looks on 8189, 8190 and 8000, where the desktop app can put a build, and prints
the command that uses the one it finds.
Exit codes: 0 fine, 1 a problem was found, 2 wrong usage, 3 server not reachable or busy. `--json`
prints the same report as JSON.

## What it knows

| File | Contents | Taken from |
|---|---|---|
| [`data/errors.json`](skills/comfyui/data/errors.json) | 93 errors and symptoms with cause, a way to confirm, and fix steps in order | ComfyUI source, docs and issues, PyTorch and driver docs; every entry lists its sources |
| [`data/presets.json`](skills/comfyui/data/presets.json) | steps, CFG, sampler, scheduler, size and notes for 71 model families, from SD 1.5 to Flux, Qwen-Image, Z-Image, HiDream and Wan 2.2 | official workflow templates and model cards, each marked official, measured or community |
| [`data/files.json`](skills/comfyui/data/files.json) | download page, target folder and size of 365 model files | Hugging Face file listings |
| [`references/lessons.md`](skills/comfyui/references/lessons.md) | mistakes we made with settings, LoRAs, repairs and servers, each with the check that catches it | our own renders |
| [`references/first-image.md`](skills/comfyui/references/first-image.md) | from no ComfyUI to the first picture, one step at a time, saying which steps need the user's hands | ComfyUI docs on the desktop app and its templates |
| [`references/models.md`](skills/comfyui/references/models.md) | which model file to download, how to check it, and LoRAs | ComfyUI docs and our own renders |
| [`references/remote.md`](skills/comfyui/references/remote.md) | an extra step for ComfyUI on another computer than the agent: `--listen`, `--url`, and what changes | ComfyUI docs and our own setup |

Settings are starting points; the person looking at the images decides. The tool flags only
machine-checkable faults (missing files, an image that is one flat color, blur on the sweep sheet),
never whether an image is good.

## Limits

- It drives ComfyUI through its HTTP API. It does not install ComfyUI, download models or install
  node packs; it says what to do and where.
- Workflows saved from the canvas (with `nodes` and `links`) must be exported in API format first.
- `fix` needs a final sampler with a denoise setting (KSampler, or a custom sampler whose scheduler has
  one). Inputs steered by another image, such as ControlNet or a reference image, are not cropped to
  match the repainted area.
- Error patterns were collected against ComfyUI 0.45 and checked against 0.48; texts from much older
  versions may not match.

## Tests

```bash
cd comfyui && python3 -m unittest discover -s tests
```

The tests run against a small fake server; no GPU or ComfyUI install is needed.
