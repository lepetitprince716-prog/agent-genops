# How each family reads a prompt

`prompt_lint.py --model FILE` knows the form, the weights and the quality tags of every family.
This page adds what we learned writing for the four families we use most: MOSS-Image, Krea 2,
Anima, and the SDXL line (SDXL, Illustrious, NoobAI, Pony). "In our renders" means our own
same-seed comparisons on a few prompts: good evidence for a habit, not a benchmark.

## At a glance

| | MOSS-Image | Krea 2 Turbo | Anima | SDXL line |
|---|---|---|---|---|
| Form | three short paragraphs of prose | plain sentences | tags with spaces, sentences, or both | Danbooru tags (plain SDXL also takes sentences) |
| Style | one sentence on how it is drawn | the look in words | a medium phrase at the start, `@artist` | artist and style tags |
| Quality tags | change nothing | not used | none | Illustrious and NoobAI: the card's; Pony: the score prefix |
| `(word:1.3)` | read as text | read as text | parsed, but barely changes anything | works |
| Negative prompt | works (cfg 2.5 to 3) | ignored (cfg 1) | works at cfg 4; ignored on Turbo (cfg 1) | works |
| Language | English (others untested) | English (others untested) | English only | English tags |

## MOSS-Image

- **Say how it is drawn, or you get a photograph.** In our renders a prompt with no medium came
  out as a photo even with `photorealistic, photograph` in the negative. Write one sentence on the
  medium, the line and the colour: "Anime-style cel-shaded illustration with clean linework".
- **Painterly media pull faces toward realism.** Watercolour, gouache, oil, pastel and coloured
  pencil gave realistic faces unless the sentence also said anime: "Anime-style watercolour of …",
  plus "Her face and figure are drawn in anime style with clean linework." Line-based looks (cel
  shading, manga ink, ligne claire, woodcut) kept their style without it.
- **Three short paragraphs:** the moment (who, doing what, wearing what), then camera and light,
  then how it is drawn and the colours. Shortening the prompt or turning it into tags cost
  adherence first: figures turned their backs and the accent colour spread to other things.
- **Artist names mostly do nothing.** Most `@name` tags and "in the style of" phrases left the
  picture unchanged. Change the style with medium words, or use a LoRA.
- **Hands: say what each hand touches, one thing per hand.** "Her left hand holds the knot while
  her right hand pulls the loose end." Two hands asked to do three things grew a third hand. Leave
  out finger counts such as "five fingers"; describe the action instead.
- **People:** a woman, a man, or the character's name. Age words change the face and the clothes
  more than you expect; describe what you want to see instead.
- Quality tags and year tags barely changed anything. The official templates ship a negative
  prompt (`nsfw, worst quality, bad anatomy, watermark, jpeg artifact`); it works at their cfg.

## Krea 2

- **Plain sentences.** `(word:1.3)` reaches the model as literal text.
- **Turbo runs at cfg 1, so the negative prompt is ignored.** Put what you want in the positive
  prompt. Krea 2 RAW runs at cfg 3.5, where a negative prompt works.
- In the official ComfyUI template a language model expands the prompt before the model reads it
  (on by default). If the picture ignores your exact words, compare with that step off.
- Turbo is made for 1024 to 2048 px per side; RAW for up to 1024 px.

## Anima

- **No quality or score tags.** In our same-seed comparisons `masterpiece, best quality,
  absurdres` and `score_9` added no detail and only reshuffled the composition.
- **Spaces, not underscores,** in artist, character and series names (`hatsune miku`), and `@` in
  front of an artist (`@artist name`). A LoRA's trigger word stays exactly as trained, underscores
  included.
- **English only.** Chinese prompts were not understood (wrong count, hair, scene); Japanese
  text tags turned the picture into manga panels with fake lettering.
- **Weights barely work.** `(word:1.5)` changed almost nothing and `(word:0.3)` greyed out
  colours. Say it in words: "vivid, deeply saturated", "large and prominent, filling the frame".
- **Hair and eye colour every time,** and state verbs plainly ("holding the umbrella overhead",
  not just "clear umbrella"). Unstated details drift from seed to seed. Strong warm backlight
  turned black hair brown in our renders; avoid it when hair colour matters.
- **Medium words work only as a strong opening phrase** ("Traditional watercolor painting on
  textured paper, visible pigment blooms, …"), and they change the surroundings more than the
  character's face and hair. For a full change of style, use a style LoRA.
- **Subject first, with an action.** Strong style or scene words can push the person out of the
  picture; "a girl rowing the boat" holds better than `1girl` followed by a list of scenery.
- Order from the model's author: count, character, series, then appearance; follow a character
  with their series. One sentence per person when there are two; `BREAK` is not needed.
- At cfg 4 the negative prompt is good at pulling a picture back from a realistic or 3D look
  (`realistic, photorealistic, 3d render`); it did not stop garbled text on signs.

## SDXL line

- **Danbooru tags, spelled as Danbooru spells them.** Invented or misspelled tags are noise. Plain
  SDXL fine-tunes also take sentences.
- **Illustrious:** the card's quality tags (`masterpiece, best quality`) and negative
  (`worst quality, bad quality`).
- **NoobAI:** the card's prefix (`masterpiece, best quality, newest, absurdres, highres, safe`),
  then tags in the card's order: count, character, series, artist, general tags. The v-pred
  version needs ModelSamplingDiscrete set to v_prediction with zsnr on, or pictures come out grey.
- **Pony:** the full score prefix (`score_9, score_8_up, score_7_up, score_6_up, score_5_up,
  score_4_up`) before the tags, and clip skip 2 (CLIPSetLastLayer at -2).
- Weights work on all of them: `(red scarf:1.2)`.

## The same picture in each family

The decisions: she ties a red scarf against the wind (moment), low sun from behind (light),
waist-up from slightly below (camera), cel-shaded anime (style), grey harbour with a red scarf
(colour). Each prompt below passes the lint for its family.

**MOSS-Image:**

```text
A young woman with long black hair stands at a grey harbour railing. Her left hand holds the knot
of a red scarf at her throat while her right hand pulls the loose end tight; the wind lifts her
hair and the hem of her grey coat.

Waist-up, seen from slightly below. The low sun sits behind her and outlines her hair and
shoulders; the harbour behind her lies in soft blue shadow.

Anime-style cel-shaded illustration with clean linework and flat colour, muted greys and blues,
the red scarf the only strong colour.
```

**Krea 2:**

```text
A young woman with long black hair ties a red scarf at her throat beside a grey harbour railing
while the wind lifts her hair and coat. The low sun behind her lights the edges of her hair.
Waist-up, seen from slightly below. Cel-shaded anime illustration in muted greys and blues, the
scarf the only strong colour.
```

**Anima:**

```text
Cel-shaded anime illustration, 1girl, solo, long black hair, brown eyes, grey coat, red scarf,
tying scarf, wind, hair blowing, harbor railing, backlighting, sunset, from below, upper body.
She holds the knot with her left hand and pulls the scarf tight with her right.
```

**Illustrious** (negative: `worst quality, bad quality`):

```text
masterpiece, best quality, 1girl, solo, long black hair, brown eyes, grey coat, red scarf,
tying scarf, wind, hair blowing, harbor, railing, backlighting, sunset, from below, upper body,
cel shading
```

**NoobAI:**

```text
masterpiece, best quality, newest, absurdres, highres, safe, 1girl, solo, long black hair,
brown eyes, grey coat, red scarf, tying scarf, wind, hair blowing, harbor, railing, backlighting,
sunset, from below, upper body
```

**Pony:**

```text
score_9, score_8_up, score_7_up, score_6_up, score_5_up, score_4_up, 1girl, solo,
long black hair, brown eyes, grey coat, red scarf, tying scarf, wind, hair blowing, harbor,
railing, backlighting, sunset, from below, upper body
```
