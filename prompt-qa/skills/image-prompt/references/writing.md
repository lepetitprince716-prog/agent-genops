# Writing prompts that do not look generated

A vague request gives the model no decisions, so it falls back to the average of its training
pictures: a centred bust looking at the camera, soft light from nowhere, saturated colour, detail
spread evenly. The five decisions in SKILL.md replace that average with choices. This page adds
examples and the reasons behind the rules.

## The five decisions

| Decision | Write | Not this |
|---|---|---|
| Moment | one thing happening now, half done | standing, smiling, looking at the camera |
| Light | one source (window, lamp, sky, fire) and where it falls | soft light, cinematic lighting |
| Camera | distance plus angle; the gaze may leave the camera | centred bust with eye contact |
| Style | one medium, artist tag or style LoRA | three artists, or "highly detailed, trending" |
| Colour | a muted base and one accent on a named thing | vibrant, colourful |

Before writing, name the picture you would draw without thinking, and make at least two of the
five decisions differ from it. Then tell the scene in one real-world sentence: who, where, and
why they are doing this. If that sentence sounds wrong, change the scene.

## The same picture in each form

The decisions: she is tying a scarf against the wind (moment), low sun from behind (light),
waist-up from slightly below (camera), cel-shaded anime (style), grey harbour with a red scarf
(colour).

**Tags** (NoobAI; add the quality tags from the model card where the lint names them):

```text
1girl, solo, tying scarf, red scarf, wind, hair blowing, grey coat, harbor, railing, backlighting,
sunset, from below, upper body, cel shading
```

**Either** (SDXL, Illustrious, Anima): tags or a sentence both work. Anima wants hair and eye
colour every time, `@artist name` for an artist style, no quality tags and no weights:

```text
1girl, long black hair, brown eyes, tying a red scarf in the wind, grey coat, harbor railing,
low sun behind her, from below, upper body, cel shading
```

**Sentences** (Flux, Qwen-Image, Z-Image, HiDream, Wan):

```text
Cel-shaded anime illustration. A young woman with long black hair ties a red scarf against the
wind at a grey harbour railing, the low sun behind her lighting the edges of her hair. Waist-up,
seen from slightly below.
```

## Why the rules

- **Nouns get drawn.** An accent written as "one yellow umbrella outside the window" drew open
  umbrellas inside a cafe; "a yellow scarf" did not. "Wiping fog off the window" drew a
  handkerchief and steam; "pressing her palm against the window glass" did not.
- **Negatives need cfg above 1.** At cfg 1 ComfyUI skips the unconditional pass, so the negative
  prompt is never read. Distilled and turbo models run at cfg 1: write only what you want.
- **Weights depend on the text encoder.** ComfyUI applies `(word:1.2)` for CLIP and T5 text
  encoders. For the language-model encoders of Qwen-Image, Z-Image, Flux 2 and most newer models
  it turns weight parsing off, and the brackets reach the model as characters. ComfyUI reads only
  round brackets; `[word]` and `{word}` are plain text everywhere. A Danbooru tag that contains
  brackets needs backslashes: `artoria pendragon \(fate\)`.
- **Quality tags belong to some cards only.** Illustrious and NoobAI cards list their quality
  tags, and Pony models expect the `score_9, score_8_up, ...` prefix. Models trained on captions
  get nothing from them except the generic look. On Anima a quality block reshuffled the
  composition with no gain in detail.
- **Look attractors** (bokeh, glowing, lens flare, sparkles, cinematic lighting, hyperrealistic,
  shiny skin, perfect face, vibrant colors) pull every picture toward the same look. Name the
  light source instead.

## Two or more people

Give each person their own sentence or tag group, with a place: "On the left, a tall man in a
grey coat holds an umbrella. On the right, a girl with short red hair points at the sea." A
single sentence with "respectively" swaps colours and held objects between people. Side-by-side
poses work far more often than hugs from behind, carries or spins.

## Text in the picture

Words such as sign, poster, label, logo, menu or banner invite letters, often garbled. If the user
wants no text, leave them out, end a sentence prompt with "no text", and put
`text, watermark, signature` in the negative prompt when cfg is above 1. If the user wants text,
put the exact words in double quotes and use a model whose preset mentions text (Z-Image Turbo,
ERNIE-Image, Ovis-Image, Ming-Image design: `comfy.py preset NAME` shows the notes).

## Checking the result

Look at the full-size image, not a thumbnail: where the light comes from, whether the shadows
agree, hands, hair ends, extra limbs, letters, and whether the scene makes sense. A hit changes
the one decision that caused it (another light, another camera, a word removed), not more
adjectives. Re-roll once, then show the user the image and say what is still wrong. Broken hands
and feet go to a repair pass, not to more re-rolls.
