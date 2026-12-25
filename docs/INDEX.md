# Repository index

English · [中文](INDEX.zh-CN.md)

Everything in the repository, by folder. The [README](../README.md) is the way in.

| Area | What it is | Where | Start with |
|---|---|---|---|
| underlight | Underlight Sketchiii, the desk for pictures in ComfyUI, with its installer, its skills and the list of models that everything else here reads | `underlight/` | [README](../README.md), also in [简体中文](../README.zh-CN.md), [繁體中文](../README.zh-TW.md), [日本語](../README.ja.md) and [한국어](../README.ko.md) |
| add-ons | NovelAI and Midjourney for the desk, off until you switch one on | `addons/` | [addons/README.md](../addons/README.md) |
| comfyui | Daily ComfyUI work: check the server and a workflow, explain errors, starting settings, render, sweep, repaint one part | `comfyui/` | [comfyui/README.md](../comfyui/README.md) |
| prompt-qa | Prompts in the form each model family reads, with a lint; a review sheet for finished pictures; blind A/B comparison | `prompt-qa/` | [prompt-qa/README.md](../prompt-qa/README.md) |
| hardware | The model builds a computer can run, with each file to download | `hardware/` | [hardware/README.md](../hardware/README.md) |
| midjourney | Midjourney prompts checked offline, batches previewed on a numbered sheet, only the picks downloaded | `midjourney/` | [midjourney/README.md](../midjourney/README.md) |
| lab | The agent-genops method; artfetch, gpt-curator, rdbg, speed-test and training-set scripts, benchmark data | `lab/` | [lab/README.md](../lab/README.md) |
| Docs | The whole method: 24 rules, architecture, dispatch, render discipline, debugging, performance, inventory, memory | `docs/en/`, `docs/zh/` | [Philosophy](en/00-philosophy.md) |
| Plugins | Three Claude Code plugins in one marketplace: the desk's skills, the toolbox without midjourney, and the comfyui skill alone | `.claude-plugin/`, `underlight/.claude-plugin/`, `comfyui/.claude-plugin/` | [README](../README.md#install-the-toolbox) |
| Templates and workflows | Task packet, handoff, model card and other forms; tiered subagents; three standard SDXL workflows | `templates/`, `workflows/` | [templates/README.md](../templates/README.md) |
| Companion nodes | Standalone ComfyUI custom node repos that clone directly into `ComfyUI/custom_nodes/` | External repos | [Companion ComfyUI nodes](#companion-comfyui-nodes) |
| Guard | Privacy scan, secret scan, workflow allowlist, release check, git hooks, CI | `tools/`, `.githooks/`, `check`, `tests/`, `.github/workflows/` | [tools/README.md](../tools/README.md), [AGENTS.md](../AGENTS.md) |

## Skills

Nine skills. Three belong to the desk in `underlight/`; six are in the toolbox. The five in comfyui, prompt-qa, hardware and midjourney are written for any
agent, low-cost models included: each has hard rules and a script that does the checking and prints
complete next commands. prompt-check, image-qa and model-picker read the comfyui skill next to them, so install
them side by side. midjourney needs Bun and drives a signed-in browser, so the plugin leaves it out and
you install it by its own guide. The one in lab assumes a strong coding agent.

| Skill | What it covers | Where |
|---|---|---|
| [underlight](../underlight/skills/underlight/SKILL.md) | Making and changing pictures with the desk, from the first day to repairs | `underlight/skills/underlight/` |
| [picture-prompt](../underlight/skills/picture-prompt/SKILL.md) | Turning an idea into words for the models the desk draws with | `underlight/skills/picture-prompt/` |
| [comfyui](../comfyui/skills/comfyui/SKILL.md) | Server and workflow checks, 93 known errors with fixes, starting settings for 71 model families, render, sweep and point repair | `comfyui/skills/comfyui/` |
| [prompt-check](../prompt-qa/skills/prompt-check/SKILL.md) | A script that checks finished words before they are drawn, for each model family | `prompt-qa/skills/prompt-check/` |
| [image-qa](../prompt-qa/skills/image-qa/SKILL.md) | A review sheet where the user clicks what to repaint, and the repaint commands it produces | `prompt-qa/skills/image-qa/` |
| [model-picker](../hardware/skills/model-picker/SKILL.md) | The anime, general and editing builds that fit a computer's GPU memory and RAM | `hardware/skills/model-picker/` |
| [midjourney](../midjourney/skills/midjourney/SKILL.md) | Offline prompt lint, paced batches with a numbered sheet, 4K of the picks | `midjourney/skills/midjourney/` |
| [agent-genops](../lab/skills/agent-genops/SKILL.md) | The working method: roles, the loop, hard rules, dispatch tiers, when to stop and ask | `lab/skills/agent-genops/` |
| [lora-training](../underlight/skills/lora-training/SKILL.md) | A LoRA from material to release: stages, checks, blind judging, verdicts, the two points where a person looks | `underlight/skills/lora-training/` |

On start the agent-genops skill reads `~/.config/agent-genops/LOCAL.md` on your machine; its template
is [LOCAL.example.md](../templates/LOCAL.example.md).

The docs describe a router, a model index and ledgers that do not ship here. With a plain ComfyUI, use
`GET /queue` to probe, `POST /prompt` to render and `GET /history/<id>` to fetch, or let
[`comfy.py`](../comfyui/README.md) do it: `queue`, `run`, and `models --find TEXT` to look up a file. The
roles table in [SKILL.md](../lab/skills/agent-genops/SKILL.md) covers the rest.

The docs and the agent-genops references cover the same ground. When one side changes, check the other.

| Docs page | Skill reference |
|---|---|
| Philosophy | Hard rules in SKILL.md |
| Architecture | `architecture.md` |
| Dispatch | `dispatch.md` |
| Model bring-up | `model-bringup.md` |
| Debugging | `debug.md`, `windows-gpu-box.md` |
| Render discipline | `render-discipline.md` |
| Performance | `perf-ab.md` |
| Inventory | `inventory.md` |
| Providers | `providers.md` |
| Prompting and review | `prompt-rules.md`, `review-loop.md` |
| Safety and privacy | `safety.md` |
| Continuity | `continuity.md` |
| Environment, Lessons | No direct counterpart; the glossary `glossary.md` exists only in the skill |

## Docs

Fourteen pages in English and fourteen in Chinese, matched page for page; the Chinese pages are written natively. Read Philosophy first, then pick by setup.

| Page | What it answers |
|---|---|
| [Philosophy](en/00-philosophy.md) | The 24 working rules in six groups, with their reasons |
| [Architecture](en/01-architecture.md) | How the control plane and the execution plane connect |
| [Environment](en/02-environment.md) | Machine roles, what runs where, and what to record about your own |
| [Dispatch](en/03-dispatch.md) | Which model tier gets which job; task packets; acceptance |
| [Model bring-up](en/04-model-bringup.md) | A new model or runtime, from download to verdict |
| [Debugging](en/05-debugging.md) | Symptom, likely cause, first check; remote Windows traps |
| [Render discipline](en/06-render-discipline.md) | Smoke tests, output isolation, queues, GPU etiquette, cleanup |
| [Performance](en/07-performance.md) | A/B method, variance, quantization and distillation verdicts |
| [Inventory](en/08-inventory.md) | Models, LoRAs, recipes, outputs, archives, ledgers |
| [Providers](en/09-providers.md) | Local boxes, NovelAI, Midjourney, Civitai, GPT Image |
| [Prompting and review](en/10-prompting-and-review.md) | Per-model prompt rules, delegated prompt writing, the taste method |
| [Safety and privacy](en/11-safety-and-privacy.md) | Managed egress, gates, secrets, the public and private split |
| [Continuity](en/12-continuity.md) | Memory files, state snapshots, handoffs, the task tracker |
| [Lessons](en/13-lessons.md) | Incidents and the rules they produced |

Every job runs the same loop: intake, inventory, plan, probe, smoke, run, verify, record, clean. The stop condition for each step is in the loop table of [SKILL.md](../lab/skills/agent-genops/SKILL.md).

## Templates and workflows

[templates/](../templates/README.md) holds forms to copy and fill in: task packet, handoff, memory entry, run order, smoke check, model card, A/B write-up, prompt rulebook, incident rule, `LOCAL.example.md` and `fleet.example.yaml`.

`templates/agents/` holds the seven worker roles behind the dispatch tiers, from `haiku-worker` to `fact-checker`. Each file is Claude Code front matter over plain instructions that any agent can use. In Claude Code, copy them to `~/.claude/agents/`; the plugin does not install them. For other agents, [its README](../templates/agents/README.md) gives each role a model size, an effort and an access level.

[workflows/](../workflows/README.md) holds three minimal SDXL workflows: text to image, hires fix, and two optional LoRAs. Each folder has the hand-written input graph, the canvas `*.ui.json` and API prompt `*.api.json` that `cwc compile` produced, and a README with the model source, licence and settings. Every file passes the `tools/workflow_policy.py` allowlist. The folder stays at the root because the release check's workflow policy covers it there.

## Tools

Each tool has its own README and tests and sits in the module it serves. They do not call each other. The guard covers their folders.

| Tool | Module | What it does | Read |
|---|---|---|---|
| `visual-2afc-eye` | prompt-qa | Blind side-by-side picture comparison with a Bradley-Terry ranking | [README](../prompt-qa/visual-2afc-eye/README.md) |
| `cwc` | underlight | Compiles a ComfyUI API graph into a grouped, laid-out canvas with native reroutes, and checks that it exports the same prompt | [README](../underlight/canvas/cwc/README.md), [ARCHITECTURE](../underlight/canvas/cwc/docs/ARCHITECTURE.md) |
| `artfetch` | lab | Searches illustrations across sources, filters by completion, deduplicates across platforms, stages 1536 px JPEG sets | [README](../lab/artfetch/README.md) |
| `gpt-curator` | lab | Screens an image dataset with a vision model and keeps a resumable local ledger | [README](../lab/gpt-curator/README.md) |
| `perf` | lab | Speed-test scripts: interleaved ComfyUI A/B runs, a GPU kernel classifier, a GEMM probe, a read-only safetensors loader | [README](../lab/perf/README.md) |
| `training` | lab | A gate for training sets, an image store with semantic dedup, a lint for Civitai pages | [README](../lab/training/README.md) |
| `rdbg` | lab | Runs PowerShell on a Windows host over the system `ssh`, free of local quoting and command-line length limits | [README](../lab/rdbg/README.md) |

The `cwc` pipeline takes authoring JSON through normalize and instantiate, or an existing canvas/PNG through ingest, then runs annotate, layout, route, notes, verify and emit — one folder each under `underlight/canvas/cwc/`. `underlight/canvas/cwc/tools/oracle/` measures node sizes and exports in a real ComfyUI frontend as the reference for the tests; `underlight/canvas/cwc/showcase/` has three worked examples; `underlight/canvas/cwc/skills/` teaches an agent to write API graphs.

## Companion ComfyUI nodes

ComfyUI custom node packs stay in standalone repositories rather than subfolders here so their repository root maps directly to `ComfyUI/custom_nodes/<pack>/` and keeps PyTorch/ComfyUI dependencies out of this repository's CI.

| Repository | What it does | Agent / CLI hook |
|---|---|---|
| [comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft) | Local Midjourney-style Blind-Box Draft Mode for Anima (28-block): multi-prompt `micro_batch=4`, single `0–100` chaos knob, 4-role LoRA co-grouping, decoupled 32-tile fullscreen preview wall, Strict/Creative HD Enhance | `scripts/draft_cli.py` (`deal`, `draft`, `enhance`) |
| [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel) | Cuts MOSS-Image DiT forwards via guidance reuse and linear sigma extrapolation (`fast`, phased 50-step `fast_50` 2.05×, and `refine` presets) plus zero-commit Slim Qwen3.5-9B text encoder loaders (`Row-W8A16` 7.94 GB / `W4A8` 4.93 GB) | Drop-in MODEL & CLIP loader nodes + API/UI two-pass workflows |

## Guard

| Part | Job |
|---|---|
| [privacy_scan.py](../tools/privacy_scan.py) | Scans for LAN addresses, home paths, emails, token shapes and image-generation metadata; private rules stay outside the repo |
| `tools/secret_scan.sh` | Second scan for secrets, a wrapper around Betterleaks |
| [workflow_policy.py](../tools/workflow_policy.py) | Allowlist for `workflows/`: registered files, node types and model names only |
| `check` | `./check changed` while working, scans changes and runs the tests the paths select; `./check release` before publishing, read-only, maintainers only |
| `.githooks/` | pre-commit, commit-msg, pre-push; turn on with `git config core.hooksPath .githooks` after cloning |
| `tests/` | Tests for the guard itself |
| `.github/workflows/` | `privacy.yml` on every push and pull request; each module's and tool's CI on pushes to `main` and pull requests when its folder changes; `cwc-sweeps.yml` on demand |

## How it fits together

Somebody who wants to make pictures needs only `underlight/`. The rest is for people who run image work with agents: the docs are for them and the skills are for their agents. comfyui, prompt-qa and hardware cover the daily loop around a ComfyUI server: pick a model that fits, write the prompt, check the server and the workflow, render, look at the pictures and repaint what is broken. lab carries the method behind it and the work that needs a strong model: bringing up models, training LoRAs, building datasets and canvases.

The agent-genops skill learns the machine from `LOCAL.md`, dispatches with the task packets and subagents in `templates/`, and renders with the graphs in `workflows/`. `cwc` turns agent-written API graphs into canvases people can read, and `workflows/` is its output. `rdbg` handles the remote Windows render boxes in [Debugging](en/05-debugging.md). `artfetch` and `gpt-curator` prepare training sets for the LoRA line in lora-training.

The guard covers every folder and runs on every commit and push.

## Where to start

| Goal | Start here |
|---|---|
| Make pictures on this computer | [README](../README.md#start) |
| Let an AI set the desk up | [INSTALL](../underlight/INSTALL.md) |
| Take one piece of the desk, exchange a model or a trainer | [underlight/README.md](../underlight/README.md) |
| Build on the desk | [underlight/ARCHITECTURE.md](../underlight/ARCHITECTURE.md) |
| Know what leaves the computer | [PRIVACY](../PRIVACY.md#what-underlight-sketchiii-asks-the-network-for) |
| Know what comes from others, and its licence | [NOTICE](../NOTICE), [underlight/NOTICE](../underlight/NOTICE) |
| Keep a ComfyUI server working | [comfyui](../comfyui/README.md) |
| Write a prompt for a model family | [picture-prompt](../underlight/skills/picture-prompt/SKILL.md), then [prompt-check](../prompt-qa/README.md#prompt-check) |
| Check finished pictures and repaint parts | [image-qa](../prompt-qa/README.md#image-qa) |
| Choose a model for a graphics card | [hardware](../hardware/README.md) |
| Make pictures on Midjourney | [midjourney](../midjourney/README.md) |
| Train a LoRA | [lora-training](../underlight/skills/lora-training/SKILL.md) |
| Understand the method | [Philosophy](en/00-philosophy.md), then the [modules in the README](../README.md#modules) |
| Give your agent the skills | [README](../README.md#install-the-toolbox), then fill in `LOCAL.md` for agent-genops |
| Set up tiered workers | [templates/agents/](../templates/agents/README.md), with [Dispatch](en/03-dispatch.md) |
| Drag a workflow into ComfyUI | `*.ui.json` in `workflows/` |
| Turn an API graph into a clean canvas | [cwc tutorial](../underlight/canvas/cwc/showcase/README.md) |
| Compare the speed of two graphs | [lab/perf](../lab/perf/README.md), with [Performance](en/07-performance.md) |
| Debug a remote Windows box | [rdbg](../lab/rdbg/README.md), with [Debugging](en/05-debugging.md) |
| Build a training set | [artfetch](../lab/artfetch/README.md), then [gpt-curator](../lab/gpt-curator/README.md), then the gate in [lab/training](../lab/training/README.md) |
| Run 32-card Anima blind-box drafts in ComfyUI | [comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft) |
| Speed up MOSS-Image sampling in ComfyUI | [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel) |
| Commit a change | Turn on the hooks and run `./check changed`; see [CONTRIBUTING](../.github/CONTRIBUTING.md) |
| Check before publishing | `./check release` in [AGENTS.md](../AGENTS.md) |
| See what changed | [CHANGELOG](../CHANGELOG.md) |

The starter pack in the README (`comfy_sweep.py`, two moss workflows, the `comfyui-zero-node-pilot` skill) is a download on the [v0.1.0 release page](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0); it is not in the source tree.
