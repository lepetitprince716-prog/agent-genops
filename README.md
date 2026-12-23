<p align="right"><sub><b>English</b> · <a href="README.zh-CN.md">简体中文</a></sub></p>

# Underlight Sketchiii

A desk for making pictures on your own computer, with ComfyUI. You bring the idea. The AI you already use brings imagination and finds the words for the image model. Your graphics card draws. The desk has no assistant of its own: bring the one you like.

This repository has two doors. **To make pictures, read on.** If you run image models with coding agents, perhaps on servers or several machines, go to the [toolbox and the field manual](#for-people-who-run-image-models-with-agents).

## Start

1. [Download this repository as a zip](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip) and extract all of it.
2. Open the folder `underlight\setup\windows` and double-click `Install.bat`; Windows may show it as just "Install". It asks first, because it does not know the file.
3. Choose a new folder, or the ComfyUI you already have (0.46 or newer). The desk then opens in your browser and offers a model that fits your card.

Or leave it to an AI that can run commands on your computer. Give it this sentence:

> Set up Underlight Sketchiii on this computer. Follow https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

It asks you where to put things, and again before each model it downloads.

Do you want only one piece, such as the titles or the doctor, in the ComfyUI you have? [Take it alone](underlight/README.md#one-piece-alone).

## What you need

- 64-bit Windows 10 or 11.
- An NVIDIA card from the GTX 16 or RTX 20 series or newer, with 8 GB of its own memory.
- 16 GB of main memory. Some models want 24 or 32.
- 15 GB free for ComfyUI while it is set up; it keeps 4.6. The smallest set to start with, Anima Turbo, is another 5.6 GB, and MOSS-Image is 13.

Everything was measured on an RTX 5080, where a picture takes about 2 seconds with Anima Turbo, 3 with MOSS-Image Turbo and 5 with Krea 2 Turbo. Smaller cards were only imitated there, by holding memory back. Macs, AMD cards and Linux have not been tried.

## What you can do today

- Say what you want to see and get a finished picture. Each new try stays on the same sheet, with its words and settings.
- Circle one place and say what should be there. Only the thing you circled changes; the rest of the picture stays as it was.
- Hold a lamp over a picture. Light and shade change; lines and colours stay.
- Put a title, a time and a place on it. The desk proposes three posters, set in real fonts, so no letter comes out wrong.
- Find your models, styles and old pictures in drawers, and see whether a style fits before you put it on.
- Open a picture as a ComfyUI graph with a tidy layout, and go on from there.
- Ask what is wrong when ComfyUI does not start or a picture fails. The doctor names the cause and repairs what it can.

Teaching a model a style from your own pictures is built, but nobody has run it to the end yet. The desk speaks English, 简体中文, 繁體中文, 日本語 and 한국어.

The desk can connect Claude, Codex, Cursor, Gemini CLI, Trae and others for you. For Cherry Studio and other programs it writes the lines that you paste there. With an AI on a website, copy the note the desk writes and paste its answer back. You can also write the words yourself.

## What leaves your computer

Drawing happens on your computer, and pictures stay there. What you write to your AI goes to the company behind it, and so does every picture it looks at. The desk itself goes online to download what you agreed to, and to look up node packs. The NovelAI add-on is the exception: it is off until you switch it on, and then it sends your words to NovelAI, which draws the picture and charges for it.

## What it costs

The desk and ComfyUI are free, and so is every picture drawn on your computer. Your AI costs what it costs you now. Each model has terms of its own, and some do not allow every commercial use; the desk shows them before the download.

## Getting rid of it

Open `Install.bat` again: it shows where Underlight is, and "Take it out" is right below. Or ask your AI to. Underlight's one folder is moved aside and its entries leave your AI programs. Pictures and models stay. If ComfyUI came with Underlight, its folder is the one you chose at the start.

How it is built: [underlight/](underlight/).

## For people who run image models with agents

A toolbox for a coding agent that looks after ComfyUI, on this computer or on a server, and a field manual with the method behind it. The scripts do the checking and print the complete next command, so low-cost models can follow along.

### Install the toolbox

You need Git and Python 3.10 or newer. In Claude Code, type these two lines, one after the other:

```
/plugin marketplace add lepetitprince716-prog/agent-genops
```

```
/plugin install agent-genops@agent-genops
```

The same marketplace has `underlight-sketchiii`, the skills of the desk above, and `genops-comfyui`, the ComfyUI skill alone.

For Codex, Cursor, Grok Build or pi, run this in a terminal:

```bash
git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
mkdir -p ~/.agents/skills
ln -s ~/agent-genops/{comfyui,prompt-qa,hardware,lab}/skills/* ~/.agents/skills/
```

Restart the agent and give it a job: "This workflow throws an error, have a look." It runs the checks itself, and asks before it installs, downloads, renders a batch or changes your files.

<details>
<summary>Other agents, updates and your own setup</summary>

<br>

- Any other agent: put the same skill folders where it loads skills from, side by side.
- Claude Code with DeepSeek as its model: see [DeepSeek's guide](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code).
- Update a clone: run `git pull` in `~/agent-genops`.
- The agent-genops skill reads `~/.config/agent-genops/LOCAL.md` to learn your machines. Start from [`templates/LOCAL.example.md`](templates/LOCAL.example.md).
- [`templates/agents/`](templates/agents/) holds subagent definitions, with model sizes for other platforms.

</details>

### Modules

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

### Tools

Each one also runs on its own.

- [cwc](underlight/canvas/cwc/) turns a ComfyUI API graph into a laid-out canvas that exports the same prompt.
- [visual-2afc-eye](prompt-qa/visual-2afc-eye/) ranks pictures by blind side-by-side comparison.
- [artfetch](lab/artfetch/) finds illustrations across 13 sources and freezes a training set.
- [gpt-curator](lab/gpt-curator/) screens an image dataset with a vision model.
- [rdbg](lab/rdbg/) runs PowerShell on a Windows GPU host over ssh, with real exit codes.

Two ComfyUI node packs have their own repositories: [comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft), a Midjourney-style draft mode for Anima, and [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel), faster MOSS-Image sampling.

### Field manual

The method behind the modules, in fourteen chapters. The agent plans, keeps the budget and remembers; ComfyUI and the cloud services only render; you decide what looks good. Start with [Philosophy](docs/en/00-philosophy.md), then follow your setup:

- One local GPU: [Render discipline](docs/en/06-render-discipline.md), [Debugging](docs/en/05-debugging.md), [Model bring-up](docs/en/04-model-bringup.md), [Performance](docs/en/07-performance.md)
- Cloud services only: [Providers](docs/en/09-providers.md), [Prompting and review](docs/en/10-prompting-and-review.md), [Inventory](docs/en/08-inventory.md)
- Several machines and agents: [Architecture](docs/en/01-architecture.md), [Environment](docs/en/02-environment.md), [Dispatch](docs/en/03-dispatch.md), [Continuity](docs/en/12-continuity.md)

The [index](docs/INDEX.md) lists every chapter, skill, tool and template.

### Starter pack

Two MOSS-Image canvases that need no custom nodes, a sweep script and a skill, in [one zip](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip) (568 KB, ComfyUI 0.42 or newer, [release notes](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)).

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py --url http://127.0.0.1:8188 probe
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

The LoRAs they use are on [Civitai](https://civitai.com/user/lepetitprince716355). Minimal SDXL workflows are in [`workflows/`](workflows/).

## Contributing and license

Contributions are welcome; [CONTRIBUTING](.github/CONTRIBUTING.md) has the setup. Every commit and pull request is scanned for private data and secrets, see [PRIVACY](PRIVACY.md). Report security problems as [SECURITY](.github/SECURITY.md) describes.

[Apache-2.0](LICENSE), with two exceptions: [visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) is MIT, and [rdbg](lab/rdbg/) is [Apache-2.0](lab/rdbg/LICENSE-APACHE) or [MIT](lab/rdbg/LICENSE-MIT), as you choose. Files that cwc makes from a workflow belong to [that workflow's owner](underlight/canvas/cwc/LICENSE-OUTPUTS.md).
