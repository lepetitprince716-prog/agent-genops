---
name: prompt-check
description: Checks a finished image prompt with a script (prompt_lint.py) against what its model family can read, before anything is rendered through ComfyUI's API. It finds quality tags the family ignores, weights read as text, clashing counts, a negative prompt at cfg 1 and tags where sentences belong, for 71 families such as SD 1.5, SDXL, Illustrious, NoobAI, Pony, Anima, MOSS-Image, Krea 2, Qwen-Image and Wan. Use it when you are about to render with comfy.py, when a batch of prompts needs checking, or when the prompt is for a tag model without a writing card. Not for turning an idea into a prompt (picture-prompt skill), and not needed when the Underlight desk draws, because its cards bring their own writing rules.
license: Apache-2.0
---

# Check a prompt before it is rendered

The skill `picture-prompt` writes the prompt. This one checks it with a script:

```bash
python3 /full/path/to/this/skill/scripts/prompt_lint.py "the prompt" --model <model file name>
```

It needs Python 3.10+ and the comfyui skill, which holds the family table it reads: the plugin and
this repository already provide it; when copying skills by hand, copy the folder that holds the
comfyui skill's `SKILL.md` and `scripts/` (`comfyui/skills/comfyui` in this repository) beside
this skill's folder, keeping the name `comfyui`; the top-level `comfyui/` folder of the repository
is not that folder. A NEXT line that is a command is complete: run it as printed. On Windows the
quoting is for PowerShell: do not run these commands in cmd.exe, which does not read single quotes.

## Steps

1. Take the model's file name from the workflow or from `comfy.py models`, never from memory, and
   pass it with `--model`. The first line of the answer names the family, the form it reads, whether
   weights work and the cfg it was tested at.
2. Fix every FAIL. Fix each WARN, or tell the user why you keep it.
3. With `--workflow <API workflow file>` a prompt that passes prints the exact
   `comfy.py run ... --count 1` command. Render only when the user wants a picture, one first.
4. Show the user the picture together with the prompt and the settings. Never judge it yourself.

## Forms

| The check says | Write | Example |
|---|---|---|
| form tags (NoobAI, Pony) | Danbooru tags, commas, in the order the model card gives | `1girl, solo, red scarf, leaning on railing, harbor, dusk` |
| form either (SD 1.5, SDXL, Illustrious, Anima) | tags, short phrases, or sentences | `1girl, red scarf, leaning on a railing at a harbor at dusk` |
| form sentences (Flux, Qwen-Image, HiDream, Wan, most newer models) | one to three plain sentences | `A woman in a red scarf leans on a harbor railing at dusk, low sun behind her.` |
| form xml (NewBie) | the XML sections from the model's docs | |

## Rules

- A family's facts come from the output of the script and from [families.md](references/families.md).
  Never carry one family's rule over to another.
- The user's own words stay. If one of them pulls towards the generic look (bokeh, cinematic
  lighting, masterpiece), say so once and keep it. Rewrite a prompt of theirs only after they have
  seen the new one and said yes.
- One change per render, and say what you changed.

[families.md](references/families.md) holds what the script cannot check: the SDXL line tag by tag,
the versions of MOSS-Image, Krea 2 and Anima that read a negative prompt, and why weights work on
some models only.
