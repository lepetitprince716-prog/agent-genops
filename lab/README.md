English | [中文](README.zh-CN.md)

# Lab

Development, training and research, written for strong coding agents and the people who run them.
Everyday ComfyUI work lives in [comfyui](../comfyui/), prompts and picture checks in
[prompt-qa](../prompt-qa/), and the choice of model for a GPU in [hardware](../hardware/).

## Skills

| Skill | What it covers |
|---|---|
| [agent-genops](skills/agent-genops/SKILL.md) | The working method: roles, the agent loop, model bring-up, debugging, render discipline, A/B tests, inventory, providers and dispatch |
| [lora-training](../underlight/skills/lora-training/SKILL.md) | Training a LoRA on a stable line, end to end: material, captions, training, evaluation and release |

To install, copy a skill folder into your agent's skills folder (for Claude Code, `.claude/skills/`
in your project), or install the toolbox plugin (agent-genops) and, for lora-training, the desk's
(underlight-sketchiii); both are in this repository's marketplace.

## Tools

| Tool | What it does |
|---|---|
| [cwc](../underlight/canvas/cwc/) | Compiles a ComfyUI API graph into a grouped, laid-out canvas that exports the same prompt |
| [artfetch](artfetch/) | Finds illustrations across sources, removes duplicates and stages a training set |
| [gpt-curator](gpt-curator/) | Screens SFW image datasets with a vision model and keeps a resumable local ledger |
| [rdbg](rdbg/) | Runs PowerShell on a Windows host over ssh without quoting problems |
| [perf](perf/) | Speed-test scripts: interleaved A/B runs, a GPU kernel classifier, a GEMM probe and a read-only safetensors loader |
| [training](training/) | Checks around a LoRA run: a dataset gate, an image store and a Civitai page lint |
| [benchmarks](benchmarks/) | Graphs, scripts and raw numbers behind our speed measurements |

Each tool has its own README. artfetch, gpt-curator and rdbg are built and tested from inside
their folders and have their own CI workflows; the scripts in perf and training run from the
repository root and are tested by the root `tests/`.
