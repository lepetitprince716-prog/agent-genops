---
name: comfyui
description: Check, run, tune and fix a ComfyUI install with one command-line helper (scripts/comfy.py). Use whenever the user mentions ComfyUI, a workflow .json or a PNG made by ComfyUI, an error from ComfyUI or PyTorch, missing nodes or models, out-of-memory or slow renders, black or broken images, which sampler, steps, CFG or size to use, or wants images rendered or batched through ComfyUI. Not for writing the prompt itself (image-prompt skill), judging finished images (image-qa skill) or choosing a model for a GPU (model-picker skill).
license: Apache-2.0
---

# ComfyUI helper

Every command is `scripts/comfy.py` in this skill's folder (the folder holding this SKILL.md). Run
it from the folder that holds the user's files, with the script's full path:

```bash
python3 /full/path/to/this/skill/scripts/comfy.py <command> ...
```

It needs Python 3.10+ and nothing else. It is not the `comfy` command of comfy-cli. Every command
ends with `NEXT:` lines, in order. A NEXT line that is a command is complete: run it exactly as
printed. Do not work around a `FAIL` line; fix what it names first. Below, `comfy.py <command>`
is short for that full command.

The server address is `--url`, else the `COMFY_URL` environment variable, else
`http://127.0.0.1:8188`. Put `--url` before the command: `comfy.py --url http://127.0.0.1:8189 doctor`.
The desktop app also starts ComfyUI on 8188, or on the next free port when 8188 is busy; builds moved
over from the older desktop app keep port 8000. The build's Manage panel, About tab shows the port.
doctor tries 8189, 8190 and 8000 when nothing answers on 8188.

## Step 1, always: doctor

```bash
python3 /full/path/to/this/skill/scripts/comfy.py doctor
```

- Exit code 3: ComfyUI is not reachable. Do what `NEXT:` says, then run doctor again. Stop there
  if it still fails, and tell the user what it printed.
- ComfyUI does not start at all: `doctor --comfy-dir <ComfyUI folder>` checks the install on disk
  (wrong model folders, half-downloaded files, custom nodes that failed to import).

## Step 2: pick the row

| The user wants | Run | Then |
|---|---|---|
| to know if a workflow will run | `doctor --workflow F` | fix every FAIL with its NEXT line |
| an image | `run F --prompt "..." --count 1` | open the image; only then `--count N` |
| an error explained | `explain "<error text>"`, `explain --prompt-id ID` or `explain --log FILE` | do the fix steps in order, cheapest first |
| missing nodes installed | `nodes F --lookup` | install the named packs, restart ComfyUI |
| the model files it has | `models --find TEXT` | use exact names from this list |
| settings for a model | `preset --guess <model file name>` | use the printed `run` command |
| to compare settings | `sweep F --vary cfg=4,5,6 --vary steps=20,30` | open the contact sheet; the user picks |
| a change no flag covers | `inspect F`, then `run F --set NODE.INPUT=VALUE` | the node ids come from inspect |
| the GPU memory back | `free` | |
| the current job stopped | `cancel` (add `--all` to clear the queue) | |

`F` is an API-format workflow `.json` or a PNG that ComfyUI saved. A canvas file (it has `nodes`
and `links`) does not work: the tool says how to export the API format.

## Rules

1. One image first. `run --count 3` or more renders one, prints the time per image and stops if
   the batch would pass `--max-minutes` (default 30).
2. Exit code 3 on `run` means the server is busy with someone else's jobs. Do not force it; tell
   the user, or add `--wait-queue 600` when they agree to wait.
3. Use the flags (`--prompt --negative --seed --steps --cfg --size --sampler --scheduler --denoise
   --batch --set`) instead of editing workflow JSON by hand. Check with `--dry-run` first when
   unsure which node a flag will change.
4. When comparing settings, change one thing at a time and keep the seed fixed.
5. A file name, model name or node name must come from `models`, `doctor` or `inspect` output,
   never from memory.
6. Report what the tool printed: the file paths, the seconds, the FAIL lines, the fix steps.
   Never say an image is done without its path. Do not add settings, numbers or rules of thumb
   the tool did not print; if you add an idea of your own, say it is a guess.
7. The tool rejects images only for machine-checkable faults. Whether an image is good is the
   user's call; for a strict check of hands, faces and text use the image-qa skill.
8. Talk to the server through `comfy.py`, not hand-written HTTP calls. Look for files only where
   the user or the tool pointed. Do not search the whole disk: ask where ComfyUI is installed,
   then run `doctor --comfy-dir` on that folder.

## When to read more

| Situation | Read |
|---|---|
| Installing ComfyUI, model folders, custom nodes, launch flags | `references/install.md` |
| What steps, CFG, sampler, scheduler and size do; the order to tune them | `references/tuning.md` |
| `explain` found nothing, or the fix did not work | `references/troubleshooting.md` |
