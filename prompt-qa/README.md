English | [中文](README.zh-CN.md)

# Prompts and picture checks

Two agent skills for ComfyUI driven through its API, for example on a server. **prompt-check** runs
`prompt_lint.py` over a finished prompt before anything is rendered. **image-qa** puts the finished
pictures on a review sheet where you click what needs a repaint, and sends those parts back to ComfyUI.

The prompt itself is written with [picture-prompt](../underlight/skills/picture-prompt/SKILL.md). In
the [Underlight desk](../underlight/) the card "Circle it" repaints a marked place, so nobody needs
either skill there.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="../assets/ask-prompt-qa-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="../assets/ask-prompt-qa-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="../assets/ask-prompt-qa-dark.svg">
    <img alt="You ask: Check this prompt for Qwen-Image: masterpiece, best quality, 1girl, (red scarf:1.3), standing in the rain, no umbrella. Script checks: WARN this family reads sentences, and the prompt is a tag list: write one to three plain sentences (who, doing what, where, light, style). FAIL weights (red scarf:1.3): ComfyUI turns weight parsing off for this family's text encoder, so brackets and numbers reach the model as text. Say it in words (a large, bright red scarf). Agent follows: NEXT: rewrite the prompt so that no FAIL line is left, then run this command again with the new prompt" src="../assets/ask-prompt-qa-light.svg" width="830">
  </picture>
</p>

The command behind this check:

```bash
python3 skills/prompt-check/scripts/prompt_lint.py "masterpiece, best quality, 1girl, (red scarf:1.3), standing in the rain, no umbrella" \
    --model qwen_image_fp8_e4m3fn.safetensors
```

## Install

Both skills need Python 3.10 or newer and the [comfyui skill](../comfyui/skills/comfyui/) beside
them, copied under the name `comfyui`: they read its model family table and use its PNG reader and
ComfyUI client.

| You use | Do this |
|---|---|
| Claude Code (also with DeepSeek as the model), or another agent that loads skills from a folder | copy `skills/prompt-check/`, `skills/image-qa/` and `../comfyui/skills/comfyui/` side by side into the agent's skills folder, for example `.claude/skills/` in your project |
| pi | `pi --skill prompt-qa/skills/prompt-check --skill prompt-qa/skills/image-qa --skill comfyui/skills/comfyui` |

## prompt-check

The script finds the model family from the model file name and checks the prompt against it.
`--workflow F` makes a passing check print the `comfy.py run` command for one image.

| The lint checks | For example |
|---|---|
| form | a tag list for a family that reads sentences, sentences for a tag family |
| quality tags | `masterpiece` on Anima (fails), `score_9` outside Pony, a Pony prompt without its score prefix |
| weights | `(x:1.3)` where ComfyUI passes brackets to the model as text; `[x]` and `{x}`, which ComfyUI never reads as weights; tag names with brackets that need backslashes |
| people | two different counts (`1girl`, `2girls`), `solo` with two people, a character without hair and eye colour on Anima |
| negatives | a negative prompt at cfg 1, where ComfyUI skips it; `no hat` in the positive prompt |
| look words | `bokeh`, `glowing`, `hyperrealistic` and other words that pull every picture to the same look |
| text | `sign`, `poster`, `logo` without the words in quotes |

What each family reads (form, whether weights work, quality tags) comes from the `prompt` field of
the comfyui skill's [`presets.json`](../comfyui/skills/comfyui/data/presets.json), checked against
the text encoders in ComfyUI's source.

[`families.md`](skills/prompt-check/references/families.md) covers the tag models of the SDXL line
(SDXL, Illustrious, NoobAI, Pony) with a prompt for each, and what a version or a setting changes about
how a model reads.

## image-qa

```text
$ python3 qa.py prepare shot1.png shot2.png --out qa
== qa.py prepare
OK   2 picture(s) on the review sheet /home/me/renders/qa/sheet.html
NEXT: show the user the sheet: python3 -m webbrowser -t file:///home/me/renders/qa/sheet.html
NEXT: then stop and wait: the user clicks the parts to repaint and sends you the commands from the bottom of the sheet. Run each exactly as sent. Repaint nothing the user did not mark; if you see a problem, tell the user so they can mark it
```

The sheet shows the pictures in the order given. Clicking a broken part of a picture marks a square
around it (click the square again to remove it), and the bottom of the page collects one command per
picture, such as `comfy.py fix shot1.png --at 0.17,0.46 --at 0.62,0.80`. A picture that is one flat color is
marked as a broken render; a PNG without its workflow is marked as one that cannot be repainted.

`comfy.py fix` crops each marked square, renders it again with the picture's own workflow at the model
family's size (denoise 0.4 by default), and pastes it back with soft edges into a new file. It uses
only core ComfyUI nodes.

In our tests a vision model's notes did not reliably tell broken hands from good ones, so the person
looking at the sheet decides. A model that can see images may still add notes (`qa.py notes`), which
appear under each picture. With DeepSeek, deepseek-flash takes images and deepseek-v4-pro does not
(December 2026).

## Tests

```bash
cd prompt-qa && python3 -m unittest discover -s tests
```

The tests need the comfyui module of this repository next to this folder; no GPU or ComfyUI
install is needed.
