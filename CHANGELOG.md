# Changelog

One line per change: what changed, the key number, the verdict.

- 2026-12-11: new comfyui module: a ComfyUI skill and command line (doctor, run, sweep, fix, explain, preset) with 93 known errors and fixes, starting settings for 71 model families and the download page of 365 model files; every answer ends in complete `NEXT:` commands so a low-cost model can follow it.
- 2026-12-11: new prompt-qa module: image-prompt writes the prompt form each model family reads and lints it before rendering; image-qa puts finished pictures on a review sheet and sends the clicked parts back for repainting.
- 2026-12-11: new hardware module: model-picker names the anime, general and editing builds that fit a computer, counting a build as fitting when its diffusion model plus 1.5 GB fits in GPU memory and all its files plus 4 GB fit in RAM.
- 2026-12-11: lab gathers cwc, artfetch, gpt-curator, rdbg, benchmarks and the agent-genops skill, and gains lora-training, a guide to a stable LoRA line from material to release; workbench and canvas-turbo move into comfyui/, visual-2afc-eye into prompt-qa/, and each keeps the checks it had at the root.
- 2026-12-11: the README and index are rebuilt around the four modules; plugin 0.2.0 lists all six skills, and the banner drops its italic.
- 2026-11-29: the top-level license statements (README badge and text in both languages, plugin manifest, agent-genops skill, canvas-turbo package, two tools' SPDX headers) say Apache-2.0, matching LICENSE; they still said MIT after LICENSE changed on 2026-11-20.
- 2026-11-29: community files: a code of conduct (Contributor Covenant 3.0), a security policy, an accessibility page, four issue forms and a pull request template; conduct, security and leak reports all go through private vulnerability reporting.
- 2026-11-18: the repo becomes a monorepo: cwc (274 files), rdbg (33) and artfetch (13) move in as folders of their own, with four new workflows (one per project plus a manual cwc sweep); the root hooks and scanner cover all three and the folders carry no guard of their own.
- 2026-11-05: page 13 gains the frozen training set: a set handed to training is not rebuilt, and additions go under a new version name.
- 2026-10-29: pages 2 and 13 gain two web-app cases: new feed rows stuck at opacity 0 on 2 of 3 own submissions, fixed with a CSS entrance that a lost flag can only cut short; a uvicorn restart held open by a browser tab's event stream, where the client is found before forcing the exit.
- 2026-10-29: page 7 gains an upper bound for a GeForce unlock and a GEMM probe under the power cap, plus tools/kernel_classes.py and tools/gemm_probe.py; the unlock is worth at most 1.00 to 1.14x on the Box B lines in use, not pursued.
- 2026-10-22: the AI-look step gains a plausibility check; prop nouns and verbs drew indoor umbrellas and steam on 3/3 seeds, cleared after the fix.
- 2026-10-22: page 10 and the prompt-rules reference gain the per-image AI-look step: 5 decisions, a lint before rendering, 8 signals after.
- 2026-10-21: first public version: 14 pages in English and Chinese, the agent-genops skill with 13 references, templates, and the privacy guard with hooks and CI.
