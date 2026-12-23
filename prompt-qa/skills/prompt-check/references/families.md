# What a family reads

`prompt_lint.py --model FILE` knows the form, the weights and the quality tags of every family. How to
write for MOSS-Image, Krea 2 and Anima is on the writing cards of the skill `picture-prompt`. This page
adds what those cards leave out: the tag models of the SDXL line, settings that change what a model
reads, and how ComfyUI treats the text. "In our renders" means our own same-seed comparisons on a few
prompts: good evidence for a habit, not a benchmark.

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

One picture for each: she ties a red scarf against the wind, low sun from behind, waist-up from
slightly below, a grey harbour.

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

## Where the version decides

- **A negative prompt needs cfg above 1.** At cfg 1 ComfyUI skips the negative pass. Turbo and distilled
  versions run there. MOSS-Image without the quick LoRA (cfg 2.5 to 3), Krea 2 Raw (cfg 3.5) and Anima
  Base or Aesthetic (cfg 4) do read one. On Anima it pulls a picture back from a realistic or 3D look
  (`realistic, photorealistic, 3d render`); it did not stop garbled text on signs.
- **Krea 2:** in the official ComfyUI template a language model expands the prompt before the model
  reads it, on by default. If the picture ignores your exact words, compare with that step off. Turbo is
  made for 1024 to 2048 px per side, Raw for up to 1024 px.
- **Anima:** a LoRA's trigger word stays exactly as trained, underscores included, while every other
  name is written with spaces.

## How ComfyUI treats the text

- **Weights depend on the text encoder.** ComfyUI applies `(word:1.2)` for CLIP and T5 text encoders.
  For the language-model encoders of Qwen-Image, Flux 2 and most newer models it turns weight parsing
  off, and the brackets reach the model as characters. ComfyUI reads only round brackets; `[word]` and
  `{word}` are plain text everywhere. A Danbooru tag that contains brackets needs backslashes:
  `artoria pendragon \(fate\)`.
- **Look words** (bokeh, glowing, lens flare, sparkles, cinematic lighting, hyperrealistic, shiny skin,
  perfect face, vibrant colors) pull every picture toward the same look. Name the light source instead.
- **Two people:** a single sentence with "respectively" swaps colours and held objects between them.
  Side-by-side poses work far more often than hugs from behind, carries or spins.
- **Letters:** sign, poster, label, logo, menu or banner invite text, often garbled.
