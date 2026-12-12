---
name: lora-training
description: Train a LoRA for a local image model on a stable, repeatable line, from material to release, and check the result. Use when training or evaluating a LoRA, when you must say which stage a run is in and what ends it, when judging whether a LoRA looks like its target, or when deciding whether it is ready to publish. Covers the stages, the checks that stop the line, blind judging, the verdicts, first runs with no earlier reference and the two points where a person must look. Complete pass rules are given for style LoRAs. For character, concept, slider and speed-up LoRAs, write the numeric pass rules before training. Not for writing image prompts, and not for ComfyUI installs, nodes or errors (the comfyui skill covers those).
license: Apache-2.0
---

# LoRA training on a stable line

Train a LoRA and check the result. Every stage leaves a file, ends with a check and has one decider.
Whoever trained or rendered never judges.

This skill ships no scripts. "Script" below means a short program you write, or a tool your trainer
provides, that counts and prints a result. The pass rule matters, not the program. The scripts a run needs,
in order, are in [practice](references/practice.md#scripts-you-will-need). Running ComfyUI is the comfyui
skill's job. This skill says what to render and what to check.

## Start here

1. Open the run record for this LoRA version. If there is none, make it first ([practice](references/practice.md#before-you-start)). It holds the base model's file name and sha256, the recipe id and, per stage, the output path and the check result.
2. Find the last stage that left evidence. Tell plans, dry runs and real runs apart. If you cannot tell whether a job is still running, find out before you start it again.
3. Do the next stage, run its check, write the result into the record.
4. Treat notes from earlier sessions as snapshots. Check them against the files.

## What this line gives you

A LoRA marked passed has met every check in this skill. It was trained from material a person approved, with
a recipe on record, and rendered on a measuring setup that was proven first. Judges who did not train it
answered blind, a script counted the answers, and a person looked at the pictures before release. A LoRA
that is not alike is reported as not alike, with the numbers, and never as passed. The checks do not promise
that a recipe works on your subject. The thresholds and training values in this skill are starting points
from our own runs; calibrate them on your first LoRAs.

Style LoRAs get the full pass rules. Character, concept, slider and speed-up LoRAs use the same stages and
differ in how likeness is judged and in what else is checked ([practice](references/practice.md#other-kinds-of-lora)).
Their pass rules are not written yet. Write them before you call any of them passed.

## Words used here

| Word | Meaning |
|---|---|
| Holdout | Images by the target artist or set that never enter training. Used only to test |
| Work family | All files from one original artwork: the original, its crops, resized and recoloured copies |
| Cell | One image from one prompt, one seed and one arm |
| Arms | LoRA arm: the LoRA at strength 1.0. Null arm: the same loader node at strength 0.001, small enough not to show but on the same loading path as the LoRA arm. On some quantised paths it still differs slightly from the bare base, so compare the LoRA arm with the null arm, never with the bare base. Bare base: no loader node |
| Measuring setup | The four checks that prove the render path before any LoRA is judged: golden sample, positive control, load log, base consistency ([practice](references/practice.md#render-the-evaluation)) |
| Look-alike table | One row per judged cell: its arm, its prompt group and the judge's yes or no. The pass rules read from it |
| Test sets | Six groups of prompts and seeds frozen before training: blank, frontal solo, replication, holdout, transfer, stress ([practice](references/practice.md#test-sets)) |
| Strong vision model | A vision model that gets all five of five test pictures of hands right when asked for the finger count ([practice](references/practice.md#caption)) |
| Judge | A strong vision model in a fresh session that sees only the images and the question, never prompts or labels. It may be the model you work with, but never the session that trained or rendered. "Another judge model" means a different model family |
| Second reader | A strong vision model in a fresh session, or a person, that did not make the thing being checked. Spot-checks captions, crops and showcase pictures |
| Recipe | The fixed combination of base, trainer and version, caption method, rank and alpha, learning rate and schedule, step formula, timestep sampling, layer exclusions, dropout and trigger style |
| First article | The first complete run of a recipe on one subject, taken to a verdict |
| Trigger word | An invented token placed in captions so the LoRA can be called by name |
| SSIM | Image similarity from 0 to 1. 1 means identical |

## Principles

1. Read the artifacts, not the exit code. A dry run exits 0, and an empty check looks like a clean one. A stage passes only when the file or cell count matches the plan, every check printed a non-empty result and the run was real.
2. Prove the measuring setup before you measure with it. A wrong base model, a loader that silently drops weights and prompts that carry the style have each been mistaken for training results.
3. Treat a new or changed recipe as a trial. Run one subject end to end (the first article), then a second with a clearly different drawing manner, and only then use it in batch. A bad recipe then costs one subject, not a batch.
4. Change one variable at a time. With two changes you cannot say which one mattered.
5. Whoever trained or rendered does not judge. Self-judged results overstate success. A separate judge answers blind, a script counts, and the person's look overrides the numbers.
6. Data before hyperparameters. Do not tune training until material, curation and captions have passed their checks, because settings cannot repair mixed or wrongly captioned data.
7. Every conclusion carries four facts: how many images, how many seeds, what the control was, who judged. Below the sample size of its pass rule, call it an observation.
8. If it is not alike, say so. Copy the script's verdict. A failed run is normal. Reporting a failure as a success is the error.
9. Tie every rule to a script check or a human look. A check may stop the line only if you can name the real failure it prevents and what it costs per run. Stopping with no concrete defect found is a mistake, like a wrong pass.
10. The first use of a reference is its creation. Build the golden sample and the test set the first time you need them, and the positive control from the first LoRA a person approves. No earlier reference and no second party is required.
11. Read the base model's own guidance first (model card, trainer docs) for parameters, caption format and prompt style, because its authors tested it and you have not. If there is none, choose a value, write it down and revisit it after your first runs.
12. Hash only what needs it: base files, weights, the frozen dataset manifest and the test set. Every other file is recorded by path.
13. New ideas wait for the next run. Do not interrupt a running job for a new idea. Stop it only for the reasons listed under Train in [practice](references/practice.md#train). The same kind of error twice means stop and report, not a third try, because a third try repeats the second.
14. State lives in files, because memory and chat do not survive a restart or a handoff. Read the run record before acting. Commit after each stage. Check the files before you answer a challenge about the work.
15. The person's time goes to two looks only (below), because their attention is the scarce part. Irreversible or outward actions, and spending past what was agreed, still need an explicit yes.

## Stages in order

| Stage | Produces | The check that ends it | Who decides |
|---|---|---|---|
| Set up the project | Project card: LoRA type, base file and hash, target, recipe id, success criteria, budget, planned device, three source notes | Fields complete. Recipe status known. The base file is downloaded and its hash recorded | Script |
| Collect material | Source table, coverage table, locked holdout list | Source fields filled. Files decode. Near-duplicates found. No identical file and no work family on both sides of the split | Script |
| Choose the material | Selection sheet, then the person's confirmation | Confirmation exists with the person's words, the time and the sheet version. Every kept image has a group, every removed image a reason | The person |
| Freeze the dataset | Image manifest with one sha256 per image | Manifest equals the confirmed keep list image by image. All files decode. No stray system files | Script |
| Caption, freeze the test set | Captions, caption manifest, test-set file | One caption per image. Zero style or medium words. Opening phrases measured. Spot check passes. Every test prompt renders sanely on the bare base | Script and second reader |
| Configure training | Config and its diff against the recipe | The config differs from the recipe only in dataset path, run name, output directory, the step count converted from the image count, and the one variable named on the project card. Sample prompts pass the caption checks | Script |
| Train | Weights, an entry in the run record | Effective values in the log match the recipe. The base files and the dataset on the training machine match the card and the freeze. The weight check passes | Script |
| Choose the checkpoint | The chosen checkpoint, its counts and the rule | On selection seeds that are separate from the final test seeds, the highest effect count wins. Ties go to the earlier checkpoint | Script. The executing agent applies the rule and records it |
| Render the evaluation | Every cell of the test set in all arms, a manifest | The measuring-setup check passes. Cell count equals the test set | Script |
| Judge | Look-alike table, verdict file | The verdict is one of four. Every check has a result and an evidence path | Script, from blind judges' counted answers |
| Release | Pre-release pictures, model card, release record | The person looked and said yes. The quality record lists exactly the release files. Image metadata read back after upload | The person |

A stage ends only when its check passes. Do not start the next one before. Roles: the executing agent does the
stage and never signs off its own product. A check script writes the stage status. The lead agent (the session
in charge, or the person if no agent leads) sets scope and accepts a stage only after re-checking its output
against the criterion, never on another agent's report of done.

## What stops the line, and what is only recorded

Besides each stage's own exit check, these checks stop the line. Anything else in this skill is recorded and never blocks.

| Check | Stops | Passes when |
|---|---|---|
| Project card | Collecting material, rendering and training | The card is complete and has passed. Download the base model first, because its hash is part of the card |
| GPU is free | Using the GPU | No running job or personal session of someone else is taken over |
| Batch gate | Using the recipe in batch on other subjects | Two subjects with clearly different drawing manners have each passed. Preferably one is a subject whose earlier version a person approved |
| Overlay scan | Training on photographs or other real-world images | Every image scanned for watermarks, user ids and black borders. The second reader or the person can waive a flagged image |
| Content screen | Putting images on a judging sheet or in a release | A machine content screen runs on every rendered cell. Held cells stay on disk and out of sheets. A person who looked releases or keeps them and writes a one-sentence reason |
| Person approves the pictures | Release and any outward action | The person looked and said yes |

Recorded, never blocking: the machine distance between LoRA arm and null arm, machine style-similarity scores
(never a threshold), the opening-phrase warning and error, and the pixel pre-screen of showcase images. Record
each of these when you have it.

## Evaluation checks

The measuring-setup check also stops the line. The others act through the verdict: anything but Passed means no release.

- Measuring setup, once per evaluation session (checkpoint selection included). Four parts, and all must pass or the evaluation is void. Golden sample: a stored bare-base render re-rendered after clearing caches, SSIM at least 0.999 on a repeatable path, with a fresh sampling record in the log. Positive control: a LoRA a person approved, rendered on the same path, matches its stored samples. Load log: 0 dropped keys, and the loader's patch count equals the count expected from the weight file. A patch is one base weight the loader changes, and several modules can land on one fused weight. Base consistency: the evaluation base is registered as derived from the training base.
- If no LoRA has been approved on this base yet, write "pending" for the positive control and skip the LoRA-loaded switch. The other three parts decide. Record the setup as "valid, positive control pending". The first LoRA a person approves on this base becomes its positive control.
- Effect. The 20 pairs are the 4 blank cells and the 16 frontal-solo cells, each as a LoRA arm and a null arm at the same seed. A judge sees 3 training originals as the reference and picks the image closer in drawing manner ("Images R1 to R3 are works by one artist. Which of images A and B is closer to them in drawing manner and texture? Answer A or B."). Ask each pair twice with the order swapped. A pair counts only if the LoRA image is picked both times. Pass at 15 of 20 or more. A guessing judge gets a pair right 1 time in 4, so 15 by luck is below 1 in 100,000.
- Replication. The 4 replication prompts with 2 seeds each give 8 redrawn training images. A judge looks at them beside their originals. The composition need not match. If none of the 8 shows the manner (strokes, colouring, texture), the LoRA did not learn and the verdict is Failed. Otherwise record what shows. No other count is used.
- Look-alike. A judge sees 3 training originals, then one image at a time, and answers yes or no ("Images R1 to R3 are works by one artist. Is image X in the same drawing manner and texture as those works? Answer yes or no."). Mixed in: the LoRA cells, a random half of the null-arm cells, the holdout originals and 6 originals by other artists. The look-alike table lists each judged cell with its arm and the answer. Judges are valid first: at most 1 of 6 holdout originals rejected (with 4 holdout images, all 4 accepted) and at most 1 of 6 other-artist images accepted. Otherwise redo with another judge model. If that fails twice, the lead agent or the person looks at the sheet and the verdict file says so.
- A prompt group whose null arm is accepted over 1/3 of the time is not counted. If fewer than two groups remain, the result is "not measured" and the verdict is Valid but not alike enough until you write better prompts. Over the blank, frontal-solo and holdout cells, the LoRA arm needs at least 2/3 accepted to be alike. Under 1/3 is not alike. Between is close but short. The table's power to tell two good versions apart is not yet proven, so the person's look at the pre-release sheet decides.
- No damage. The second reader looks at 1:1 crops of every blank, frontal-solo and holdout cell, LoRA arm beside null arm, and writes one note per defect with file and place. Zero tolerance for a photograph among the 4 blank seeds (for an illustration style), and for odd textures, signatures or text, meaning a pattern from the training material painted where it does not belong. The person checks hands, feet and faces on the pre-release sheet, because language-model raters are unreliable on hands and feet. The LoRA arm may not be worse than the null arm there.
- Transfer. Read the transfer column of the look-alike table: 8 prompts, 2 seeds each. A prompt counts only if both seeds are accepted. Pass at 6 of 8 or more. The 4 blank seeds are not all one hairstyle and outfit. The person confirms at the pre-release look that no characters or clothes carried over. The transfer pictures are on that sheet.
- Usable. Strength sweep 0.6, 0.8, 1.0, 1.2 on the 2 blank seeds. The recommended strength, written in the model card, is one where the style shows and the picture holds, with the next step up and down also fine. It is 0.8 or 1.0, never an end of the sweep. A LoRA with no trigger word works on the blank prompt. 0 dropped keys with the standard loader node. The model card says what happens with and without the trigger word. A trigger word is not a switch.

## Verdicts

The script writes one of four verdicts as the first words of the verdict file. Copy it verbatim.

| Verdict | When | Leads to |
|---|---|---|
| Evaluation invalid | The measuring-setup check fails | Fix the setup and measure again. The LoRA's status is unchanged. Stop every evaluation on that render path until it is repaired, and list earlier verdicts made with that setup for re-review |
| Failed | Effect fails, the manner is not learned, damage is found, or the LoRA is not usable | Go back by the symptom table in [practice](references/practice.md#where-a-failure-goes-back-to) |
| Valid but not alike enough | Effect and damage pass, but look-alike says close but short, not alike or not measured, or transfer fails | Not released. Back to the data or the recipe |
| Passed | Every machine check passes | The person's pre-release look. "Not alike" there changes the verdict to Valid but not alike enough, and "broken" to Failed. The version goes back to the data or the recipe, and the person's word overrides |

Order of work: setup fails, stop. Effect fails, stop with Failed. Then build the look-alike table. Only a version
the table calls alike goes to the person. A single LoRA never gets a fifth verdict such as "not separated".
That wording belongs only to comparing two versions.

## The two points where a person looks

| Look | The person sees | The person decides |
|---|---|---|
| Material selection, before training | The selection sheet: keep group, remove group with a reason on every image, holdout group. Every cell numbered from 1 as row,column. The sheet version | Which images to add or remove, by number, and whether the sheet is approved |
| Pictures before release | One look-alike sheet: training originals on top, below it the blank, frontal-solo and holdout rows with null arm beside LoRA arm, no commentary. The transfer pictures. 1:1 crops of face, hands, feet and skin | In one look: does it look like the artist, is anything broken, did characters or clothes carry over. "Not alike" or "broken" changes the verdict (see Verdicts) |

Record the person's own words, the time and which version of the sheet they saw. Approval covers only the scope
they named. "This version is best" orders versions and is not a pass. A remark about a whole column is not split
into row votes. A question, a follow-up or "looks fine" with no object is not approval. If the person rejects a
sheet, keep it with the reason and go back. Do not freeze or train ahead. After "not alike" or "broken", do not
ask the same judges again about the same pictures.

## First run, no earlier reference

- A reference is created the first time it is needed. The session that renders builds the golden sample and the test set, stores them and keeps using them (steps in [practice](references/practice.md#render-the-evaluation)). If the prompt, path or parameters change, build a new version the same way. A missing earlier reference is never a reason to stop.
- The first LoRAs calibrate the thresholds. Write the person's verdict next to the table's numbers. Where they disagree, the person wins, and you adjust the threshold or the judge model. After a few LoRAs, fix the thresholds.
- A recipe is verified only after two subjects with clearly different drawing manners both pass. Attach both verdicts and the person's words. To replace a verified recipe, run the same data, test set and render path for both. Each must pass the look-alike table. If both are alike, the person looks at them side by side. The new one replaces the old only if it is no worse.
- Stop-loss: two LoRAs in a row on one recipe failing the effect or look-alike check send the recipe back to trial. Start nothing new with it.

## When to read more

| Situation | Read |
|---|---|
| Doing a stage: collecting, captioning, configuring, training checks, rendering, judging, release package | [practice](references/practice.md) |
| Caption format, loader and base file for MOSS-Image, Anima, Krea 2, SDXL or Illustrious | [backbones](references/backbones.md) |
| Training values to start from | [practice, Configure training](references/practice.md#configure-training) |
| A check failed and you need the stage to go back to | [practice, Where a failure goes back to](references/practice.md#where-a-failure-goes-back-to) |
| Judging a character, concept, slider or speed-up LoRA; comparing two versions | [practice, Other kinds of LoRA](references/practice.md#other-kinds-of-lora) and [Comparing two versions](references/practice.md#comparing-two-versions) |
| ComfyUI setup and node errors | the comfyui skill |

## Report

The first sentence is the script's verdict, unsoftened. Reasons follow. Write "verified" or "100%" only after
the pass rule is reached. Generate numbers from the metric files; never retype them.
A claim about all cells comes with a table that has one row per cell.
