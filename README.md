<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="assets/banner-narrow-dark.svg">
  <source media="(max-width: 600px)" srcset="assets/banner-narrow-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <img alt="Agent GenOps — agent-first engineering for local generative models" src="assets/banner-light.svg" width="880">
</picture>

<br>

**Agent-first engineering suite & field manual for running, debugging, and deploying local generative models.**

**English** · [简体中文](README.zh-CN.md)

<a href="#the-suite">The Suite</a> · <a href="#quickstart">Quickstart</a> · <a href="#architecture--execution-loop">Architecture</a> · <a href="#field-manual">Field Manual</a> · <a href="#governance--license">Governance</a>

<br>

<a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-1f2328?style=flat-square"></a>
<a href="README.zh-CN.md"><img alt="Bilingual: EN / 中文" src="https://img.shields.io/badge/docs-EN%20%7C%20%E4%B8%AD%E6%96%87-e8590c?style=flat-square"></a>
<a href="https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0"><img alt="Starter Pack v0.1.0" src="https://img.shields.io/badge/starter_pack-v0.1.0-0f766e?style=flat-square"></a>
<img alt="Updated December 2026" src="https://img.shields.io/badge/updated-2026--12-1f2328?style=flat-square">

</div>

<br>

> **Agents plan, dispatch, verify, and record. ComfyUI and cloud services only render.**
>
> Everything here comes from one real production setup—a laptop running coding agents above local GPU boxes and cloud backends—distilled into **seven standalone tools**, **two companion ComfyUI packs**, a **zero-custom-node starter kit**, an **installable Agent Skill**, and a **14-chapter field manual** backed by dated measurements and incident logs.

---

## The Suite

Seven self-contained engineering tools live inside this repository, each with its own README, test suite, and build commands.

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="lab/artfetch/README.md"><b><code>artfetch</code></b></a> &nbsp;<sub><code>Rust · CLI</code></sub><br><br>
      Multi-source illustration discovery (13 channels), completion-gated harvesting, crop-aware work-family clustering, verified S3 dataset freeze, and <b>SFW-only Decision API visual triage</b> (<code>triage</code> + offline <code>stage --decision-json</code>) for Gemini &amp; OpenRouter.
    </td>
    <td width="50%" valign="top">
      <a href="lab/cwc/README.md"><b><code>cwc</code></b></a> &nbsp;<sub><code>Python · Compiler</code></sub><br><br>
      Compiles ComfyUI API graphs into clean native canvas workflows—grouped, laid out by preset, routed with link reroutes, and round-trip verified to export the exact prompt it was built from.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="comfyui/workbench/README.md"><b><code>workbench</code></b></a> &nbsp;<sub><code>ComfyUI · 18-Engine</code></sub><br><br>
      Zero-lag 18-architecture ComfyUI <code>0.4</code> mega-workbench (300+ nodes across SDXL, Flux 1/2/3, Anima, MOSS-Image, Qwen-Image 2.1, MiniMax-H3, HiDream, and more) collapsed into ~47 flat 1-level native subgraph blocks.
    </td>
    <td width="50%" valign="top">
      <a href="comfyui/canvas-turbo/README.md"><b><code>canvas-turbo</code></b></a> &nbsp;<sub><code>Frontend · Anti-Lag</code></sub><br><br>
      Zero-dependency ComfyUI frontend extension and lazy/VRAM node pack for 200–500+ node graphs: zoom-adaptive LOD, offscreen Vue Nodes 2.0 DOM freeze, LRU preview texture capping, and a live HUD auditor.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="prompt-qa/visual-2afc-eye/README.md"><b><code>visual-2afc-eye</code></b></a> &nbsp;<sub><code>Web · Pure NumPy</code></sub><br><br>
      Keyboard-driven 2AFC blind visual comparison UI with metadata-stripped lossless PNG packaging and pure-NumPy Bradley-Terry ranking for honest A/B model and LoRA taste evaluations.
    </td>
    <td width="50%" valign="top">
      <a href="lab/rdbg/README.md"><b><code>rdbg</code></b></a> &nbsp;<sub><code>Rust · SSH</code></sub><br><br>
      Single-binary Rust CLI that executes PowerShell scripts on remote Windows GPU hosts over your system OpenSSH configuration with clean exit codes and zero nested shell-quoting traps.
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <a href="lab/gpt-curator/README.md"><b><code>gpt-curator</code></b></a> &nbsp;<sub><code>Python · Vision Curation</code></sub><br><br>
      Fail-closed SFW image dataset curation CLI using resumable parallel Codex multimodal screening, deterministic pixel/dHash prefiltering, content-addressed SQLite permanent quarantine, holistic pool audits (OKLab luminance + overview sheet), and atomic SHA-256 dataset freeze.
    </td>
  </tr>
</table>

### Companion ComfyUI Custom-Node Packs

Two standalone repositories designed to clone directly into `ComfyUI/custom_nodes/`:

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="https://github.com/lepetitprince716-prog/comfyui-blindbox-draft"><b><code>comfyui-blindbox-draft</code></b></a> &nbsp;<sub><code>Apache-2.0</code></sub><br><br>
      Local Midjourney-style Blind-Box Draft Mode for Anima (28-block): true multi-prompt <code>micro_batch=4</code> sampling, single <code>0–100</code> chaos knob, 4-role LoRA co-grouping, decoupled 32-tile preview wall, Strict/Creative HD Enhance, and headless <code>draft_cli.py</code>.
    </td>
    <td width="50%" valign="top">
      <a href="https://github.com/lepetitprince716-prog/comfyui-moss-accel"><b><code>comfyui-moss-accel</code></b></a> &nbsp;<sub><code>Apache-2.0</code></sub><br><br>
      Zero-dependency consumer acceleration suite for MOSS-Image: DiT forward-count skipping (<code>fast</code> + <code>refine</code>, phased <code>fast_50</code> 2.05× on 50-step Base—2 MP two-pass in ~36 s on a 16 GB 4060 Ti) plus Slim Qwen3.5-9B Text Encoder loaders (<code>Row-W8A16</code> 7.94 GB / <code>W4A8</code> 4.93 GB).
    </td>
  </tr>
</table>

---

## Quickstart

### 1. Zero-Custom-Node ComfyUI Starter Pack (`v0.1.0`)

Need drag-and-drop ComfyUI `>= 0.42` workflows (`100%` built-in core nodes) and a zero-`pip` sweep & sharpness benchmark CLI without cloning the monorepo?

- **Direct download (`~568 KB`)**: **[`agent-comfyui-starter-v0.1.0.zip`](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip)** · [Release Notes](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)
- **What's inside**: `cwc`-compiled canvases (`01-moss-fast12-hires-20s`, `02-moss-style-lora-ab` with `Ctrl+B` bypass + `.svg` previews), `comfy_sweep.py` (`probe` / `smoke` / `sweep` / pure-Python Laplacian `metrics`), and `skills/comfyui-zero-node-pilot/SKILL.md`.
- **Companion weights & baselines**: Free SFW LoRAs at **[civitai.com/user/lepetitprince716355](https://civitai.com/user/lepetitprince716355)** (`#3063613` Fast-12 OPD, `#3061816` IceBrush), plus minimal SDXL graphs in [`workflows/`](workflows/).

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py probe --url http://127.0.0.1:8188
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

### 2. Install the Agent Skill

The [`lab/skills/agent-genops/`](lab/skills/agent-genops/) folder lets any coding agent load the same rules, roles, and references on demand.

**Claude Code (plugin marketplace):**

```text
/plugin marketplace add lepetitprince716-prog/agent-genops
/plugin install agent-genops@agent-genops
```

Then copy [`templates/LOCAL.example.md`](templates/LOCAL.example.md) to `~/.config/agent-genops/LOCAL.md` (stays strictly on your machine), optionally copy [`templates/agents/`](templates/agents/) into `~/.claude/agents/`, and test with:
*"Use agent-genops to plan one smoke render on my ComfyUI at http://127.0.0.1:8188."*

<details>
<summary><b>Codex, Cursor, Grok Build &amp; local symlink setup</b></summary>

<br>

```bash
git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
mkdir -p ~/.claude/skills
ln -s ~/agent-genops/skills/agent-genops ~/.claude/skills/agent-genops
```

| Agent | Skill directory |
| :--- | :--- |
| **Claude Code** | `~/.claude/skills/` *(or `.claude/skills/` in a project)* |
| **Codex** | `~/.agents/skills/` *(or `.agents/skills/` in a project)* |
| **Cursor** | `~/.cursor/skills/` or `~/.agents/skills/` |
| **Grok Build** | `~/.grok/skills/` *(or `.grok/skills/` in a project)* |

See [`templates/agents/README.md`](templates/agents/README.md) for mapping worker tiers to small, mid, or large models on non-Claude platforms.

</details>

---

## Architecture & Execution Loop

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

Most generative-AI agent tools live *inside* ComfyUI or sit *beside* it as a thin bridge. **Agent GenOps places the agent platform above every backend**—holding budgets, task queues, artifact verification, and persistent memory while treating every local GPU box or cloud service as a swappable executor.

| Placement | Scope |
| :--- | :--- |
| **Inside ComfyUI** *(copilot panels, in-graph LLM nodes)* | Build or tweak a single canvas |
| **Beside ComfyUI** *(MCP servers, HTTP bridges)* | Submit graphs, list models, pull outputs |
| **Above all backends** *(this repository)* | Route across local GPUs and cloud APIs, delegate to cheaper model tiers, enforce budgets, verify bytes on disk, and persist lessons |

<br>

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

Every job—from a single smoke test to bringing up a new DiT architecture—walks the same nine gates:

> **`01 Intake`** *(what to prove)* → **`02 Inventory`** *(existing assets)* → **`03 Plan`** *(print before running)* → **`04 Probe`** *(idle & models present?)* → **`05 Smoke`** *(1 image first)* → **`06 Run`** *(isolated output dir)* → **`07 Verify`** *(inspect actual artifacts)* → **`08 Record`** *(ledgers & cards)* → **`09 Clean`** *(trash test clutter)*

### Five Axioms Behind the 24 Rules

1. **Agents orchestrate; backends only render.** Planning, dispatch, budgets, and memory stay in the control plane.
2. **Disk & live machines are truth.** Docs, exit codes, and worker self-reports are claims until verified.
3. **GPU time, credits, and human attention are scarce.** Spend them in that order of thriftiness.
4. **Machines eliminate candidates; humans decide taste.** Never outsource final aesthetic judgment.
5. **Separate measured facts from assumptions.** Keep the dated lesson; discard the test renders.

Browse the full **[24 rules](docs/en/00-philosophy.md)**:
[Where the work lives](docs/en/00-philosophy.md#1-where-the-work-lives) (1–4) ·
[Truth & evidence](docs/en/00-philosophy.md#2-truth-and-evidence) (5–8) ·
[Scarce resources](docs/en/00-philosophy.md#3-scarce-resources) (9–13) ·
[Agents & dispatch](docs/en/00-philosophy.md#4-agents-and-dispatch) (14–17) ·
[Memory & honesty](docs/en/00-philosophy.md#5-memory-and-honesty) (18–21) ·
[Creative work](docs/en/00-philosophy.md#6-creative-work) (22–24).

---

## Field Manual

Start with [Philosophy](docs/en/00-philosophy.md), then jump straight to the track matching your setup—or browse the full [Documentation Index](docs/INDEX.md).

| Your setup | Recommended reading path |
| :--- | :--- |
| **Single local GPU** | [Render discipline](docs/en/06-render-discipline.md) · [Debugging](docs/en/05-debugging.md) · [Model bring-up](docs/en/04-model-bringup.md) · [Performance](docs/en/07-performance.md) |
| **Cloud services only** | [Providers](docs/en/09-providers.md) · [Prompting & review](docs/en/10-prompting-and-review.md) · [Inventory](docs/en/08-inventory.md) |
| **Multi-machine & multi-agent** | [Architecture](docs/en/01-architecture.md) · [Environment](docs/en/02-environment.md) · [Dispatch](docs/en/03-dispatch.md) · [Continuity](docs/en/12-continuity.md) |

<details>
<summary><b>All 14 chapters, templates &amp; utility tools</b></summary>

<br>

| Chapter | Focus |
| :--- | :--- |
| [00 · Philosophy](docs/en/00-philosophy.md) | The 24 working rules and why each one exists |
| [01 · Architecture](docs/en/01-architecture.md) | Connecting the control plane and execution plane |
| [02 · Environment](docs/en/02-environment.md) | Reference hardware topology and workload placement |
| [03 · Dispatch](docs/en/03-dispatch.md) | Model tiers, task packets, and acceptance gates |
| [04 · Model bring-up](docs/en/04-model-bringup.md) | Adopting a new model or runtime from download to verdict |
| [05 · Debugging](docs/en/05-debugging.md) | Symptom → cause → first check; remote Windows traps |
| [06 · Render discipline](docs/en/06-render-discipline.md) | Smoke tests, isolation, queues, GPU etiquette, cleanup |
| [07 · Performance](docs/en/07-performance.md) | A/B methodology, variance, quantization & distillation verdicts |
| [08 · Inventory](docs/en/08-inventory.md) | Models, LoRAs, recipes, outputs, archives, and ledgers |
| [09 · Providers](docs/en/09-providers.md) | Local boxes, NovelAI, Midjourney, Civitai, GPT Image |
| [10 · Prompting & review](docs/en/10-prompting-and-review.md) | Per-model prompt rules, delegated prompting, taste logs |
| [11 · Safety & privacy](docs/en/11-safety-and-privacy.md) | Managed egress, gates, secrets, public/private split |
| [12 · Continuity](docs/en/12-continuity.md) | Memory files, state snapshots, handoffs, task tracking |
| [13 · Lessons](docs/en/13-lessons.md) | Dated incidents and the rules they produced |

**Supporting directories**: [`templates/`](templates/) (task packets, model cards, A/B write-ups, run orders, handoffs, `LOCAL.md`, subagent definitions), [`tools/`](tools/) (privacy & release scanner, GPU kernel classifier, GEMM probe), and the [Glossary](lab/skills/agent-genops/references/glossary.md). Note that example local scripts referenced in the prose (intent routers, model indexes, personal ledgers) do not ship here; [`SKILL.md`](lab/skills/agent-genops/SKILL.md) defines each role's contract.

</details>

<details>
<summary><b>Dispatch tiers &amp; reference hardware</b></summary>

<br>

#### Dispatch at a glance

| Workload | Assigned role |
| :--- | :--- |
| Bulk reading, extraction, log digests, run-and-report | Haiku worker |
| Multi-source research; retries after a Haiku miss | Sonnet worker |
| Ordinary implementation and debugging | Opus worker *(medium)* |
| Multi-file changes, design calls, contract work | Opus worker *(high)* |
| Settled designs; long goal-driven tuning runs | Sonnet worker *(max)* |
| Pre-execution plan review / pre-commit claim audit | Plan reviewer / Fact checker |
| Parallel lanes on external model providers | [herdr](https://github.com/herdrdev/herdr) workers *(Cursor Composer, DeepSeek)* |

Single-chain work stays in the root session. See [Dispatch](docs/en/03-dispatch.md) and [`templates/agents/`](templates/agents/).

#### Reference setup

| Node | Hardware | Role |
| :--- | :--- | :--- |
| **Controller** | MacBook Air, Apple M5 (10-core), 24 GB | Runs coding agents; renders nothing |
| **Box A** | Windows · RTX 5080 16 GB · Ryzen 7 9800X3D · 48 GB RAM | Quality renders & LoRA training *(yields to gaming; sleeps when idle)* |
| **Box B** | Windows · RTX 4060 Ti 16 GB · 32 GB RAM | Drafts, tests, and datasets *(sleeps when idle)* |
| **Linux node** | Dual NVIDIA DGX Spark *(head + worker)* | Batch jobs and model serving |

Orchestration uses Claude Code (`Opus 5.5` root + tiered subagents), [herdr](https://github.com/herdrdev/herdr) for external workers, and [bd (beads)](https://github.com/gastownhall/beads) for task tracking. Rendering runs ComfyUI `0.42.1` plus loopback-only sidecar instances for newer architectures.

</details>

---

## Governance & License

**Privacy-first public repository.** Every commit, branch, and pull request is scanned locally and in CI by [`tools/privacy_scan.py`](tools/privacy_scan.py) and Betterleaks for LAN addresses, home paths, credentials, and embedded image-generation metadata. Enable the repository hooks right after cloning:

```bash
git config core.hooksPath .githooks
```

Personal exclusion patterns belong outside the repository in `~/.config/agent-genops/private_rules.json` (see [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md)). Contributions are welcome—please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

| Scope | License |
| :--- | :--- |
| Top-level docs, skill, templates, tools, [`comfyui/workbench/`](comfyui/workbench/), [`comfyui/canvas-turbo/`](comfyui/canvas-turbo/) | [Apache-2.0](LICENSE) |
| [`lab/artfetch/`](lab/artfetch/LICENSE) · [`lab/cwc/`](lab/cwc/LICENSE) *(generated graphs belong to their workflow owners — [details](lab/cwc/LICENSE-OUTPUTS.md))* | Apache-2.0 |
| [`lab/rdbg/`](lab/rdbg/) | Dual [Apache-2.0](lab/rdbg/LICENSE-APACHE) / [MIT](lab/rdbg/LICENSE-MIT) |
| [`prompt-qa/visual-2afc-eye/`](prompt-qa/visual-2afc-eye/LICENSE) | MIT |
