<p align="right"><sub><b>English</b> · <a href="README.zh-CN.md">简体中文</a></sub></p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="assets/hero-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="assets/hero-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
    <img alt="Random squares on the left settle into a sunset over water on the right" src="assets/hero-light.svg" width="828">
  </picture>
</p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/wordmark-dark.svg">
    <img alt="Agent GenOps" src="assets/wordmark-light.svg" height="52">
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

## Underlight Sketchiii, the easy way to draw

<p><a href="docs/sketchiii/README.md"><img src="assets/underlight/front-en.jpg" width="830" alt="A fox-eared girl sits by dark water on a ball of red wool as big as a boulder and eats noodles. She looks up at a lit sheet that hangs over her. It shows the desk with an AI connected: a yellow note that says A family is darning a sock as big as a hill, a button, Let Claude imagine it, and four pictures of that sock. A yellow slip falls towards her: Now the other one."></a></p>

You write one line, your AI writes it out for the image model, and your own graphics card draws four pictures. [Sketchiii](docs/sketchiii/README.md) is a page in your browser that takes part of this repository and makes it simple to use. It is for people who want to draw without opening ComfyUI, which runs underneath and comes with the installer.

If you work in ComfyUI itself, or have an agent run it for you, the toolbox below is yours. It stays the base: the methods for directing agents, the skills, LoRA training and the tools are developed here, and Sketchiii does not replace them. Each is looked after and installed by itself. The state before Sketchiii joined is kept as [v0.2.0](https://github.com/lepetitprince716-prog/agent-genops/tree/v0.2.0).

## Install

You need Git and Python 3.10 or newer.

1. Install the skills. In Claude Code, type these two lines, one after the other:

   ```
   /plugin marketplace add lepetitprince716-prog/agent-genops
   ```

   ```
   /plugin install agent-genops@agent-genops
   ```

   For Codex, Cursor, Grok Build or pi, run this in a terminal:

   ```bash
   git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
   mkdir -p ~/.agents/skills
   ln -s ~/agent-genops/{comfyui,prompt-qa,hardware,lab}/skills/* ~/.agents/skills/
   ```

2. Restart the agent and tell it where you are:
   - New to ComfyUI: "I have never installed ComfyUI. My GPU has 8 GB and the computer has 16 GB of RAM. Set it up and make my first picture." It checks what the computer can run, then walks you through the install and the model downloads.
   - Already using it: "This workflow throws an error, have a look." Then paste the error.

The agent runs the checks itself, and asks you before it installs, downloads, renders a batch or changes your files.

<details>
<summary>Other agents, updates and your own setup</summary>

<br>

- Any other agent: put the same skill folders where it loads skills from, side by side.
- Claude Code with DeepSeek as its model: see [DeepSeek's guide](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code).
- Update a clone: run `git pull` in `~/agent-genops`.
- The agent-genops skill reads `~/.config/agent-genops/LOCAL.md` to learn your machines. Start from [`templates/LOCAL.example.md`](templates/LOCAL.example.md).
- [`templates/agents/`](templates/agents/) holds subagent definitions, with model sizes for other platforms.

</details>

## Modules

<p>
  <a href="comfyui/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-comfyui-dark.svg">
    <img alt="comfyui: Checks the server and the workflow, explains errors, renders and repaints." src="assets/card-comfyui-light.svg" width="410">
  </picture></a>
  <a href="prompt-qa/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-prompt-qa-dark.svg">
    <img alt="prompt-qa: Writes the prompt each model reads. Click a flaw in the picture to repaint it." src="assets/card-prompt-qa-light.svg" width="410">
  </picture></a>
  <a href="hardware/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-hardware-dark.svg">
    <img alt="hardware: Names the models that fit your graphics card, with every file to download." src="assets/card-hardware-light.svg" width="410">
  </picture></a>
  <a href="midjourney/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-midjourney-dark.svg">
    <img alt="midjourney: Checks prompts offline, numbers the results, downloads only your picks." src="assets/card-midjourney-light.svg" width="410">
  </picture></a>
  <a href="lab/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-lab-dark.svg">
    <img alt="lab: LoRA training, datasets, speed tests and the method behind them." src="assets/card-lab-light.svg" width="410">
  </picture></a>
  <a href="docs/INDEX.md"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-manual-dark.svg">
    <img alt="field manual: Fourteen chapters on running image models with agents." src="assets/card-manual-light.svg" width="410">
  </picture></a>
</p>

The skills in comfyui, prompt-qa, hardware and midjourney work with any agent; lab assumes a strong one. midjourney needs Bun and your signed-in browser, so you install it by [its own guide](midjourney/).

## Tools

Each one also runs on its own.

- [cwc](lab/cwc/) turns a ComfyUI API graph into a laid-out canvas that exports the same prompt.
- [workbench](comfyui/workbench/) is one ComfyUI canvas with blocks for 18 model architectures.
- [canvas-turbo](comfyui/canvas-turbo/) keeps graphs of 200 to 500 nodes responsive in the browser.
- [visual-2afc-eye](prompt-qa/visual-2afc-eye/) ranks pictures by blind side-by-side comparison.
- [artfetch](lab/artfetch/) finds illustrations across 13 sources and freezes a training set.
- [gpt-curator](lab/gpt-curator/) screens an image dataset with a vision model.
- [rdbg](lab/rdbg/) runs PowerShell on a Windows GPU host over ssh, with real exit codes.

Two ComfyUI node packs have their own repositories: [comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft), a Midjourney-style draft mode for Anima, and [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel), faster MOSS-Image sampling.

## Field manual

The method behind the modules, in fourteen chapters. The agent plans, keeps the budget and remembers; ComfyUI and the cloud services only render; you decide what looks good. Start with [Philosophy](docs/en/00-philosophy.md), then follow your setup:

- One local GPU: [Render discipline](docs/en/06-render-discipline.md), [Debugging](docs/en/05-debugging.md), [Model bring-up](docs/en/04-model-bringup.md), [Performance](docs/en/07-performance.md)
- Cloud services only: [Providers](docs/en/09-providers.md), [Prompting and review](docs/en/10-prompting-and-review.md), [Inventory](docs/en/08-inventory.md)
- Several machines and agents: [Architecture](docs/en/01-architecture.md), [Environment](docs/en/02-environment.md), [Dispatch](docs/en/03-dispatch.md), [Continuity](docs/en/12-continuity.md)

The [index](docs/INDEX.md) lists every chapter, skill, tool and template.

## Starter pack

Two MOSS-Image canvases that need no custom nodes, a sweep script and a skill, in [one zip](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip) (568 KB, ComfyUI 0.42 or newer, [release notes](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)).

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py --url http://127.0.0.1:8188 probe
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

The LoRAs they use are on [Civitai](https://civitai.com/user/lepetitprince716355). Minimal SDXL workflows are in [`workflows/`](workflows/).

## Contributing and license

Contributions are welcome; [CONTRIBUTING](.github/CONTRIBUTING.md) has the setup. Every commit and pull request is scanned for private data and secrets, see [PRIVACY](PRIVACY.md). Report security problems as [SECURITY](.github/SECURITY.md) describes.

[Apache-2.0](LICENSE), with two exceptions: [visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) is MIT, and [rdbg](lab/rdbg/) is [Apache-2.0](lab/rdbg/LICENSE-APACHE) or [MIT](lab/rdbg/LICENSE-MIT), as you choose. Files that cwc makes from a workflow belong to [that workflow's owner](lab/cwc/LICENSE-OUTPUTS.md).
