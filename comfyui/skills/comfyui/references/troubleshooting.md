# When explain found nothing, or the fix did not work

Work through the sections in order. Stop at the first one that names the cause.

## Get the whole error

`explain` needs the real error text, not a summary of it.

- A job sent with `run` that failed: `comfy.py explain --prompt-id <id>` (the id is in `run`'s output).
- Anything else: the ComfyUI console has it (portable build: the black console window; manual
  install: the terminal that runs `python main.py`). ComfyUI also writes the console to
  `comfyui_detail.log` in the folder it was started from and prints `Detail log: <path>` when it
  starts. Then: `comfy.py explain --log <that file>`.
- No error, only a bad image: describe the symptom in plain words, for example
  `comfy.py explain "black image"`, `explain "LoRA has no effect"`, `explain "negative prompt not working"`.

## Check the basics again

```bash
comfy.py doctor --workflow F
```

It catches the common causes that produce confusing errors later: a model file that is missing or
half-downloaded, a node pack that is not installed, a CPU-only start, a server busy with someone
else's jobs. For an install that does not start at all: `comfy.py doctor --comfy-dir <ComfyUI folder>`.

## ComfyUI's own first steps

The ComfyUI README lists these for slow or broken setups:

- NVIDIA: PyTorch built for CUDA 13.0 (cu130) or newer. `comfy.py doctor` prints the PyTorch version.
- Replace GGUF models and the nodes that load them with ComfyUI's native formats (int8 convrot,
  w6a8); the README says those run more than 2x faster.
- Remove every launch flag, then add back only the ones that fix a problem you can name.

## Rule out custom nodes

Start ComfyUI with `--disable-all-custom-nodes` and run a workflow that uses only built-in nodes.

- The problem is gone: a node pack causes it. Rename half of the folders in
  `ComfyUI/custom_nodes/` to end in `.disabled`, restart, test, and halve again until one pack is
  left. Update that pack, or leave it disabled.
- The problem stays: it is ComfyUI, PyTorch, the driver or the model file.

## Update, then restart fully

- Portable build: `update\update_comfyui.bat`. Only when Python packages are the problem:
  `update\update_comfyui_and_python_dependencies.bat`.
- Manual install: `git pull`, then `pip install -r requirements.txt`.
- Desktop app: the instance's Manage panel, Update tab. The app saves a snapshot before it updates;
  restore it from the Snapshots tab if a custom node breaks.
- Node packs: ComfyUI-Manager's update, or `git pull` inside the pack's folder.

Close every ComfyUI window and start it again; a server left running keeps old code loaded.
`comfy.py doctor` prints the versions afterwards, so you can tell the update happened.

## A server that ran fine for hours goes wrong

Black images, a node that worked before failing, or memory that never frees up on a server that has
run many different workflows: try `comfy.py free` (unloads models and frees memory), and when that
does not help, restart ComfyUI before looking for a deeper cause. `lessons.md` has the cases we
met ourselves.

## Ask for help with the facts

Search https://github.com/Comfy-Org/ComfyUI/issues (and the issues of the node pack involved)
for the exact error line. To ask, include:

- `comfy.py doctor --json` output (versions, devices, launch flags);
- the full error from the log, not a screenshot;
- the workflow as an API-format JSON;
- what changed since it last worked.

Remove tokens, passwords and private file paths before posting.

## Stop rule for agents

After two fixes of the same kind fail (two flags, two reinstalls), stop. Tell the user what was
tried, the exact error, and the next step you would take; do not try a third variation.
