<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="assets/banner-narrow-dark.svg">
  <source media="(max-width: 600px)" srcset="assets/banner-narrow-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <img alt="Agent GenOps — agent-first engineering for local generative models" src="assets/banner-light.svg" width="640">
</picture>

**English** · [简体中文](README.zh-CN.md)

</div>

Agent GenOps hands the routine work of local image generation to a coding agent: keeping ComfyUI
working, writing each prompt the way its model family reads it, checking the finished pictures and
picking the models your computer can run. Each skill comes with a script that does the checking and
ends in complete next commands, so a low-cost model such as DeepSeek can follow it.

```text
$ python3 comfy.py --url http://127.0.0.1:8188 doctor --workflow illustrious.json
== comfy.py doctor
OK   ComfyUI 0.45.0 at http://127.0.0.1:8188
     python 3.12.4, pytorch 2.9.0+cu128, os posix
     system RAM 32.0 GB total, 20.0 GB free
     launch flags: --lowvram
     device cuda:0 NVIDIA GeForce RTX 4060 Ti (cuda): VRAM 16.0 GB total, 15.0 GB free
OK   queue idle
OK   15 node types loaded
     models visible: 2 checkpoints, 1 diffusion models, 0 VAEs, 0 text encoders, 1 LoRAs
OK   every node type in the workflow is installed
FAIL node #1 CheckpointLoaderSimple.ckpt_name = 'Illustrious-XL-v2.0.safetensors' is not available
NEXT: download Illustrious-XL-v2.0.safetensors (illustrious-xl-v2, 6.9 GB) from https://huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0/blob/main/Illustrious-XL-v2.0.safetensors into ComfyUI/models/checkpoints/, then press R in the ComfyUI page
```

## Install

In Claude Code the repository is a plugin marketplace, and one plugin holds every skill:

```text
/plugin marketplace add lepetitprince716-prog/agent-genops
/plugin install agent-genops@agent-genops
```

Claude Code also runs with DeepSeek as its model ([DeepSeek's guide](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code)).
Other agents load skills from a folder. Put the skill folders side by side in it: image-prompt,
image-qa and model-picker read the comfyui skill next to them. With pi, from a clone of this
repository:

```bash
pi --skill comfyui/skills/comfyui --skill prompt-qa/skills/image-prompt \
   --skill prompt-qa/skills/image-qa --skill hardware/skills/model-picker
```

Then ask in plain words: "My ComfyUI is at http://127.0.0.1:8188. Check that it can run this
workflow." or "I have an 8 GB graphics card and 16 GB of RAM. Which model should I download for anime
pictures?" The scripts need Python 3.10 or newer and nothing else.

<details>
<summary>Skills folders for Codex, Cursor and Grok Build</summary>

<br>

| Agent | Skills folder |
| :--- | :--- |
| Claude Code | `~/.claude/skills/`, or `.claude/skills/` in a project |
| Codex | `~/.agents/skills/`, or `.agents/skills/` in a project |
| Cursor | `~/.cursor/skills/` or `~/.agents/skills/` |
| Grok Build | `~/.grok/skills/`, or `.grok/skills/` in a project |

```bash
git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
mkdir -p ~/.agents/skills
for s in comfyui/skills/comfyui prompt-qa/skills/image-prompt prompt-qa/skills/image-qa \
         hardware/skills/model-picker lab/skills/agent-genops lab/skills/lora-training; do
  ln -s ~/agent-genops/$s ~/.agents/skills/
done
```

The agent-genops skill reads `~/.config/agent-genops/LOCAL.md` on your machine; start from
[`templates/LOCAL.example.md`](templates/LOCAL.example.md). [`templates/agents/`](templates/agents/)
holds subagent definitions, and its README maps the worker tiers to model sizes on other platforms.

</details>

## What is inside

<table>
  <tr><th align="left">Module</th><th align="left">What it does</th></tr>
  <tr>
    <td width="120"><a href="comfyui/">comfyui</a></td>
    <td>Checks a ComfyUI server and its workflows, knows 93 errors and their fixes, gives starting settings for 71 model families, renders, sweeps settings and repaints one part of a picture.<br>Skill: comfyui. Tools: workbench, canvas-turbo.</td>
  </tr>
  <tr>
    <td width="120"><a href="prompt-qa/">prompt-qa</a></td>
    <td>Writes prompts in the form each model family reads and checks them before rendering; puts finished pictures on a sheet where you click what to repaint.<br>Skills: image-prompt, image-qa. Tool: visual-2afc-eye.</td>
  </tr>
  <tr>
    <td width="120"><a href="hardware/">hardware</a></td>
    <td>Names the models that fit a computer's GPU memory and RAM, with each file's ComfyUI folder, size and download page.<br>Skill: model-picker.</td>
  </tr>
  <tr>
    <td width="120"><a href="lab/">lab</a></td>
    <td>Development, training and research: the agent-genops working method and a LoRA production line from material to release.<br>Skills: agent-genops, lora-training. Tools: cwc, artfetch, gpt-curator, rdbg, benchmarks.</td>
  </tr>
</table>

comfyui, prompt-qa and hardware are written for any agent, with hard rules in each skill and scripts
that do the checking. lab assumes a strong coding agent.

## Tools

In this repository:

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

## Starter pack

[`agent-comfyui-starter-v0.1.0.zip`](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip)
(568 KB, [release notes](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0))
holds two MOSS-Image canvases that use only built-in nodes of ComfyUI 0.42 or newer, `comfy_sweep.py`
for probe, smoke, sweep and sharpness metrics with nothing to install, and a small skill that drives
them. The LoRAs these canvases use are on [Civitai](https://civitai.com/user/lepetitprince716355), and
minimal SDXL workflows are in [`workflows/`](workflows/).

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py probe --url http://127.0.0.1:8188
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

## How the agent works

<p align="center">
  <a href="assets/architecture-light.svg">
    <picture>
      <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="assets/architecture-narrow-dark.svg">
      <source media="(max-width: 600px)" srcset="assets/architecture-narrow-light.svg">
      <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg">
      <img alt="Control plane on the Controller above thin entry points and swappable execution backends" src="assets/architecture-light.svg" width="880">
    </picture>
  </a>
</p>

Most agent tools for image generation live inside ComfyUI or sit beside it as a bridge. Agent GenOps
puts the agent above every backend: budgets, task queues, checks on the files produced and memory stay
with the agent, and each local GPU box or cloud service is a replaceable executor.

| Where the agent sits | What it can do |
| :--- | :--- |
| Inside ComfyUI: copilot panels, LLM nodes in the graph | Build or change one canvas |
| Beside ComfyUI: MCP servers, HTTP bridges | Submit graphs, list models, fetch outputs |
| Above all backends: this repository | Route work across local GPUs and cloud APIs, hand jobs to cheaper models, keep budgets, check the files on disk and keep what was learned |

<p align="center">
  <a href="assets/loop-light.svg">
    <picture>
      <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="assets/loop-narrow-dark.svg">
      <source media="(max-width: 600px)" srcset="assets/loop-narrow-light.svg">
      <source media="(prefers-color-scheme: dark)" srcset="assets/loop-dark.svg">
      <img alt="Nine-step execution loop: Intake, Inventory, Plan, Probe, Smoke, Run, Verify, Record, Clean" src="assets/loop-light.svg" width="880">
    </picture>
  </a>
</p>

Every job, from one test image to bringing up a new model, runs the same nine steps: intake (what to
prove), inventory (what exists), plan (print it before running), probe (idle, models present), smoke
(one image first), run (into its own folder), verify (look at the files), record (ledgers and model
cards) and clean (trash the test clutter).

Five ideas sit behind the [24 working rules](docs/en/00-philosophy.md):

1. Agents orchestrate and backends only render. Planning, dispatch, budgets and memory stay with the agent.
2. Files on disk and live machines are the truth. Docs, exit codes and a worker's report are claims until checked.
3. GPU time, paid credits and human attention are scarce, in that order of thrift.
4. Machines narrow the candidates and people decide taste.
5. Keep measured facts apart from assumptions. Keep the dated lesson and discard the test renders.

## Field manual

Fourteen chapters in English and Chinese. Start with [Philosophy](docs/en/00-philosophy.md), then
follow the line for your setup, or browse the [index](docs/INDEX.md).

| Your setup | Read |
| :--- | :--- |
| One local GPU | [Render discipline](docs/en/06-render-discipline.md) · [Debugging](docs/en/05-debugging.md) · [Model bring-up](docs/en/04-model-bringup.md) · [Performance](docs/en/07-performance.md) |
| Cloud services only | [Providers](docs/en/09-providers.md) · [Prompting and review](docs/en/10-prompting-and-review.md) · [Inventory](docs/en/08-inventory.md) |
| Several machines and agents | [Architecture](docs/en/01-architecture.md) · [Environment](docs/en/02-environment.md) · [Dispatch](docs/en/03-dispatch.md) · [Continuity](docs/en/12-continuity.md) |

<details>
<summary>All 14 chapters, templates and utility tools</summary>

<br>

| Chapter | Focus |
| :--- | :--- |
| [00 · Philosophy](docs/en/00-philosophy.md) | The 24 working rules and why each one exists |
| [01 · Architecture](docs/en/01-architecture.md) | How the control plane and the execution plane connect |
| [02 · Environment](docs/en/02-environment.md) | Reference hardware and what runs where |
| [03 · Dispatch](docs/en/03-dispatch.md) | Model tiers, task packets and acceptance |
| [04 · Model bring-up](docs/en/04-model-bringup.md) | A new model or runtime, from download to verdict |
| [05 · Debugging](docs/en/05-debugging.md) | Symptom, cause, first check; remote Windows traps |
| [06 · Render discipline](docs/en/06-render-discipline.md) | Smoke tests, isolation, queues, GPU etiquette, cleanup |
| [07 · Performance](docs/en/07-performance.md) | A/B method, variance, quantization and distillation verdicts |
| [08 · Inventory](docs/en/08-inventory.md) | Models, LoRAs, recipes, outputs, archives and ledgers |
| [09 · Providers](docs/en/09-providers.md) | Local boxes, NovelAI, Midjourney, Civitai, GPT Image |
| [10 · Prompting and review](docs/en/10-prompting-and-review.md) | Per-model prompt rules, delegated prompting, taste logs |
| [11 · Safety and privacy](docs/en/11-safety-and-privacy.md) | Managed egress, gates, secrets, the public and private split |
| [12 · Continuity](docs/en/12-continuity.md) | Memory files, state snapshots, handoffs, task tracking |
| [13 · Lessons](docs/en/13-lessons.md) | Dated incidents and the rules they produced |

[`templates/`](templates/) holds task packets, model cards, A/B write-ups, run orders, handoffs,
`LOCAL.md` and subagent definitions; [`tools/`](tools/) holds the privacy and release checks, a GPU
kernel classifier and a GEMM probe; the [glossary](lab/skills/agent-genops/references/glossary.md)
explains the terms. Local scripts named in the chapters (intent routers, model indexes, personal
ledgers) do not ship here; [`SKILL.md`](lab/skills/agent-genops/SKILL.md) defines what each role must do.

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

Single-chain work stays in the root session. See [Dispatch](docs/en/03-dispatch.md) and
[`templates/agents/`](templates/agents/).

| Node | Hardware | Role |
| :--- | :--- | :--- |
| Controller | MacBook Air, Apple M5 (10-core), 24 GB | Runs coding agents; renders nothing |
| Box A | Windows · RTX 5080 16 GB · Ryzen 7 9800X3D · 48 GB RAM | Quality renders and LoRA training; yields to gaming, sleeps when idle |
| Box B | Windows · RTX 4060 Ti 16 GB · 32 GB RAM | Drafts, tests and datasets; sleeps when idle |
| Linux node | Two NVIDIA DGX Spark, head and worker | Batch jobs and model serving |

Orchestration uses Claude Code (an Opus 5.5 root session with tiered subagents),
[herdr](https://github.com/herdrdev/herdr) for external workers and
[bd (beads)](https://github.com/gastownhall/beads) for task tracking. Rendering runs ComfyUI 0.42.1
plus loopback-only side instances for newer architectures.

</details>

## Governance and license

Every commit, branch and pull request is scanned locally and in CI by
[`tools/privacy_scan.py`](tools/privacy_scan.py) and Betterleaks for LAN addresses, home paths,
credentials and image-generation metadata embedded in pictures. Turn on the repository hooks right
after cloning:

```bash
git config core.hooksPath .githooks
```

Personal exclusion patterns stay outside the repository in `~/.config/agent-genops/private_rules.json`
(see [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md)). Contributions are welcome; please read
[CONTRIBUTING.md](CONTRIBUTING.md) first.

| Scope | License |
| :--- | :--- |
| Everything not listed below: docs, skills, templates, tools, `comfyui/`, `prompt-qa/`, `hardware/`, `lab/gpt-curator/`, `lab/benchmarks/` | [Apache-2.0](LICENSE) |
| [`lab/artfetch/`](lab/artfetch/LICENSE), [`lab/cwc/`](lab/cwc/LICENSE) (graphs it generates belong to their workflow owners, [details](lab/cwc/LICENSE-OUTPUTS.md)) | Apache-2.0 |
| [`lab/rdbg/`](lab/rdbg/) | [Apache-2.0](lab/rdbg/LICENSE-APACHE) or [MIT](lab/rdbg/LICENSE-MIT) |
| [`prompt-qa/visual-2afc-eye/`](prompt-qa/visual-2afc-eye/LICENSE) | MIT |
