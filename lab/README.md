English | [中文](README.zh-CN.md)

# Lab

Development, training and research, written for strong coding agents and the people who run them.
Everyday ComfyUI work lives in [comfyui](../comfyui/), prompts and picture checks in
[prompt-qa](../prompt-qa/), and the choice of model for a GPU in [hardware](../hardware/).

## Skills

| Skill | What it covers |
|---|---|
| [agent-genops](skills/agent-genops/SKILL.md) | The working method: roles, the agent loop, model bring-up, debugging, render discipline, A/B tests, inventory, providers and dispatch |
| [lora-training](skills/lora-training/SKILL.md) | Training a LoRA on a stable line, end to end: material, captions, training, evaluation and release |

To install, copy a skill folder into your agent's skills folder (for Claude Code, `.claude/skills/`
in your project), or install the repository's root plugin, which carries every skill.

## Tools

| Tool | What it does |
|---|---|
| [cwc](cwc/) | Compiles a ComfyUI API graph into a grouped, laid-out canvas that exports the same prompt |
| [artfetch](artfetch/) | Finds illustrations across sources, removes duplicates and stages a training set |
| [gpt-curator](gpt-curator/) | Screens SFW image datasets with a vision model and keeps a resumable local ledger |
| [rdbg](rdbg/) | Runs PowerShell on a Windows host over ssh without quoting problems |
| [benchmarks](benchmarks/) | Graphs, scripts and raw numbers behind our speed measurements |

Each tool has its own README with build and test commands, run from inside its folder, and its own
CI workflow.
