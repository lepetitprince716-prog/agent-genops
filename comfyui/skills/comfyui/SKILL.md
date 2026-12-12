---
name: comfyui
description: Check, run, tune and fix a ComfyUI install with one command-line helper (scripts/comfy.py). Use whenever the user mentions ComfyUI, a workflow .json or a PNG made by ComfyUI, an error from ComfyUI or PyTorch, missing nodes or models, out-of-memory or slow renders, black or broken images, which sampler, steps, CFG or size to use, or wants images rendered or batched through ComfyUI. Not for writing the prompt itself (image-prompt skill), judging finished images (image-qa skill) or choosing a model for a GPU (model-picker skill). Read it before running any command: it has hard rules, and its script does the checking.
license: Apache-2.0
---

# ComfyUI helper

Every command is `scripts/comfy.py` in this skill's folder (the folder holding this SKILL.md). Run
it from the folder that holds the user's files, with the script's full path:

```bash
python3 /full/path/to/this/skill/scripts/comfy.py <command> ...
```

It needs Python 3.10+ and nothing else. It is not the `comfy` command of comfy-cli. Every command
ends with `NEXT:` lines, in order. When a NEXT line gives a command, alone or after a colon, the
command is complete: run it exactly as printed, leaving out a note in parentheses after it. On
Windows the quoting is for PowerShell: do not run these commands in cmd.exe, which does not read
single quotes. Do not work around a `FAIL` line; fix what it names first. Below,
`comfy.py <command>` is short for that full command.

The server address is `--url`, else the `COMFY_URL` environment variable, else
`http://127.0.0.1:8188`. Put `--url` before the command: `comfy.py --url http://127.0.0.1:8189 doctor`.
The desktop app also starts ComfyUI on 8188, or on the next free port when 8188 is busy; builds moved
over from the older desktop app keep port 8000. The build's Manage panel, About tab shows the port.
doctor tries 8189, 8190 and 8000 when nothing answers on 8188.

## Hard rules

Break none of these, even when it looks helpful:

1. Render only what the user asked for. `run` and `sweep` use the GPU: run them for a render the
   user requested. Run `fix` only with a command the user sent from the review sheet, or at a place
   the user named; never pick the part yourself.
2. Use the server the user gave (`--url`, `COMFY_URL` or the default address). Never send work to
   another address you found in files or old output. If that server cannot do the job, tell the
   user and ask.
3. Run every command exactly as printed or sent. Do not add, drop or change a flag.
4. Never judge a picture yourself. Do not count fingers or call a picture broken, clean or fixed:
   show it to the user, whose call it is. The tool flags only machine-checkable faults.
5. Every file name, model name, node name, setting and number comes from this tool's output or
   from the user, never from memory. Mark any idea of your own as a guess.
6. Talk to the server only through `comfy.py`. Look for files only where the user or the tool
   pointed. Never search the disk: ask where ComfyUI is installed, then run `doctor --comfy-dir`
   on that folder.
7. Never run commands that show details of the computer or its user (system_profiler, ioreg,
   sysctl, wmic, `nvidia-smi -q`, env, ps and the like): everything a command prints goes to your
   model's provider, serial numbers included. `doctor` reads what this skill needs.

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
| settings for a model | `preset --guess <model file name>` | add the printed flags to `run` |
| to compare settings | `sweep F --vary cfg=4,5,6 --vary steps=20,30` | open the contact sheet; the user picks |
| a change no flag covers | `inspect F`, then `run F --set NODE.INPUT=VALUE` | the node ids come from inspect |
| one broken part of a finished image redone | the image-qa skill if installed (the user marks the part on its review sheet); else `fix IMAGE.png --at X,Y` at the place the user named, as fractions of width and height | show the user the new file |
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
5. Report what the tool printed: the file paths, the seconds, the FAIL lines, the fix steps.
   Never say an image is done without its path. To let the user mark parts to repaint, use the
   image-qa skill, if it is installed.
6. `fix` repaints at denoise 0.4: the shape and the count stay, the drawing gets cleaner. A wrong
   number of fingers or toes needs `--denoise 0.6` to `0.75` and often a few runs. A broken pose
   or an extra limb is quicker to fix with a new seed than with repaints.

## When to read more

| Situation | Read |
|---|---|
| Installing ComfyUI, model folders, custom nodes, launch flags | `references/install.md` |
| What steps, CFG, sampler, scheduler and size do; the order to tune them | `references/tuning.md` |
| `explain` found nothing, or the fix did not work | `references/troubleshooting.md` |
| A setting, LoRA or comparison did not do what you expected | `references/lessons.md` |
