<p align="right"><sub><b>English</b> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></sub></p>

<p><img src="assets/underlight/front-en.jpg" width="100%" alt="A fox-eared girl sits by dark water on a ball of red wool as big as a boulder and eats noodles. She looks up at a lit sheet that hangs over her. It shows the desk with an AI connected: a yellow note that says A family is darning a sock as big as a hill, a button, Let Claude imagine it, and four pictures of that sock. A yellow slip falls towards her: Now the other one."></p>

# Underlight Sketchiii

**A drawing desk for the AI you already use.**

You write one line, such as "A family is darning a sock as big as a hill". Your AI imagines the rest: the moment, the light, where everybody stands. It writes that down the way the image model reads best, and much of how good a picture gets is decided in those words. Your own graphics card draws four pictures from it, and you say how different they should be. Take one and go on from there: tell the AI, or do it yourself: move a slider, move a lamp, or draw a circle around the spot.

You work at the desk, a page in your browser that stays open next to the chat: a slip of paper to write on, and below it everything you have drawn. It has no AI of its own. You connect the one you have, for example Claude, Codex or Gemini CLI, and a button on the page calls it. Underneath runs ComfyUI, a free program. The desk comes in five themes and two skins, handmade or glass, in daylight, at night or following your system. You can also mix a theme of your own, or put a picture of yours behind the desk.

<p><img src="assets/underlight/envelope-draw-en.webp" width="100%" alt="Create. One yellow line, A family is darning a sock as big as a hill, and four pictures drawn from it: close by, from further off, from inside the sock, and at night from above."></p>

Some of what the AI wrote for the first of the four:

> High on a wooden ladder stands the grandmother in a dark green coat and a white bun, tiny before the wall of wool, and pushes a steel needle as long as an oar through a round patch of dark red wool with both hands. […] It is the last hour of the afternoon in winter: a low golden sun shines from the left edge over the snow […]

<p><img src="assets/underlight/beside-en.webp" width="100%" alt="A chat with an AI on the left. On the right the desk, with the note to write on, the four pictures the AI has just drawn, and the seven kinds of work below."></p>

<!-- FILM: put the address here -->
<p><a href="assets/underlight/film-en.webp"><img src="assets/underlight/film-en.webp" width="100%" alt="Play the film: one line becomes a picture, in one minute."></a></p>

## What you can do with it

<p>
  <img src="assets/underlight/envelope-lines-en.webp" width="49%" alt="Line art. The painted sock, and the same picture as a black line drawing.">
  <img src="assets/underlight/envelope-colour-en.webp" width="49%" alt="Colour. The line drawing, and the same drawing with an even colour in each part.">
  <img src="assets/underlight/envelope-change-en.webp" width="49%" alt="Edit. A yellow ring around one place in the picture, and the picture with only that thing changed.">
  <img src="assets/underlight/envelope-motion-en.webp" width="49%" alt="Video. The still picture, and the same picture with wind in it.">
  <img src="assets/underlight/envelope-3d-en.webp" width="49%" alt="3D. The sock in the picture, and the sock as a solid model, turned to the side.">
  <img src="assets/underlight/envelope-use-en.webp" width="49%" alt="Export. The picture, and the poster made from it with a title and a time.">
</p>

- **Create.** Four pictures from one line, as alike or as different as you want them. Twenty small drafts while you are still looking, 4K when you have found it, or a wallpaper for your phone, desktop or ultrawide screen.
- **Line art.** A photo, a sketch or a painting becomes a black line drawing.
- **Colour.** Each part of a line drawing gets one flat colour. Touch a part to change it.
- **Edit.** Circle a spot and say what should be there. The rest of the picture stays as it was. We asked for 51 different changes, once each, and 42 came out right, nearly all where a colour or a face was changed or something was added or taken away. Not steady yet: hands (none of three), lettering on a sign, and an animal on empty ground, which comes out whole about half the time.
- **Video.** Rain, wind, hair or light moves for a few seconds.
- **3D.** A thing from the picture becomes a model you can turn or print. Its back, which the picture does not show, is a guess.
- **Export.** Add a title, enlarge the picture, or get the right file for a print shop.

The titles are not drawn by the image model. They are set in real typefaces, with the time and the place:

<p><img src="assets/underlight/posters-en.webp" width="100%" alt="Three posters side by side. Undertow: a girl and a dog on a boardwalk over dark water. Night Bakery: a woman with red hair laughs among sunflowers. The Lighthouse Keeper: a woman in a red coat waits for the tram in the rain."></p>

## Start

1. [Download the zip](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip) (30 MB, named after this repository, agent-genops) and extract all of it.
2. Open `underlight\setup\windows` and double-click `Install.bat`. Windows asks first, because this file is new to it: press "Run". If the window is blue, press "More info", then "Run anyway".
3. Choose a new folder, or the ComfyUI you have (0.46 or newer), and press "Install it there".

It needs no administrator rights and leaves your graphics driver alone. With a new folder, press "Open the desk" at the end. In your own ComfyUI, restart it and go to `http://127.0.0.1:8188/underlight/`. The desk looks at your graphics card, offers one model that fits, says how large it is, and waits for your yes.

You can also leave this to an AI that can run commands on your computer. Give it this line, and a small window asks you before anything is installed:

> Set up Underlight Sketchiii on this computer. Follow https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**How long it takes.** Nearly all of it is downloading: 2.1 GB for ComfyUI and 5.6 GB for the smallest model. That is about a quarter of an hour at 10 MB/s and about an hour at 2 MB/s, and some five minutes for everything else. You can close the installer and go on later from where it was.

**Which AI.** "Connect my AI" sets up Claude, Codex, Cursor, Gemini CLI, opencode, Cline, Zed, VS Code with Copilot and others. For another program with MCP settings, the desk shows the lines to copy into them. An AI you only chat with works too: open it in a browser on this computer, press "Copy for an AI" on the desk, paste that into the chat, and paste the answer back. You can also do without an AI and write the prompt yourself.

To begin, press "Connect my AI" at the top of the desk and "Connect" beside your program. Then close that program and open it again; in Claude Code a new session is enough. Write a line on the desk and press "Let Claude imagine it". The first time you send the line in the chat yourself, or paste it in if it is not there yet. You can also just tell your AI: "Draw a hen in a barn at night at my Underlight desk." The next day, open the desk with the Underlight shortcut on your desktop. If you put it into your own ComfyUI, start ComfyUI and go to the same address.

The desk speaks English, 简体中文, 繁體中文, 日本語 and 한국어.

## What you need

- Windows 11, 64-bit.
- An NVIDIA graphics card, RTX 20 series or newer, with 8 GB of graphics memory (VRAM) or more. Task Manager shows both under "Performance". 3D has only been tried with 16 GB.
- 16 GB of RAM. Some models want 24 or 32.
- 15 GB of free disk space for ComfyUI (4.6 GB once it is set up) and the smallest model, Anima Turbo (5.6 GB). Other models come on top: FLUX.2 klein 4B, which changes a picture by words, 8.4 GB, MOSS-Image Turbo 13 GB, Krea 2 Turbo 18.6 GB, and Wan 2.2 for clips 18 to 38 GB.

On an RTX 5080, from the second picture on, one takes about 2 seconds with Anima Turbo, 3 with MOSS-Image Turbo and 5 with Krea 2 Turbo. Changing a spot takes about 4. From a cold start, a 4K picture took about 18 seconds with MOSS-Image Turbo and 32 with Krea 2 Turbo. Three clips of three seconds took 2 minutes 40 together.

All of this was tried on Windows 11 with that one card. "Text to image" and "Inpaint" also ran with its memory held down to 8 GB; a real 8 GB card has not been tried. Neither have Windows 10, AMD cards, Macs, Linux, the ComfyUI desktop app and Stability Matrix.

<p>
  <img src="assets/underlight/lion.webp" width="32%" alt="A lion in a barber's chair has its mane blown dry.">
  <img src="assets/underlight/hen.webp" width="32%" alt="A hen in a barn by lantern light. Its shadow is a tyrannosaur, and a fox is leaving.">
  <img src="assets/underlight/snowman.webp" width="32%" alt="A snowman shelters a candle from the rain with its hands and is melting.">
</p>

Drawn on the RTX 5080 with MOSS-Image and styles the desk offers.

## Working with it

**A button calls your AI.** "Let Claude imagine it" wakes the chat you have open; the button carries the name of the AI you connected. It writes the words and draws. "Let Claude tune", in the settings, looks at the picture, moves two or three sliders and says why. Claude Code and Codex answer by themselves once a chat has used the desk; this was tried with Claude Code 2.1.263 and Codex 0.180.0 on Windows. For other programs the page puts one line into the chat, and you send it. Without an AI at hand it copies the whole request, for any chat.

**A number you set goes all the way.** CFG, for example, is how strictly the picture follows your words. Set it on the page and draw: your AI reads the same number, and the node in ComfyUI has it too. For a picture that is there already, change it in the chat or in the node, and the other follows.

<p><img src="assets/underlight/number-en.webp" width="100%" alt="CFG 2.3 three times: set by hand in the settings of the page, in the AI's answer in the chat, and in the node in ComfyUI."></p>

**What you set yourself turns yellow.** Your AI sees that and has to ask before it changes it. Press the name of the setting to put it back.

**The ComfyUI workflow is there too.** Every picture in ComfyUI's output folder carries it: drag the picture into ComfyUI. Your AI can also open it there for you. Draw from there, and the same job is sent.

**When it cannot draw, it says why.** "The graphics card's memory was full while drawing. It helps to draw smaller, and to close other programs that use the graphics card." The button below says "Draw again at 1088 × 720".

**It asks before it downloads a model.** You see the size first. A model that another ComfyUI on this computer already has is not downloaded again. On the same drive it is shared and takes no extra room; from another drive it is copied.

## What leaves your computer

Pictures are drawn on your computer and stay there. What you write to your AI goes to the company behind it, as it does now, and so does everything it reads or sees on the desk. The desk itself goes online to download what you agreed to, to look up whether extensions for ComfyUI have known problems, and once for the colour profile of a printing press, when you first save a picture for a print shop. [Every address it asks](PRIVACY.md#what-underlight-sketchiii-asks-the-network-for) is listed.

NovelAI is an extra, and off until you switch it on. Then your words go to NovelAI, which draws the picture and charges you for it. The Midjourney extra sends nothing: you copy the words over yourself.

## What it costs

The desk and ComfyUI are free, and so is every picture your card draws. Your AI costs what it costs you now.

The models belong to their makers, and each has its own terms. You may sell pictures drawn with Anima. Krea 2 allows that if your annual revenue is below one million US dollars, a few models are for trying out only, and MiniMax H3, the video model, may not be used in the United States, the European Union, the United Kingdom or South Korea, and neither may its clips. The desk says it for each one, in one sentence, under "Models".

## Uninstall

Open `Install.bat` again and press "Remove it", or ask your AI to do it. The desk's one folder in `custom_nodes` gets a new name that ends in `.disabled`, so ComfyUI no longer loads it and you can delete it. Its entries leave the settings of your AI programs. Pictures, models and a ComfyUI that came with the desk stay. If those should go too, tell your AI: "Remove all of Underlight." A small window asks you first. It copies your pictures into your Pictures folder and puts the rest into the recycle bin. Without an AI, close ComfyUI, save the pictures you want to keep, and delete the folder you chose at the start.

<p><img src="assets/underlight/rain.webp" width="100%" alt="The fox-eared girl hangs the letters R, A, I, N out to dry on a line across a street."></p>

## If you already use ComfyUI

You can take a single piece instead of the whole desk. Unpack the zip, open a terminal in its `underlight` folder, and run this with the Python of your ComfyUI. It brings the titles:

```
E:\ComfyUI_windows_portable\python_embeded\python.exe cli.py take poster --into "E:\ComfyUI_windows_portable"
```

Put your own folder in both places. For another piece, change `poster`:

| Piece | What you get |
|---|---|
| `poster` | A title, a time and a place on a picture, in real type |
| `circle` | Circle a spot and change it |
| `light` | A lamp to hold over a picture |
| `doctor` | What is wrong with your ComfyUI, and a repair where there is one |
| `training` | A style learnt from your own pictures |
| `cards` | "Text to image" and "Drafts", which you can pass on as workflow files |
| `skills` | Only the pages an AI reads before it writes for an image model |

Restart ComfyUI and open `http://127.0.0.1:8188/underlight/`. A piece is about 18 MB, with the page and "Text to image" in it; `skills` is about 150 KB of text and needs no restart.

**Training uses the trainer you have.** With sd-scripts, forty drawings became an Anima style in 23 minutes on the RTX 5080; with musubi-tuner, forty drawings were also trained to the end for Krea 2. kohya_ss, ai-toolkit, OneTrainer, DiffSynth-Studio and Fizgig have only been tried for 30 to 80 steps. SimpleTuner and diffusion-pipe are connected and have not been run. Underlight cannot start ZenTrainer, but you can bring in a style made with it.

How the pieces fit together: [ARCHITECTURE](underlight/ARCHITECTURE.md).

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

The same marketplace has `underlight-sketchiii`, the skills of the desk above, and `genops-comfyui`, the ComfyUI skill alone. If you connected your AI through the desk, it has the desk's skills already and needs no plugin.

For Codex, Cursor, Grok Build or pi, run this in a macOS or Linux terminal:

```bash
git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
mkdir -p ~/.agents/skills
ln -s ~/agent-genops/*/skills/{comfyui,prompt-check,image-qa,model-picker,agent-genops} ~/.agents/skills/
```

Restart the agent and give it a job: "This workflow throws an error, have a look." It runs the checks itself, and asks before it installs, downloads, renders a batch or changes your files.

<details>
<summary>Other agents, updates and your own setup</summary>

<br>

- On Windows, run this in PowerShell:

  ```powershell
  git clone https://github.com/lepetitprince716-prog/agent-genops.git "$HOME\agent-genops"
  mkdir "$HOME\.agents\skills" -Force
  foreach ($skill in 'comfyui', 'prompt-check', 'image-qa', 'model-picker', 'agent-genops') {
    New-Item -ItemType Junction -Path "$HOME\.agents\skills\$skill" -Target (Resolve-Path "$HOME\agent-genops\*\skills\$skill").Path
  }
  ```

- Another agent: link the same folders where the agent loads skills from.
- Claude Code with DeepSeek as its model: see [DeepSeek's guide](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code).
- Update a clone: run `git pull` in `~/agent-genops`.
- The agent-genops skill reads `~/.config/agent-genops/LOCAL.md` to learn your machines. Start from [`templates/LOCAL.example.md`](templates/LOCAL.example.md).
- [`templates/agents/`](templates/agents/) holds subagent definitions, with model sizes for other platforms.

</details>

### Modules

<p>
  <a href="comfyui/"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/card-comfyui-dark.svg"><img alt="comfyui: Checks the server and the workflow, explains errors, renders and repaints." src="assets/card-comfyui-light.svg" width="410"></picture></a>
  <a href="prompt-qa/"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/card-prompt-qa-dark.svg"><img alt="prompt-qa: Checks the prompt against its model. Click a flaw in the picture to repaint it." src="assets/card-prompt-qa-light.svg" width="410"></picture></a>
  <a href="hardware/"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/card-hardware-dark.svg"><img alt="hardware: Names the models that fit your graphics card, with every file to download." src="assets/card-hardware-light.svg" width="410"></picture></a>
  <a href="midjourney/"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/card-midjourney-dark.svg"><img alt="midjourney: Checks prompts offline, numbers the results, downloads only your picks." src="assets/card-midjourney-light.svg" width="410"></picture></a>
  <a href="lab/"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/card-lab-dark.svg"><img alt="lab: LoRA training, datasets, speed tests and the method behind them." src="assets/card-lab-light.svg" width="410"></picture></a>
  <a href="docs/INDEX.md"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/card-manual-dark.svg"><img alt="field manual: Fourteen chapters on running image models with agents." src="assets/card-manual-light.svg" width="410"></picture></a>
</p>

The skills in comfyui, prompt-qa, hardware and midjourney work with any agent; lab assumes a strong one. midjourney needs Bun and the browser [ego lite](https://lite.ego.app/), so you install it by [its own guide](midjourney/).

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

[Apache-2.0](LICENSE), with exceptions: [visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) is MIT, [rdbg](lab/rdbg/) is [Apache-2.0](lab/rdbg/LICENSE-APACHE) or [MIT](lab/rdbg/LICENSE-MIT), as you choose, and the typefaces and some code in Underlight have [their own licences](underlight/NOTICE). Files that cwc makes from a workflow belong to [that workflow's owner](underlight/canvas/cwc/LICENSE-OUTPUTS.md).
