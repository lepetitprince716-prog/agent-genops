<p align="right"><sub><b>English</b> · <a href="README.zh-CN.md">简体中文</a></sub></p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/wordmark-dark.svg">
    <img alt="Agent GenOps" src="assets/wordmark-light.svg" width="230" height="40">
  </picture>
</p>

Agent GenOps hands routine local image generation to a coding agent. Its scripts check ComfyUI and prompts, pick models that fit and print the exact next command, so low-cost models like DeepSeek can follow.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="assets/ask-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="assets/ask-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="assets/ask-dark.svg">
    <img alt="You ask: My ComfyUI is at http://127.0.0.1:8188. Check that it can run this workflow. Script checks: OK every node type in the workflow is installed. FAIL node #1 CheckpointLoaderSimple.ckpt_name = 'Illustrious-XL-v2.0.safetensors' is not available. Agent follows: NEXT: download Illustrious-XL-v2.0.safetensors (illustrious-xl-v2, 6.9 GB) from https://huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0/blob/main/Illustrious-XL-v2.0.safetensors into ComfyUI/models/checkpoints/, then press R in the ComfyUI page" src="assets/ask-light.svg" width="830">
  </picture>
</p>

## Install

You need Git and Python 3.10 or newer.

1. Install the skills. For Codex, Cursor, Grok Build or pi, run this in a terminal:

   ```bash
   git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
   cd ~/agent-genops
   mkdir -p ~/.agents/skills
   for s in comfyui/skills/comfyui prompt-qa/skills/image-prompt \
            prompt-qa/skills/image-qa hardware/skills/model-picker \
            lab/skills/agent-genops lab/skills/lora-training; do
     ln -s "$PWD/$s" ~/.agents/skills/
   done
   ```

   For Claude Code, type these two lines in Claude Code, one after the other:

   ```
   /plugin marketplace add lepetitprince716-prog/agent-genops
   ```

   ```
   /plugin install agent-genops@agent-genops
   ```

2. Restart the agent and tell it where you are:
   - New to ComfyUI: "I have never installed ComfyUI. My GPU has 8 GB and the computer has 16 GB of RAM. Set it up and make my first picture." It checks what the computer can run, then walks you through the install and the model downloads.
   - Already using it: "This workflow throws an error, have a look." Then paste the error.

   It runs the checks itself, and asks you before it installs, downloads, renders a batch or changes your files.

Other agents work the same way: put the six folders in the folder the agent loads skills from. To run Claude Code with DeepSeek as its model, see [DeepSeek's guide](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code).

To update later, run `git pull` in `~/agent-genops`.

The agent-genops skill reads `~/.config/agent-genops/LOCAL.md` on your machine; start from [`templates/LOCAL.example.md`](templates/LOCAL.example.md). [`templates/agents/`](templates/agents/) holds subagent definitions, and its README maps the worker tiers to model sizes on other platforms.

## Modules

comfyui, prompt-qa and hardware are written for any agent, with hard rules in each skill and scripts that do the checking. lab assumes a strong coding agent.

### [comfyui](comfyui/)

Checks a ComfyUI server and its workflows, knows 93 errors and their fixes, gives starting settings for 71 model families, renders, sweeps settings and repaints one part of a picture.

Skill: [comfyui](comfyui/skills/comfyui/). Tools: [workbench](comfyui/workbench/), [canvas-turbo](comfyui/canvas-turbo/).

### [midjourney](midjourney/)

Check prompts offline, preview a batch on a numbered sheet and download only your picks. [Quick start and parameter guide](midjourney/MIDJOURNEY_LAZY_PACK.md) (Chinese).

### [prompt-qa](prompt-qa/)

Writes prompts in the form each model family reads and checks them before rendering; puts finished pictures on a sheet where you click what to repaint.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="assets/ask-prompt-qa-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="assets/ask-prompt-qa-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="assets/ask-prompt-qa-dark.svg">
    <img alt="You ask: Check this prompt for Qwen-Image: masterpiece, best quality, 1girl, (red scarf:1.3), standing in the rain, no umbrella. Script checks: WARN this family reads sentences, and the prompt is a tag list: write one to three plain sentences (who, doing what, where, light, style). FAIL weights (red scarf:1.3): ComfyUI turns weight parsing off for this family's text encoder, so brackets and numbers reach the model as text. Say it in words (a large, bright red scarf). Agent follows: NEXT: rewrite the prompt so that no FAIL line is left, then run this command again with the new prompt" src="assets/ask-prompt-qa-light.svg" width="830">
  </picture>
</p>

Skills: [image-prompt](prompt-qa/skills/image-prompt/), [image-qa](prompt-qa/skills/image-qa/). Tool: [visual-2afc-eye](prompt-qa/visual-2afc-eye/).

### [hardware](hardware/)

Names the models that fit a computer's GPU memory and RAM, with each file's ComfyUI folder, size and download page.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="assets/ask-hardware-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="assets/ask-hardware-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="assets/ask-hardware-dark.svg">
    <img alt="You ask: I have an 8 GB graphics card and 16 GB of RAM. Which model should I download for anime pictures? Script checks: OK anime: Anima Aesthetic 1.1 (4.2 GB on the GPU, 5.6 GB to download); the official aesthetic version of Anima; tags with spaces or sentences, no quality tags. models/diffusion_models/anima-aesthetic-v1.1.safetensors 4.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/diffusion_models/anima-aesthetic-v1.1.safetensors. models/text_encoders/qwen_3_06b_base.safetensors 1.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/text_encoders/qwen_3_06b_base.safetensors. models/vae/qwen_image_vae.safetensors 0.3 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/vae/qwen_image_vae.safetensors. also fits: WAI-Illustrious v17, Illustrious XL 2.0. Agent follows: NEXT: show the user these picks; download only the build the user chooses, each file from its page into the ComfyUI models subfolder printed beside it" src="assets/ask-hardware-light.svg" width="830">
  </picture>
</p>

Skill: [model-picker](hardware/skills/model-picker/).

### [lab](lab/)

Development, training and research: the agent-genops working method and a LoRA production line from material to release.

Skills: [agent-genops](lab/skills/agent-genops/), [lora-training](lab/skills/lora-training/). Tools: [cwc](lab/cwc/), [artfetch](lab/artfetch/), [gpt-curator](lab/gpt-curator/), [rdbg](lab/rdbg/), [benchmarks](lab/benchmarks/).

<details>
<summary>How the agent works</summary>

<br>

Most agent tools for image generation live inside ComfyUI or sit beside it as a bridge. Agent GenOps puts the agent above every backend: budgets, task queues, checks on the files produced and memory stay with the agent, and each local GPU box or cloud service is a replaceable executor.

- Inside ComfyUI (copilot panels, LLM nodes in the graph): build or change one canvas.
- Beside ComfyUI (MCP servers, HTTP bridges): submit graphs, list models, fetch outputs.
- Above all backends (this repository): route work across local GPUs and cloud APIs, hand jobs to cheaper models, keep budgets, check the files on disk and keep what was learned.

Every job, from one test image to bringing up a new model, runs the same nine steps: intake (what to prove), inventory (what exists), plan (print it before running), probe (idle, models present), smoke (one image first), run (into its own folder), verify (look at the files), record (ledgers and model cards) and clean (trash the test clutter).

Five ideas sit behind the [24 working rules](docs/en/00-philosophy.md):

1. Agents orchestrate and backends only render. Planning, dispatch, budgets and memory stay with the agent.
2. Files on disk and live machines are the truth. Docs, exit codes and a worker's report are claims until checked.
3. GPU time, paid credits and human attention are scarce, in that order of thrift.
4. Machines narrow the candidates and people decide taste.
5. Keep measured facts apart from assumptions. Keep the dated lesson and discard the test renders.

</details>

<details>
<summary>What each tool does</summary>

<br>

- [workbench](comfyui/workbench/): one ComfyUI canvas with blocks for 18 model architectures, folded into flat subgraphs so the page stays responsive.
- [canvas-turbo](comfyui/canvas-turbo/): a front-end extension and node pack that keep graphs of 200 to 500 nodes responsive in the browser.
- [visual-2afc-eye](prompt-qa/visual-2afc-eye/): blind side-by-side picture comparison from the keyboard, with metadata stripped and a Bradley-Terry ranking.
- [cwc](lab/cwc/): compiles a ComfyUI API graph into a grouped, laid-out canvas and checks that it exports the same prompt.
- [artfetch](lab/artfetch/): finds illustrations across 13 sources, groups the crops of one work and freezes a training set.
- [gpt-curator](lab/gpt-curator/): screens an image dataset with a vision model, drops near-duplicates and freezes the result; it stops and resumes.
- [rdbg](lab/rdbg/): runs PowerShell scripts on a Windows GPU host over your ssh setup, with real exit codes and no nested quoting.

Two ComfyUI node packs live in their own repositories, to clone into `ComfyUI/custom_nodes/`:

- [comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft): a Midjourney-style draft mode for Anima, with four prompts per batch, one 0 to 100 chaos knob, a 32-tile preview wall and an HD enhance pass, also from the command line.
- [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel): faster MOSS-Image sampling by skipping DiT forward passes, and smaller loaders for its Qwen3.5-9B text encoder.

</details>

## Starter pack

[`agent-comfyui-starter-v0.1.0.zip`](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip) (568 KB, [release notes](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)) holds:

- two MOSS-Image canvases that use only built-in nodes of ComfyUI 0.42 or newer
- `comfy_sweep.py` for probe, smoke, sweep and sharpness metrics, with nothing to install
- a skill that tells an agent how to drive them

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py --url http://127.0.0.1:8188 probe
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

The LoRAs these canvases use are on [Civitai](https://civitai.com/user/lepetitprince716355), and minimal SDXL workflows are in [`workflows/`](workflows/).

## Field manual

Fourteen chapters in English and Chinese. Start with [Philosophy](docs/en/00-philosophy.md), then follow the line for your setup, or browse the [index](docs/INDEX.md).

- One local GPU: [Render discipline](docs/en/06-render-discipline.md), [Debugging](docs/en/05-debugging.md), [Model bring-up](docs/en/04-model-bringup.md), [Performance](docs/en/07-performance.md)
- Cloud services only: [Providers](docs/en/09-providers.md), [Prompting and review](docs/en/10-prompting-and-review.md), [Inventory](docs/en/08-inventory.md)
- Several machines and agents: [Architecture](docs/en/01-architecture.md), [Environment](docs/en/02-environment.md), [Dispatch](docs/en/03-dispatch.md), [Continuity](docs/en/12-continuity.md)

<details>
<summary>All 14 chapters, templates and utility tools</summary>

<br>

| Chapter | Focus |
| :--- | :--- |
| [Philosophy](docs/en/00-philosophy.md) | The 24 working rules and why each one exists |
| [Architecture](docs/en/01-architecture.md) | How the control plane and the execution plane connect |
| [Environment](docs/en/02-environment.md) | Reference hardware and what runs where |
| [Dispatch](docs/en/03-dispatch.md) | Model tiers, task packets and acceptance |
| [Model bring-up](docs/en/04-model-bringup.md) | A new model or runtime, from download to verdict |
| [Debugging](docs/en/05-debugging.md) | Symptom, cause, first check; remote Windows traps |
| [Render discipline](docs/en/06-render-discipline.md) | Smoke tests, isolation, queues, GPU etiquette, cleanup |
| [Performance](docs/en/07-performance.md) | A/B method, variance, quantization and distillation verdicts |
| [Inventory](docs/en/08-inventory.md) | Models, LoRAs, recipes, outputs, archives and ledgers |
| [Providers](docs/en/09-providers.md) | Local boxes, NovelAI, Midjourney, Civitai, GPT Image |
| [Prompting and review](docs/en/10-prompting-and-review.md) | Per-model prompt rules, delegated prompting, taste logs |
| [Safety and privacy](docs/en/11-safety-and-privacy.md) | Managed egress, gates, secrets, the public and private split |
| [Continuity](docs/en/12-continuity.md) | Memory files, state snapshots, handoffs, task tracking |
| [Lessons](docs/en/13-lessons.md) | Dated incidents and the rules they produced |

[`templates/`](templates/) holds task packets, model cards, A/B write-ups, run orders, handoffs, `LOCAL.md` and subagent definitions; [`tools/`](tools/) holds the privacy and release checks, a GPU kernel classifier and a GEMM probe; the [glossary](lab/skills/agent-genops/references/glossary.md) explains the terms. Local scripts named in the chapters (intent routers, model indexes, personal ledgers) do not ship here; [`SKILL.md`](lab/skills/agent-genops/SKILL.md) defines what each role must do.

</details>

<details>
<summary>Dispatch tiers and the reference setup</summary>

<br>

| Workload | Assigned role |
| :--- | :--- |
| Bulk reading, extraction, log digests, run-and-report | Haiku worker |
| Research across sources; retries after a Haiku miss | Sonnet worker |
| Ordinary implementation and debugging | Opus worker, medium effort |
| Multi-file changes, design calls, contract work | Opus worker, high effort |
| Settled designs; long goal-driven tuning runs | Sonnet worker, max effort |
| Plan review before running; claim checks before committing | Plan reviewer, fact checker |
| Parallel lanes on other model providers | [herdr](https://github.com/herdrdev/herdr) workers (Cursor Composer, DeepSeek) |

Single-chain work stays in the root session. See [Dispatch](docs/en/03-dispatch.md) and [`templates/agents/`](templates/agents/).

- Controller: MacBook Air, Apple M5 (10-core), 24 GB. Runs coding agents; renders nothing.
- Box A: Windows, RTX 5080 16 GB, Ryzen 7 9800X3D, 48 GB RAM. Quality renders and LoRA training; yields to gaming, sleeps when idle.
- Box B: Windows, RTX 4060 Ti 16 GB, 32 GB RAM. Drafts, tests and datasets; sleeps when idle.
- Linux node: two NVIDIA DGX Spark, head and worker. Batch jobs and model serving.

Orchestration uses Claude Code (an Opus 5.5 root session with tiered subagents), [herdr](https://github.com/herdrdev/herdr) for external workers and [bd (beads)](https://github.com/gastownhall/beads) for task tracking. Rendering runs ComfyUI 0.42.1 plus loopback-only side instances for newer architectures.

</details>

## Governance and license

Every commit, branch and pull request is scanned locally and in CI by [`tools/privacy_scan.py`](tools/privacy_scan.py) and Betterleaks for LAN addresses, home paths, credentials and image-generation metadata embedded in pictures. Turn on the repository hooks right after cloning:

```bash
git config core.hooksPath .githooks
```

Personal exclusion patterns stay outside the repository in `~/.config/agent-genops/private_rules.json` (see [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md)). Contributions are welcome; please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

- Apache-2.0 ([LICENSE](LICENSE)): everything not listed below: docs, skills, templates, tools, `comfyui/`, `prompt-qa/`, `hardware/`, `lab/gpt-curator/`, `lab/benchmarks/`
- Apache-2.0: [`lab/artfetch/`](lab/artfetch/LICENSE) and [`lab/cwc/`](lab/cwc/LICENSE); the files cwc makes from a workflow belong to that workflow's owner ([details](lab/cwc/LICENSE-OUTPUTS.md))
- [Apache-2.0](lab/rdbg/LICENSE-APACHE) or [MIT](lab/rdbg/LICENSE-MIT): [`lab/rdbg/`](lab/rdbg/)
- [MIT](prompt-qa/visual-2afc-eye/LICENSE): [`prompt-qa/visual-2afc-eye/`](prompt-qa/visual-2afc-eye/)
