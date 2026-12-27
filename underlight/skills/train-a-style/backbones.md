# Base models: caption format, loader and the mistakes they cause

Purpose: what differs per base family, so you caption, load and evaluate each one correctly.
Read when: you caption for a new base, choose a loader, change precision or switch to another base.

The stage rules in [for-publishing.md](for-publishing.md) apply to every family. Training values are in
[practice](practice.md#configure-training). Take steps, CFG, sampler, shift and canvas from the base model's own card
and write them in the manifest. A config states what you expect. Only the training log proves what took effect.

Keep a table of base files: for each file its hash, its role (training base, evaluation base, text encoder, VAE) and,
for a converted file, the original it came from. The measuring-setup check reads it.

| Family | Caption format | Blank prompt | Loader | Train on | Evaluate on |
|---|---|---|---|---|---|
| MOSS-Image | Short content sentences | `one woman` | `LoraLoaderModelOnly` | Official Base checkpoint, BF16, pinned revision. Never the SFT build | The registered derived file (quantised by default), registered as derived from the training base. At the first article, judge the look-alike set once more on the BF16 path |
| Anima | Tag list in six sections | `safe, 1girl, solo` | `LoraLoaderModelOnly` | The v1.0 base. Never the preview build | The same v1.0 base file |
| Krea 2 | Short content sentences | `one woman` | `LoraLoaderModelOnly` | Krea 2 Raw | Krea 2 Turbo, which people draw with. A trial: no first article has passed yet |
| SDXL, Illustrious | Tag list | Not fixed | Not fixed | The checkpoint's own base | The same checkpoint |

Never stand in a third-party fine-tune for the training base or the evaluation base. Whatever file you evaluate on must
be registered as derived from the training base. Use the loader in the table: a bypass loader is right only where a
base's own entry says so.

## MOSS-Image

Checkpoint: `OpenMOSS-Team/MOSS-Image-Base`.

- Captions are short sentences with content only: who, clothing, action, shot size, setting, light. No tag strings, no
  style prefix, no medium opening and no negative words that prop up the style. Props that are in the training images
  but not in the captions tend to leak into other images, so write them in.
- With no trigger and a very short plain-background prompt, this base can fall back to a photographic look. A prefix
  such as "An anime illustration of" pulls the style back and hides the failure, so the style looks learned when it is
  not. Leave it out of test prompts and fix the data or the recipe instead.
- Train on the BF16 original at a pinned revision. The checkpoint is several files (diffusion shards, text-encoder
  shards, VAE, tokenizer). Check every file's sha256, because one shard's hash is not the model's identity. A merged
  single file and the SFT build are outside the recipe: the SFT build is a different model from the one this recipe trains.
- Evaluate on the registered derived file, quantised by default. At the first article, render the look-alike set again
  on the BF16 path and judge both. If the two paths agree, later runs use the quantised path only.
- On a quantised path the null arm (same loader, strength 0.001) can still differ slightly from the bare base. Compare
  the LoRA arm with the null arm, and use the bare base only to measure that disturbance. Otherwise the disturbance is
  read as LoRA effect.
- Use `LoraLoaderModelOnly`. A bypass loader alone drops the fused q/k/v weights: the log lists them as not loaded.
- Two pairings of text encoder and negative prompt are in use: a quantised text encoder with the fixed negative prompt,
  or a BF16 text encoder with an empty negative prompt at 50 steps. Pick one, write it in the manifest and never mix
  them inside one comparison, because differences that belong to the encoder are read as the LoRA's.
- Evaluation renders use 50 steps. ComfyUI example templates ship their own steps, CFG and shift, so choose one set,
  hold it fixed for every arm and write it in the manifest. A canvas to start from: 832 x 1248.
- To skip a layer with skip-layer guidance, set `single_layers="22"`. Filling `double_layers` does nothing on this
  base. Check any such switch by re-sampling and seeing the pixels change.
- Some ai-toolkit versions force alpha to equal rank: `linear_alpha` then has no effect and the saved file has no alpha
  key. Read the effective alpha from the log and the weights.
- Whether to exclude layer 22 from training is undecided. ai-toolkit's default MOSS-Image template excludes
  `layers.22.`, and one recipe in [practice](practice.md#configure-training) trains it while another leaves it out. If
  you test it, change only that and compare against a run that trains it. Look for `layers.22.` in the log or the
  exported weights to see what was trained. Skipping a layer at inference and excluding it from training are different
  things.
- Several adapter modules can land on one fused weight, so modules and patches differ. Compute the expected patch count
  from the key map and never copy another LoRA's count, or you get a false dropped-key alarm or a false pass.

## Anima v1.0

Checkpoint: `circlestone-labs/Anima`, the v1.0 base.

Caption format, following the model card's prompting section:

- A tag list in six sections, in this order: quality, meta, year and rating tags; number of people; character; series;
  artist; general tags. Training captions leave out quality words and meta tags and write only the rating tag the model
  card defines, for example `safe`. A quality, year or medium word ties the style to a word that is absent at
  inference.
- Lowercase, with spaces instead of underscores. A literal expression such as `^_^` stays as written.
- The trigger word goes in the artist section with an `@` prefix, not at the front. The people count comes before the
  character.
- Parent and child tags (`gloves`, `red gloves`, `fur-trimmed gloves`) stay together. Do not deduplicate. Text tags
  such as `twitter username` follow the signature record from the freeze.
- The order inside a section has not been measured. Pick one convention and keep it.

Tag sources:

- Use one tag source rule per dataset. Images with a human-tagged post use those tags, split by category. For images
  without a post, a tagger may propose tags, and a strong vision model or a person confirms every tag against the
  picture (see Caption in [practice](practice.md#caption)). In one small test (three images, one tagger) the draft tags
  missed a recent character and props, misread a colour and added style words such as sketch and monochrome.
- Remove author names, meta tags, and style or medium words. Keep character and series in their sections.
- Do not delete an accurate content tag only to pass a prompt-vocabulary check, because the LoRA then absorbs that
  content. Change the prompt instead.
- The manifest records the format version, each image's tag source and every removed tag.
- This sets a format. We have no measurement showing that raw tag lists hurt style learning.

Base, loader and settings:

- Train and evaluate on the v1.0 base. Evaluating on the preview build while training on v1.0 measures a different
  model. Use `LoraLoaderModelOnly`, not a bypass or tag-remapping loader.
- The blank prompt is `safe, 1girl, solo`. With a trigger, insert it by slot and do not join it as prose, or the arm
  tests something else. All test-set prompts for this base are tag lists. A canvas to start from: 896 x 1280.
- Do not train Anima on a distilled turbo variant, and do not use Prodigy: both failed the checks in earlier trials.
- A recipe that won on one artist is not validated across artists. Training values to start from are in
  [practice](practice.md#configure-training).
- On a 16 GB card under Windows, keep gradient checkpointing on. Without it memory spills into shared system memory and
  training slows down badly.

## Krea 2

Train on Krea 2 Raw. The finished LoRA is loaded with Krea 2 Turbo.

- Captions are short content sentences, as for MOSS-Image. The blank prompt is `one woman`.
- Raw has the full schedule that training needs; Turbo is shortened to a few steps and is only for drawing. No first
  article has confirmed a recipe yet.
- Use `LoraLoaderModelOnly`, never the bypass loader.
- We have no tested training values for this base. Read the real rank and alpha from the trainer log, because some
  ai-toolkit versions force alpha to equal rank here too. Do not carry MOSS-Image numbers over: the rank, scale or step
  count would be wrong with no error. Start from the trainer's example config for this base, change only the dataset
  path and the step count, and record the values from the log.
- Turbo is a few-step model, so take its step count and CFG from the model card. Use the same fixed negative prompt as
  for the other bases. At CFG 1 it does not change the image. A canvas to start from: 832 x 1216.
- Save checkpoints at three or more training steps and choose one with the rule in
  [practice](practice.md#choose-the-checkpoint).

## SDXL and Illustrious

We have not run this family through the whole line, so there is no tested recipe, loader note or base file. The points
below are general practice, not results from our runs. Captions are tag lists with the same content-only rules and
caption checks as Anima. Follow the checkpoint's own card for tag order, steps, CFG, sampler and canvas.

- Before training, find out whether the checkpoint predicts noise (epsilon) or velocity (v-prediction). The trainer and
  the render graph must both match it. A v-prediction checkpoint needs a ModelSamplingDiscrete node (sampling
  v_prediction, zsnr true) right after the checkpoint loader. Without it images come out grey and washed.
- The stock SDXL VAE in half precision can give black or NaN images. Use the fp16-fix SDXL VAE, or run the VAE in full
  precision.
- Start from the trainer's defaults for the base, change one variable at a time and judge with the checks in
  [for-publishing.md](for-publishing.md). Treat the recipe as a trial until two subjects pass.

## After switching the loading path or precision

- Check that the render parameters, loader nodes and base files match the run record before you compare images.
- Read the load and dropped-key messages in this run's log. Keep the positive control, the null arm and the bare base as
  three separate things.
- A precision or path change needs a new measuring-setup check. Mark conclusions made on the old path for re-review.
