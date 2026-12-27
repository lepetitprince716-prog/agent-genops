---
name: image-prompt
description: Write or fix a text-to-image prompt for a local model in ComfyUI (SD 1.5, SDXL, Illustrious, NoobAI, Pony, Anima, MOSS-Image, Krea 2, Flux, Qwen-Image, Z-Image, HiDream, Wan and others). Picks tags or sentences for the model family, makes five picture decisions, and checks the prompt with prompt_lint.py before anything is rendered. Use when the user asks for a prompt, wants one improved, or a render does not show what they asked for.
license: Apache-2.0
---

# Prompts for local image models

`scripts/prompt_lint.py` checks a prompt against the rules of its model family and prints FAIL,
WARN and NEXT lines. Run it by its full path, from the user's folder:
`python3 /full/path/to/this/skill/scripts/prompt_lint.py "the prompt" --model <model file name>`.
It needs Python 3.10+ and the comfyui skill, which holds the family table it reads: the plugin and
this repository already provide it; when copying skills by hand, copy the folder that holds the
comfyui skill's `SKILL.md` and `scripts/` (`comfyui/skills/comfyui` in this repository) beside
this skill's folder, keeping the name `comfyui`; the top-level `comfyui/` folder of the repository
is not that folder.
A NEXT line that is a command is complete: run it as printed. On Windows the quoting is for
PowerShell: do not run these commands in cmd.exe, which does not read single quotes.

## Hard rules

1. Take the family and its facts from the lint's output and from that family's own section of
   `references/families.md`. Never carry one family's rule over to another.
2. Lint every prompt before you show it, and fix every FAIL.
3. Render only when the user wants images, and one image first.
4. Never judge a rendered picture yourself (hands, faces, broken or clean): show it to the user.

## Steps

1. **Find the family.** Pass the model's file name with `--model`; the lint prints the family,
   its prompt form, whether weights work, and the cfg it was tested at. Take the file name from
   the workflow or from `comfy.py models`, never from memory.
2. **Make five decisions** and show them to the user in one line before writing. A vague request
   ("a nice picture of a girl") is yours to fill in: decide all five and go on, without sending
   questions back; the user changes the line if they want something else.
   - moment: an action half done (reaching for the door handle), not "standing, smiling"
   - light: one real source and where it falls (low sun from the left through the window)
   - camera: distance and angle (waist-up, slightly from below)
   - style: one medium or look (gouache on paper, 35mm film photo, cel-shaded anime)
   - colour: a muted base and one accent on something already in the picture (a yellow scarf)
3. **Write it in the family's form** (table below). `references/writing.md` has examples;
   `references/families.md` has what we learned for MOSS-Image, Krea 2, Anima and the SDXL line.
4. **Lint it.** Fix every FAIL. Fix each WARN, or tell the user why you keep it.
5. **Render one image** when the user wants images. Pass `--workflow <API workflow file>` to the
   lint and it prints the exact `comfy.py run ... --count 1` command once the prompt passes. Look at the image, change
   one thing, render again.

## Forms

| The lint says | Write | Example |
|---|---|---|
| form tags (NoobAI, Pony) | Danbooru tags, commas, in the order the model card gives | `1girl, solo, red scarf, leaning on railing, harbor, dusk` |
| form either (SD 1.5, SDXL, Illustrious, Anima, MOSS-Image, NetaYume) | tags, short phrases, or sentences | `1girl, red scarf, leaning on a railing at a harbor at dusk` |
| form sentences (Flux, Qwen-Image, Z-Image, HiDream, Wan, most newer models) | one to three plain sentences | `A woman in a red scarf leans on a harbor railing at dusk, low sun behind her.` |
| form xml (NewBie) | the XML sections from the model's docs | |

## Rules

1. Every noun gets drawn. "No hat" can add a hat. Put unwanted things in the negative prompt,
   and only when cfg is above 1: at cfg 1 ComfyUI skips the negative prompt.
2. Put colour and light on things that are already in the scene, never on an added prop.
3. Write an action as which body part touches what: "pressing her palm against the window
   glass", not "wiping the window".
4. `(word:1.2)` works only where the lint says "weights applied". Where it says "weights plain
   text", say it in words ("a large, bright red scarf").
5. Add quality tags only when the lint names them from the model card (Illustrious, NoobAI,
   Pony's score prefix). Never on Anima.
6. People: give each person hair colour and length, eye colour, clothes and what they hold. Two
   people: one sentence each, with their place ("On the left ... On the right ...").
7. If the user wants no text in the picture, avoid sign, poster, label and logo; in a sentence
   prompt end with "no text".
8. Keep the user's own words. If one of them pulls toward the generic look (bokeh, cinematic
   lighting, masterpiece), say so once and keep it. Rewrite the user's own prompt only after
   showing them the new one and getting their yes.
9. Keep what the user asked for as bold as they asked. Never swap it for a safer stock scene:
   a cafe table, a cup in both hands, standing and smiling at the camera.
10. One change per render, and tell the user what you changed.
11. With every picture, give the user the prompt and the settings it was rendered with.

## When to read more

| Situation | Read |
|---|---|
| Examples per form, two people, text in images, the generic AI look | `references/writing.md` |
| MOSS-Image, Krea 2, Anima, SDXL, Illustrious, NoobAI or Pony: how each reads a prompt, one picture written for each | `references/families.md` |
| The image has broken hands or feet | the image-qa skill, if it is installed |
