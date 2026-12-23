---
name: model-picker
description: Picks image models that fit a GPU and its system RAM from the command line, with the files to download, their ComfyUI folders and their terms. Use it for a ComfyUI without the Underlight desk, on a server, on another computer or on a Mac, when the user asks which model suits their card or whether one is too big. Not when the desk is connected (its tools list_models and get_ready answer for that computer and fetch the files), not for the settings of a model already chosen (comfyui skill) and not for writing prompts (picture-prompt skill). Read it before checking the hardware yourself, because its script reads the GPU and RAM.
license: Apache-2.0
---

# Models that fit this computer

`scripts/pick.py` lists, for anime, general and editing pictures, the build that fits the user's
GPU memory and system RAM, with each file's ComfyUI folder, size and download page. Run it by its
full path: `python3 /full/path/to/this/skill/scripts/pick.py` (`python` on Windows). It needs
Python 3.10+ and the comfyui skill, which holds the model file table it reads: the plugin and this
repository already provide it; when copying skills by hand, copy the folder that holds the comfyui
skill's `SKILL.md` and `scripts/` (`comfyui/skills/comfyui` in this repository) beside this skill's
folder, keeping the name `comfyui`; the top-level `comfyui/` folder of the repository is not that
folder. A copy by hand also needs the model list, `underlight/models/models.json` of the repository,
in this skill's `data/` folder. A link to this folder needs nothing more.

When a NEXT line gives a command, alone or after a colon, the command is complete: run it as
printed. On Windows the quoting is for PowerShell: do not run these commands in cmd.exe, which does
not read single quotes. A NEXT line in words tells you what to do first.

## Hard rules

1. Recommend only what `pick.py` printed: build names, file names, sizes and pages. Never a model
   from memory.
2. Never guess the GPU memory, and never look it up yourself with system tools (system_profiler,
   sysctl, wmic, nvidia-smi, ps and the like): everything a command prints goes to your model's
   provider, serial numbers included. `pick.py` reads what it needs; when it cannot, ask the user.
3. Download nothing until the user has picked a build and agreed to its download size: the files
   are many gigabytes.

## Steps

1. Run `pick.py` with no flags. It asks a running ComfyUI, or reads this computer's GPU and RAM
   itself. For another computer, or when it asks you to, use the user's numbers: `--vram 8 --ram 32`
   for a graphics card, `--mac 24` for a Mac with Apple silicon. Add `--want anime`,
   `--want general` or `--want edit` for one use only.
2. Show the user what it printed: each use's OK line with its files, sizes, pages and terms, and any line
   saying a build fits the GPU but needs more RAM. When a use has no OK line, pass its WARN line on
   as printed and suggest nothing else.
3. After the user has downloaded a build into the folders shown, run the `preset --guess` line for
   that use, then render one picture with the comfyui skill. A user with no ComfyUI yet goes on
   with the comfyui skill's `references/first-image.md`, from its step 2.

## How it decides

The builds, their files, sizes, needs and terms come from the model list the Underlight desk uses,
`underlight/models/models.json`, in its order. A build with special terms comes after the others and
says so. A build that leaves too little system RAM for other programs goes behind one that does not.

A build marked untried is an estimate: its diffusion model plus 1.5 GB fits in GPU memory, and all
its files plus 4 GB fit in system RAM. That covers every build on a Mac, where two thirds of the
memory count as GPU memory, and the few builds in `data/picks.json` for cards larger or smaller than
the list was made for. Tell the user when a pick is untried.
