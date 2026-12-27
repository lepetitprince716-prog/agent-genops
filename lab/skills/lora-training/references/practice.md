# LoRA training practice

Purpose: the concrete work for each stage, in order, and what to record.
Read when: you are doing a stage from [SKILL.md](../SKILL.md), or a check from it failed and you need to know why.

[SKILL.md](../SKILL.md) has the principles, the stage table, the pass rules and the verdicts. This file says how to do
each stage. Per-base details are in [backbones](backbones.md).

## Scripts you will need

Write each as a short program, or use your trainer's tool. In the order a run needs them:

| Script | Input | It prints |
|---|---|---|
| Collect and split check | Source table, work-family table, image folders | Missing source fields, files that do not decode, near-duplicate pairs, and any identical file or work family on both sides of the split |
| Selection sheet | Keep, remove (with reasons) and holdout lists | The numbered sheet's path and version. Fails on a number that is not on the sheet |
| Freeze | The confirmed keep list and the originals | The manifest path, the image count and one sha256 per image |
| Caption check | Captions, the medium and style word list, the trigger word | Images without exactly one caption, style or medium words found, opening-phrase shares, the 10 captions for the spot check |
| Test-set freeze | The six prompt groups, seeds and reference paths | The test-set file's path and sha256. Later runs refuse prompts that are not in it |
| Config diff | The recipe and this run's config | Every difference. Fails on any outside the allowed ones |
| Log and weight check | The training log and the weight file | Effective rank, alpha, learning rate, trained layers, image count, first-50-step loss. Module count, all-zero matrices, non-finite values |
| Render | Test-set file, LoRA file, base files | Every cell in all arms, a manifest with all render parameters, the cell count against the plan |
| Setup check | Golden sample, positive control samples, this run's load log, the base-file table | SSIM, dropped keys, patches expected and found, base consistency |
| Judge packets | The manifest and the question texts | Original-size, metadata-free, shuffled images with neutral names, and a separate key file for the identity map |
| Vote count | The key file and the judges' answers | Judge validity, the look-alike table, the effect count and the verdict file |

## Before you start

- Fill the project card before you collect material, render or train: LoRA type; the base model's file name and sha256
  (download the base first, because its hash is part of the card); the target and where its originals live; the recipe
  id; the success criteria ([SKILL.md](../SKILL.md)); compute budget; planned device; release destination.
- Add three source notes: what the target is; where the material comes from and how authorship was confirmed; and why,
  if the original works are not used. If the person named an artist or property, the originals come first.
- Keep a recipe table, one row per recipe, looked up by base and LoRA type. With no recipe for this base and type, look
  up current public practice, record the sources and name the one variable you will test.
- Run record: one small JSON file per LoRA version, next to the dataset. It holds the base files' names and sha256, the
  recipe id, the evaluation settings, the exact judge questions and, for each stage, the output path and the check
  result. Record a sha256 only for the base files, the weights, the frozen dataset manifest and the test set. Every
  other file goes in by path. A missing entry is a warning and never stops a GPU job.

## Collect material

- Record per image: source URL or post id, fetch date and original size. Take the version closest to the original,
  never a recompressed relay copy, because the LoRA learns the loss.
- Confirm the author. Use the artist's exact site tag so a bare name does not pull in other people's work, record the
  tag-to-artist mapping in the source table and list unconfirmed authors separately.
- Never rewrite originals. Give every work a work-family id and attach every other version to it: alternates, crops,
  resized and transcoded copies, recolours. Link each crop to its parent. Check synthetic images (extended or
  outpainted ones) side by side against the original before they enter.
- Coverage table: counts per subject, shot size, lighting and background, with the gaps written down. Fill gaps from
  the original source, not from derivatives.
- Counts. Fewer than 20 valid images: no dataset. 20 to 23: hold out 4. 24 or more: hold out 6. In this repository
  `lab/training/pretrain_gate.py` asks for more (55 for a style) unless `--min-images` says otherwise. The training pool has
  no hard cap, so take the whole supply. Choose the holdout now, stratified by period and shot size, and lock it.
  Assign whole work families to a side and keep a crop on its parent's side. Training and checkpoint choice never use
  the holdout.
- Collect 6 originals by other artists in a similar broad genre, keep them out of training and list them in the
  test-set file. The judge validity check uses them.
- Checks, by script: every source field present; every file decodes; near-duplicates; shortest side meets the recipe's
  minimum (set one from the training resolution if the recipe has none); no identical file or work family on both
  sides. Renaming or re-encoding a file does not fix a leak. Fix the split.

## Choose the material

- Group by how the image is drawn: outlines, colouring, texture. A person decides the grouping by looking, and
  automatic clustering may only order the images. Year is only a hint. One LoRA trains one manner. Singletons and hard
  cases go in their own group.
- Remove only for format and quality: large text or watermarks, tutorials, storyboards, bad crops, near-duplicates,
  very low resolution. Give every removed image a checkable reason. Look for signatures, text and watermarks over the
  whole image, not only the corners. Reject images with speech bubbles or sound-effect lettering rather than rescue
  them with a crop.
- Only a strong vision model screens material (see Caption). Ask it a style-consistency question as well as a quality
  one, and attach its answers to your own image ids, never to the file names it returns.
- For photographs and other real-world images, scan every image for watermarks, user ids and black borders before
  training. The second reader looks at each flagged image and can waive a false alarm, and the person can override the
  scan, so a false alarm never stalls a run.
- Build the selection sheet: keep group, remove group (a reason on every image), holdout group. Number every cell from
  1 as row,column and show its work family. The person adds or removes by number, and an unknown number fails the run
  loudly. Build a revision from a positive keep list into a new version folder, never by deleting files from the old
  one. Record the sheet's path and version.
- Freeze nothing and train nothing before the person's confirmation (the first look in [SKILL.md](../SKILL.md)). A late
  review can cut a set to a fraction of its images.

## Freeze the dataset

- Build the training and holdout folders from the sheet and the originals. A work family sits on one side only.
- Keep originals untouched. Resize into a new folder and record the interpolation, the crop and the encoding. Re-encode
  only into a lossless format such as PNG, never a second JPEG pass. Record per image whether a signature was cropped
  out, covered or kept, and bind each crop to its parent with the crop box.
- Count recurring non-style elements: a clothing seam, a pure black background, a white border, a fixed prop. Any
  element in more than 35% of the images goes on a list for the captioner, and the captions must mention it, because an
  element that is in the pictures but not in the captions tends to leak into other images.
- Checks, by script: files decode; usable-image count; no stray system files (such as `._*`); the manifest (file name,
  sha256 computed after all processing, source) equals the confirmed keep list image by image. After freezing, any
  change is a new version.

## Caption

- Only a strong vision model captions or screens material. In our tests a cheaper model miscounted fingers on a simple
  open hand. Before you caption, show the model five pictures of hands with known finger counts. It must get all five
  right. A tagger may propose tags. A strong model or a person confirms every tag against the picture.
- The format follows the base model's own prompting guide (see [backbones](backbones.md)). Natural-language bases never
  get tag strings, and a raw dump of site tags is not a caption. Record the captioning model, its revision and the
  prompt template in the manifest.
- A style LoRA's captions say content only: who, wearing what, doing what, shot size, where the light comes from,
  where. No style, medium, brush or quality words, because a style word in the caption can do the LoRA's job (a working
  assumption, not a measured result). Write in the recurring elements from the freeze. Changing this is a recipe
  change, tried first against the old way side by side.
- Trigger word: a neutral, rare, lowercase ASCII token (a given name plus two digits, for example), unique among the
  tokens you have issued. Never an artist id or a site tag string, and avoid words with a strong prior meaning, such as
  mythological names and famous places. A trigger is not a switch: a style LoRA trained with one often still shows its
  style without it, so whether to use one is part of the recipe. Test it as a single-variable pair that changes only
  the trigger prefix.
- Script checks: every image has exactly one caption; hits of medium or style words are 0, with or without the trigger
  (start the list with sketch, monochrome, lineart, traditional media and "illustration of", and add your base's usual
  ones); quality words 0; format matches the base; length within the recipe's range; the sample prompts in the training
  config pass the same checks, because a medium phrase there makes the training samples look styled. Rerun them on any
  derived dataset, such as a no-trigger copy, where deleting only the trigger can leave a medium phrase behind.
- Opening-phrase repetition, with the trigger excluded: over 20% warns and lists those captions for the spot check, and
  over 80% is marked an error in the caption manifest. Both are recorded and neither stops training by itself. This
  check needs no word list, so it also catches a disguised trigger phrase.
- Spot check by a second reader: 10 random captions compared with their images. More than 1 with wrong content sends
  the whole batch back for re-captioning, and each wrong label is recorded.
- Caption manifest: one status per sample (pass, fail, insufficient evidence, invalid instrument), with reason codes for
  anything but pass. A failed batch stays on disk marked fail, and the redo goes in a new version directory. When all
  of this passes, freeze the captions and the test set together.

## Configure training

- Generate the config from the recipe. Only four things may differ: dataset path, run name, output directory and the
  step count converted from the image count. Anything else is its own single-variable trial, named on the project
  card. Keep the diff against the recipe, the config in the repository and its path in the run record.
- Convert steps from exposures. An exposure is one pass of one image through training, so steps = images x repeats x
  epochs / batch size. Example: 55 images x 4 repeats x 20 epochs / batch 2 = 2200 steps. Never copy another dataset's
  step count.
- Change one variable per trial. Two recipes that differ in six or seven items cannot tell you which item mattered, and
  a recipe that did well on one artist is not proven on the next.

"Default" in the table means the value was not recorded. Read it from the trainer's log.

| Recipe | Trainer | Rank, alpha | Optimizer, learning rate | Batch, repeats x epochs | Resolution | Images, steps | Also |
|---|---|---|---|---|---|---|---|
| MOSS-Image Base, prose captions, trigger word | ai-toolkit | 32, 32 | default | default | default | not recorded, about 2000 | Layer 22 trained |
| MOSS-Image Base, prose captions, no trigger | ai-toolkit | 32, 32 | AdamW, 1e-4 | default | 768 and 1024 | 55, 1200 (1600 is the highest tested) | Layer 22 excluded, caption dropout 0. Companion copies of about 13% of the images, each with a short caption of 18 to 20 words (a bare subject on a plain backdrop), are added to the set |
| Anima v1.0, tag captions, trigger word, long run | sd-scripts (anima_train_network.py) | 32, 32 | default, 2e-5 constant with 10 warm-up steps | 2, 4 x 20 | default | 55, 2200 | Tags not shuffled. Trigger word in the artist slot |
| Anima v1.0, short run | sd-scripts (anima_train_network.py) | 32, 32 | AdamW 8-bit with LoRA+ ratio 8, 5e-5 cosine | 2, 1 x 4 | default | 55, 110 | Gradient checkpointing on. Do not go below 220 exposures in total (tested on 55 images) |

For a base with no row (Krea 2 Turbo, SDXL and Illustrious), start from the trainer's example config for that base,
change only the dataset path and the step count, and record the effective values from the log.

## Train

- Before launch: use a GPU only if it is free, and never take it from a running job or from someone's own session. On
  the training machine, hash the base files and the dataset directory and compare them with the project card and the
  frozen manifest, because a directory that passed on another machine is not necessarily what the trainer reads. If
  anything differs, fix the transfer and never rewrite a hash to make it match.
- Within 5 minutes of launch, read these from the training log: rank, alpha, learning rate, the layers actually
  trained, timestep sampling, the number of images found and the aspect-ratio buckets. Compare each with the recipe,
  not with the command you typed, and stop on a mismatch. Some trainers silently force alpha to equal rank.
- Write the loss of the first 50 steps into the run record. Stop for NaN or a loss that does not fall, and, after your
  first run, for a loss an order of magnitude below the earlier run's.
- Stop a run only for these reasons: the person says so; a hard error (NaN, out of memory, abnormal loss); effective
  values that differ from the recipe; the owner of a shared machine needs it back (stop at the nearest checkpoint and
  write down where to resume). Write the reason in the run record. New ideas wait, and a running script is never edited
  in place: save a new version.
- After the run, success is shown by the log and the weights, not by the scheduler's exit code: the trainer reports
  finished, the planned step count was reached, no loss was non-finite and the final file name matches the step count.
  Loss curves and training samples are never release evidence. Write the weights' sha256 and the true end time into the
  run record.
- Weight check: open the file. The number of LoRA modules matches what the config should produce: blocks x trained
  matrices per block, read from your trainer's config and confirmed against the file's keys. Every A matrix is
  non-zero and at least one B matrix is non-zero (all-zero B means a dead LoRA). All values are finite. An explicit
  alpha is present, or the effective alpha is known from the log.

## Choose the checkpoint

- Run the measuring-setup check first (see Render the evaluation). Then render a small selection set at each saved
  checkpoint, as LoRA arm and null arm: the blank prompt with 2 extra seeds, and each of the 4 replication prompts
  with 1 extra seed. Never use holdout prompts, and keep these seeds out of the final test.
- Count the pairs in which a judge picks the LoRA arm both times (the effect question). The highest count wins, and
  ties go to the earlier checkpoint. The executing agent applies this rule and records the choice and the counts, then
  fixes the weight version and renders the full test set.

## Render the evaluation

- Render through one shared evaluation script, never a one-off script per round, and start every evaluation session
  with the measuring-setup check. A hand-written script lets a wrong base model go unnoticed.
- Golden sample: a fixed prompt and seed on the bare base, compared with the stored golden sample after clearing
  caches, with a fresh sampling record in the log. It proves "unchanged", not "correct", so when you create or change
  one, toggle each switch alone (LoRA loaded or not, skip-layer guidance on or off where the base uses it, another
  seed) and check that the picture follows. The 0.999 threshold is for a bit-for-bit repeatable path. If yours is not,
  a reasonable alternative is to render the bare base three times and use the lowest SSIM among the pairs.
- Positive control: an approved LoRA on the same path must reproduce its stored effect. A bypass loader that drops
  attention weights, a wrong strength or a wrongly attached node show up here. With no approved LoRA on this base yet,
  record it as pending, skip the LoRA-loaded switch and never record it as passed. The first LoRA a person approves on
  this base becomes its control: render it on this path and store the result.
- Load log: read only the log text written during this run, for every LoRA file you evaluate. A "key not loaded", shape
  mismatch or loader error fails the check. Count the LoRA modules in the weight file and work out the expected patch
  count from the base's key map. Several modules can land on one fused weight, so modules and patches can differ. A
  patch count of 0 means the LoRA was not applied, and a count below the expected one means dropped keys.
- Base consistency: register the evaluation base as derived from the training base, in a table of each file's hash
  (base, text encoder, VAE), its purpose and the tool and original it was converted from. A quantised file and its
  original never share a hash. Refuse to run if the evaluation base is not registered.
- Arms: per seed, the LoRA arm, the null arm and the bare base, with the LoRA at strength 1.0 wherever it is loaded.
  The null arm keeps the loader node at strength 0.001 instead of removing it. Render the bare base only to read how
  much the loading path alone changes the picture, and record 1 minus SSIM between LoRA arm and null arm. It is never a
  threshold.
- Render path: render on the path named for the base in [backbones](backbones.md), the one people use to run the LoRA.
  For MOSS-Image that is the registered quantised file. At the first article also render the look-alike set on the BF16
  path and judge both. If the conclusions agree, later runs use the quantised path only.
- Put every render parameter in the manifest: steps, CFG, sampler, shift, skip-layer guidance, the render script's
  version and any overrides. Render every cell in the test set, keep failed cells and pick no images. Once evaluation
  starts, no prompt is removed or replaced.
- Content screen: run the machine content screen on every rendered cell before it goes on a sheet or into a judge
  packet. Held cells stay on disk and out of sheets and packets, and the run goes on. A person who looked releases or
  keeps each held cell and writes a short reason.
- Log every cell before you submit it. After an interruption, submit only cells that never reached the log, and never
  overwrite an unverified image or a final manifest.

## Test sets

Six sets, frozen with the dataset into one test-set file: prompt, seed, group and reference image path. The file holds
prompts and seeds, not rendered images, and every render happens after training. A prompt that is not in the file is
refused, a changed prompt makes a new version, and results from different versions are never mixed.

| Set | Question | Prompts | Size |
|---|---|---|---|
| Blank | Does the style show with no help from the prompt | The shortest neutral prompt in the base's format. With a trigger, render once with it and once without | 1 prompt, 4 seeds. One training image as reference |
| Frontal solo | Does the style hold with one character and no scene or light to help | Eight prompts: frontal, single character, simple background. Only shot size, hairstyle, clothing and expression change | 8 prompts, 2 seeds. 3 training images in the header |
| Replication | Can it redraw training images from their own captions | 4 training images chosen with a fixed random seed, caption verbatim | 4 prompts, 2 seeds. The training image itself |
| Holdout | Can it draw like the artist on works it never saw | Every holdout image, captioned by the same process as the training set | 6 prompts (4 if the set has under 24 images), 2 seeds. The holdout original |
| Transfer | Does the style survive new subjects | Eight prompts: a man, an old person, an animal, a still life, a landscape or building, two people, a dynamic full-body pose, a hand close-up | 8 prompts, 2 seeds. 3 training images in the header |
| Stress | How wide is the usable range | Strengths 0.6, 0.8, 1.0 and 1.2 on the blank set's 2 seeds, 1 long prompt, 1 other aspect ratio, one prompt per use the model card names (at most 3) | About 14 images. No reference |

- Write the frontal-solo and transfer prompts once per base model, freeze them and reuse them for every LoRA on that
  base. Plain frontal-solo examples: "a woman with short brown hair in a white shirt, facing the viewer, upper body,
  plain grey background, calm expression"; "a woman with a long black ponytail in a red sweater, facing the viewer,
  bust shot, plain light background, smiling". Plain transfer examples: "a man in a dark coat on a quiet train
  platform"; "a stray tabby cat curled on a stone step"; "a hand holding a brass fountain pen over an open notebook".
  For a tag-based base, write the same prompts as tag lists in the base's slot order.
- Use the same format as the training captions. Replication and holdout prompts come straight from the captioning
  process, unedited. No style, medium, brush or quality words: a prefix such as "illustration of" does the LoRA's work.
- One fixed, shortest negative prompt per base, with no words that do the LoRA's job. Take "photorealistic" or
  "photograph" out of the negative for the blank, replication and holdout sets. Take out negative words that also
  appear in the training captions: in our runs a fixed negative that overlapped the captions weakened the LoRA. At CFG 1
  a negative prompt has no effect on the image.
- Hand-written prompts (blank, frontal solo, transfer, stress) are one sentence of at most 40 words, with no finger
  counts and no pile of lighting words: "one woman plus a strong light effect" drowns a weak LoRA and cannot test
  transfer. Replication and holdout prompts use the caption text and are exempt from the length limit.
- Before freezing, render each prompt once on the bare base and replace a prompt on which the base itself collapses.
  After training, the null arm is a measurement, not a filter: the look-alike check does not count a prompt group
  whose null arm is accepted over 1/3 of the time. Never delete a cell.
- Reference images come only from this LoRA's own dataset manifest and the 6 other-artist originals.

## Judge

- Judge packets: original-size images, one file per image, no tiling and no shrinking, because shrunk references lower
  agreement between judges. Strip metadata (generated PNGs carry the LoRA's name), use neutral file names, shuffle the
  order and keep the identity map in a separate key file.
- A judge is any strong vision model in a fresh session, including the model you work with. It sees no prompts, column
  names or file metadata and answers one narrow question per image, using the exact question texts in
  [SKILL.md](../SKILL.md), which you store in the run record. It never judges renders from its own session. For the
  effect check, different judge instances answer the two orders.
- Judge validity is counted by script before any LoRA result is read. If it fails, redo with a judge from a different
  model family. If it fails twice, the lead agent or the person looks at the look-alike sheet and the verdict file says
  so. Count the votes by script, never by eye, and read which prompt groups were excluded.
- Read conclusions only from the blank, frontal-solo and holdout cells, because strong-lighting scene prompts make
  judges disagree. Language-model judges often miss hand and foot defects, so the person's eye decides those.
- Look-alike sheet for the person: training originals along the top, then one row per prompt and seed with the original
  (when there is one), the null arm and the LoRA arm at strength 1.0, blank prompts first, with no commentary. Add a 1:1
  crop strip of face, hands and a patch of texture from both arms, with the original scaled to the render's composition
  scale before cropping. Every sheet has a manifest with all render parameters and image paths from this run.
- Machine screens (style-embedding scores, texture probes) are recorded next to the results. They never set a threshold
  or replace blind 1:1 review, because available style-similarity measures have not been shown to match a person's look.
- The verdict file starts with one of the four verdicts, copied verbatim, then the number of images, the seeds, the
  controls and the judges, then each check with its numbers and its evidence path. A failed LoRA, caption set or batch
  is marked FAIL in manifests and reports and kept with its reason and path, never dropped, softened or relabelled as
  qualified.

## Comparing two versions

The person decides the order of two versions by looking at a side-by-side look-alike sheet. A judge's blind pick is side
evidence only. If you use it:

- One prompt per comparison, one question: which image's manner is closer to the reference original. Ask each pair
  twice with the order swapped, through two different judge instances, because judges favour the first position in a
  joined image. A seed counts only if both answers pick the same image.
- Count per prompt, not per screen, because two seeds of one prompt tend to win or lose together. Both seeds win: a
  win. Both lose: a loss. Anything else: a tie, which is not counted. Counting by screen lets luck pass: 4 of 6 screens
  happens by chance 34% of the time.
- Wins needed among decided prompts to stay under 5% chance with a fair coin: 5 of 5, 6 of 6, 7 of 7, 7 of 8, 8 of 9,
  9 of 10, 9 of 11, 10 of 12. With 4 or fewer decided prompts the threshold cannot be reached. Below it the result is
  "not separated", never "winner". Picking the newer version says only that it beat the other image on that prompt.

## Other kinds of LoRA

The stages are the same, but the likeness check changes and each kind adds checks of its own. Write the pass rules
before you call one passed.

| Kind | The look-alike check becomes | Also check |
|---|---|---|
| Character | A checklist of identity features (hair colour, eye colour, signature items), still recognisable after changing outfit and pose | No fixed outfit carried over. The style is not changed |
| Concept or clothing | The target appears when triggered and does not appear otherwise | The target region is visible in the test images. Negative words do not conflict with the target |
| Slider | The target property changes monotonically with strength | Non-target properties (face, skin tone, style) stay unchanged cell by cell |
| Speed-up | Compare composition, hand and foot defect counts and sharpness (contrast effects removed) against the teacher at the same seed | Look at the teacher column first. Write the winner-picking threshold before choosing a winner |

## Where a failure goes back to

| Symptom | Most likely place | Go back to |
|---|---|---|
| Measuring-setup check fails | The evaluation environment | Render the evaluation |
| Replication shows no manner even with the training captions | Not learned: recipe, steps, capacity, or a manner too mixed in the data | Configure training and the recipe, or choose the material |
| Replication looks alike but holdout does not | Overfitting or thin coverage | The coverage table, or an earlier checkpoint |
| Alike with captions but not on the blank prompt | The style is tied to a word in the captions | The opening-phrase check, and how the LoRA is triggered |
| Blank, replication and holdout look alike but transfer drags characters or clothes along | Content leakage | The recurring-elements list and captioning |
| Only strength 1.2 looks alike and 1.0 shows no difference | Training was too weak | The effective-value check in training |

## Release

- Only a Passed verdict enters. Check the verdict file's first words and the weight version.
- The pre-release set is the evaluation's own pictures, on the same base file and render path, with the LoRA arm at
  strength 1.0: the look-alike sheet, the transfer pictures and 1:1 crops of face, hands, feet and skin from both arms.
  A cell held by the content screen keeps its place empty, and no unjudged image fills it. Each picture traces back to
  its original PNG.
- If the person says not alike or finds damage, keep this round's pictures and their words, change the verdict as
  [SKILL.md](../SKILL.md) says and go back to the data or the recipe. "This version is better" in a comparison is not
  permission to publish.
- Showcase pictures for the model page are new renders on the training base at the recommended strength. Someone other
  than the renderer checks each one 1:1 at native pixels for faces, style fidelity, wrists and arms, odd textures,
  stray text, white edges and page numbers, with one note per image giving file and place. The person's eye decides
  hands and feet. A defect is marked fail and re-rendered. Prompts never include finger-count wording.
- Showcase PNGs keep their generation parameters. After upload, read them back: they must be non-empty and belong to
  this version. The quality record lists exactly the files in the release folder, so recheck whatever was swapped.
- Model card: the base model it was trained on, the trigger word or none and what happens with and without it, the
  recommended strength and how to load it, the subjects checked and not covered, where it breaks and the concrete gap
  to the originals. State limits in one or two calm sentences.
- Every outward action (publishing, rescheduling, withdrawing) is listed first, one row each: action, platform, target,
  version, files. Wait for the person's explicit yes, record what they agreed to and do only that. Afterwards read back
  each item's state and list success, failure and unknown separately. Retry an unclear item alone, after querying the
  remote object. A problem pointed out in comments after release is a defect: send it back to rendering or release.
