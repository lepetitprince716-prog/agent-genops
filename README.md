<p align="right"><sub><b>English</b> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></sub></p>

<img src="assets/underlight/front-en.jpg" width="100%" alt="A fox-eared girl sits by dark water on a ball of red wool as big as a boulder and eats noodles. Above her hangs a lit sheet, seen from below: a picture of a family darning a sock as big as a hill, and the settings that drew it. A yellow slip falls towards her: Now the other one.">

# Underlight Sketchiii

**ComfyUI beside the AI you already use.**

You say one line. Your AI imagines the rest and writes it down in the English that image models read. Your graphics card draws it. When the picture is nearly right, you reach in yourself: turn a ruler, move a lamp, draw a circle around the one thing that is wrong.

It has no assistant of its own. You bring the one you like, and the picture lies beside you while you talk.

<!-- FILM: put the address here -->
<a href="assets/underlight/film-en.webp"><img src="assets/underlight/film-en.webp" width="100%" alt="Play the film: one picture from the first sentence to the printed poster, in three to four minutes."></a>

<img src="assets/underlight/beside-en.webp" width="100%" alt="A chat with an AI on the left. On the right, the page with the picture it asked for, the words it wrote for the model, and the controls.">

## What is on the table

<p>
  <img src="assets/underlight/envelope-draw-en.webp" width="820" alt="Draw. One yellow line, A family darning a sock as big as a hill, and the picture drawn from it.">
  <img src="assets/underlight/envelope-lines-en.webp" width="410" alt="Lines. The painted sock, and the same picture as a black line drawing.">
  <img src="assets/underlight/envelope-colour-en.webp" width="410" alt="Colour. The line drawing, and the same drawing with an even colour in each part.">
  <img src="assets/underlight/envelope-change-en.webp" width="410" alt="Change. A yellow ring round one place in the picture, and the picture with only that thing changed.">
  <img src="assets/underlight/envelope-motion-en.webp" width="410" alt="Motion. The still picture, and the same picture with wind in it.">
  <img src="assets/underlight/envelope-3d-en.webp" width="410" alt="3D. The sock in the picture, and the sock as a solid model, turned to the side.">
  <img src="assets/underlight/envelope-use-en.webp" width="410" alt="Use it. The picture, and the poster made from it with a title and a date.">
</p>

- **Draw.** Write a line, get the picture. Or see 32 small ones first and keep one.
- **Lines.** A photo, a sketch or a painting becomes a black line drawing.
- **Colour.** One even colour for each part. Touch a part to change it.
- **Change.** Circle a spot and say what should be there; the rest of the picture stays as it was. Of 51 different wishes, 36 came out right at the first try. Hands, and the view through a window, are what it cannot do.
- **Motion.** Rain, wind, hair, light: the picture lives for a few seconds.
- **3D.** A thing from the picture becomes a model you can turn or print. Its back is a guess.
- **Use it.** Add a title in real type, enlarge the picture, or get the right file for a print shop.

## Start

1. [Download the zip](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip) and extract all of it.
2. Open `underlight\setup\windows` and double-click `Install.bat`. Windows may ask first, because it does not know the file.
3. Choose a new folder, or the ComfyUI you have (0.46 or newer; in 0.46 itself the nodes have no rulers).

With a new folder, the desk, which is Underlight's page, then opens in your browser. In your own ComfyUI, restart it and go to `http://127.0.0.1:8188/underlight/`. The desk looks at your graphics card, offers one model that fits, says how large it is, and waits for you.

Or give this to an AI that can run commands on your computer:

> Set up Underlight Sketchiii on this computer. Follow https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**How long it takes.** Nearly all of it is downloading: 2.1 GB for ComfyUI and 5.6 GB for the smallest model. That is about a quarter of an hour at 10 MB/s and about an hour at 2 MB/s, and some five minutes for everything else. You can close the installer and go on later from where it was.

**Which AI.** Press "Connect my AI" for Claude, Codex, Cursor, Gemini CLI, Trae and others. For any other program that takes MCP servers, the desk writes the lines to paste. With an AI on a website, copy your idea to it and paste its answer back. You can also do without an AI and write to the image model yourself.

The desk speaks English, 简体中文, 繁體中文, 日本語 and 한국어.

## What you need

- Windows 11, 64-bit.
- An NVIDIA card of the RTX 20 series or newer, with 8 GB of its own memory or more. 3D has only been tried with 16.
- 16 GB of main memory. Some models want 24 or 32.
- 15 GB free while ComfyUI is being set up. It keeps 4.6 GB. Models come on top: Anima Turbo 5.6 GB, MOSS-Image Turbo 13, Krea 2 Turbo 18.6, and Wan 2.2 for clips 38 or more.

On an RTX 5080, from the second picture on, one takes about 2 seconds with Anima Turbo, 3 with MOSS-Image Turbo 1.1 and 5 with Krea 2 Turbo. Changing a spot takes about 4. Three clips of three seconds took 2 minutes 40 together.

All of this was tried on Windows 11 with that one card. New picture and Change a spot also ran with its memory held down to 8 GB; a real 8 GB card has not been tried. Neither have Windows 10, AMD cards, Macs, Linux, the ComfyUI desktop app and Stability Matrix.

<p>
  <img src="assets/underlight/lion.webp" width="270" alt="A lion in a barber's chair has its mane blown dry.">
  <img src="assets/underlight/hen.webp" width="270" alt="A hen in a barn by lantern light. Its shadow is a tyrannosaur, and a fox is leaving.">
  <img src="assets/underlight/snowman.webp" width="270" alt="A snowman shelters a candle from the rain with its hands and is melting.">
</p>

All three were drawn on the RTX 5080, with MOSS-Image and styles the desk offers.

## Five things you will notice

**Yellow is yours.** Turn a number and it becomes yellow. Your AI sees that and has to ask before it changes it. "Give CFG back to the AI" lets go again.

**One number, three places.** Turn CFG on the page, ask for it in the chat, or type it into the node in ComfyUI. All three show the same number.

**Behind the page lies the workflow that draws.** "See the nodes" opens it in ComfyUI. Draw from there, and the same job is sent.

<img src="assets/underlight/number-en.webp" width="100%" alt="CFG 2.3 three times: in yellow on the page, in the AI's answer in the chat, and in the node in ComfyUI.">

**When it stops, there is a sentence and a button.** "The graphics card’s memory was full while the model was loading. It helps to close other programs that use the graphics card." Below it: "Free the graphics memory and draw again".

<img src="assets/underlight/stopped-en.webp" width="820" alt="A message on the page says that the graphics card's memory was full. Below it is a button: Free the graphics memory and draw again.">

**It asks before it loads a model.** You see the size first. A model that another ComfyUI on this computer already has is not downloaded again; from another drive it is copied.

## What leaves your computer

Pictures are drawn on your computer and stay there. What you write to your AI goes to the company behind it, as it does now, and so does every picture it looks at. The desk itself goes online to download what you agreed to and to look up node packs.

NovelAI is an extra, and off until you switch it on. Then your words go to NovelAI, which draws the picture and charges you for it. The Midjourney extra sends nothing: you copy the words over yourself.

## What it costs

The desk and ComfyUI are free, and so is every picture your card draws. Your AI costs what it costs you now.

The models belong to their makers, and each has its own terms. With most you may sell the pictures, with some only below a certain income, and a few are for trying out only. The desk says which, in one sentence, under "Models".

## Getting rid of it

Open `Install.bat` again and press "Take it out", or ask your AI to do it. The desk's one folder is moved aside, and its entries leave the settings of your AI programs. Pictures and models stay. If ComfyUI came with the desk, it stays too, in the folder you chose, until you delete that.

## Take one piece

<img src="assets/underlight/rain.webp" width="100%" alt="The fox-eared girl hangs the letters R, A, I, N out to dry on a line across a street.">

You have a ComfyUI of your own and want only one thing from here? Unpack the zip, open a terminal in its `underlight` folder, and copy that one thing over. This brings the titles:

```
python cli.py take poster --into "E:\ComfyUI_windows_portable"
```

`python` is the one that runs your ComfyUI, and the folder at the end is yours. For another piece, change `poster`:

| Piece | What you get |
|---|---|
| `poster` | A title, a time and a place on a picture, in real type |
| `circle` | Circle a spot and change it |
| `light` | A lamp to hold over a picture |
| `doctor` | What is wrong with your ComfyUI, and a repair where there is one |
| `training` | A style learnt from your own pictures |
| `cards` | New picture and See 32 first, which you can pass on as workflow files |
| `skills` | Only the pages an AI reads before it writes for an image model |

Restart ComfyUI and open `http://127.0.0.1:8188/underlight/`. A piece is about 16 MB, with the page and New picture in it; `skills` is 120 KB of text and needs no restart.

**Training uses the trainer you have.** With sd-scripts, forty drawings became an Anima style in 23 minutes on the RTX 5080. kohya_ss, musubi-tuner, ai-toolkit, OneTrainer, DiffSynth-Studio and Fizgig have only been tried for 30 to 80 steps. SimpleTuner, diffusion-pipe and ZenTrainer are connected and have not been run.

How the pieces fit together: [ARCHITECTURE](underlight/ARCHITECTURE.md).

<img src="assets/underlight/noodles.webp" width="100%" alt="The fox-eared girl sits on a barrel in a barn at night and eats noodles while yellow slips rain down on her.">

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

Fourteen chapters on the method behind the modules: the agent plans, keeps the budget and remembers, ComfyUI only renders, and you decide what looks good. Start with [Philosophy](docs/en/00-philosophy.md); the [index](docs/INDEX.md) lists every chapter, skill, tool and template.

Two MOSS-Image canvases that need no custom nodes come with a sweep script in the [starter pack](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0) (568 KB, ComfyUI 0.42 or newer). Minimal SDXL workflows are in [`workflows/`](workflows/).

## Contributing and license

Contributions are welcome; [CONTRIBUTING](.github/CONTRIBUTING.md) has the setup. Every commit and pull request is scanned for private data and secrets, see [PRIVACY](PRIVACY.md). Report security problems as [SECURITY](.github/SECURITY.md) describes.

[Apache-2.0](LICENSE), with two exceptions: [visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) is MIT, and [rdbg](lab/rdbg/) is [Apache-2.0](lab/rdbg/LICENSE-APACHE) or [MIT](lab/rdbg/LICENSE-MIT), as you choose. Files that cwc makes from a workflow belong to [that workflow's owner](underlight/canvas/cwc/LICENSE-OUTPUTS.md).
