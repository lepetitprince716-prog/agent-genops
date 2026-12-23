English | [中文](README.zh-CN.md)

# Model picker

An agent skill that answers "which model should I download for my graphics card". For anime,
general and editing pictures it names the build that fits your GPU memory and system RAM, and lists
each file with its ComfyUI folder, size and download page, and the terms.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="../assets/ask-hardware-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="../assets/ask-hardware-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="../assets/ask-hardware-dark.svg">
    <img alt="You ask: I have an 8 GB graphics card and 16 GB of RAM. Which model should I download for anime pictures? Script checks: OK anime: Anima Turbo (4.2 GB in the diffusion model, 5.6 GB to download). models/diffusion_models/anima-turbo-v1.2b.safetensors 4.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/diffusion_models/anima-turbo-v1.2b.safetensors. models/text_encoders/qwen_3_06b_base.safetensors 1.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/text_encoders/qwen_3_06b_base.safetensors. models/vae/qwen_image_vae.safetensors 0.3 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/vae/qwen_image_vae.safetensors. terms: https://huggingface.co/circlestone-labs/Anima/blob/main/LICENSE.md. also fits: Anima Aesthetic, Illustrious XL 2.0. Agent follows: NEXT: show the user these picks; download only the build the user chooses, each file from its page into the ComfyUI models subfolder printed beside it" src="../assets/ask-hardware-light.svg" width="830">
  </picture>
</p>

The command behind this pick:

```bash
python3 skills/model-picker/scripts/pick.py --vram 8 --ram 16 --want anime
```

With no flags it asks a running ComfyUI, or reads the computer it runs on: the card's name and
memory from `nvidia-smi` for an NVIDIA card, the memory size on a Mac with Apple silicon. It prints
only those numbers. `--mac 24` describes a Mac, and `--url` reads the ComfyUI of another computer.

With the [Underlight desk](../underlight/) you do not need it: the desk reads the same list, suggests
a model by itself and fetches the files after you say yes. This script is for a ComfyUI without the
desk, a server, another computer or a Mac.

## Install

The skill needs Python 3.10 or newer, the [comfyui skill](../comfyui/skills/comfyui/) beside it under
the name `comfyui`, and the model list. The plugin and a link into a clone bring all three.

| You use | Do this |
|---|---|
| Claude Code | the toolbox plugin, see [Install](../README.md#install-the-toolbox) |
| Another agent that loads skills from a folder | link the skill folders from a clone, as shown there. To copy instead, put `skills/model-picker/` and `../comfyui/skills/comfyui/` side by side and [`models.json`](../underlight/models/models.json) into `model-picker/data/` |
| pi | from the repository root: `pi --skill hardware/skills/model-picker --skill comfyui/skills/comfyui` |

## What it suggests

| Use | From the model list, in its order | Untried, for larger or smaller cards |
|---|---|---|
| anime | Anima Turbo, Anima Aesthetic, Illustrious XL 2.0 | |
| general | MOSS-Image, Krea 2 Turbo; with special terms Qwen-Image 2.1 Turbo, Ideogram 4.6 | Qwen-Image 2512 (fp8), Stable Diffusion 1.5 |
| edit | MOSS-Image Edit; with special terms Qwen-Image 2.1 Turbo, Ideogram 4.6 | Qwen-Image-Edit 2511 (fp8) |

The [model list](../underlight/models/README.md) holds the names, files, sizes, needs and terms. Add
or change a model there. [`data/picks.json`](skills/model-picker/data/picks.json) says only which
families belong to which use, and names the untried builds.

## How it decides

A build of the list fits when the card and the system RAM reach what the list says it needs. An
untried build fits when its diffusion model plus 1.5 GB fits in GPU memory and all its files plus 4 GB
fit in system RAM. When the RAM is unknown that check is skipped, and the output says so. The first
build that fits is the pick; one that leaves room for other programs goes before one that does not.

The list was made for NVIDIA cards. On a Mac with Apple silicon every build is therefore marked
untried and judged by the estimate, with two thirds of its memory counted as GPU memory. Builds in fp8
are left out there because Metal cannot run them.

## Limits

The numbers hold for pictures at the model's own size. Larger pictures, batches, LoRAs and ControlNets
need more memory. Without ComfyUI, only NVIDIA cards and Apple silicon are read automatically; for
other GPUs give `--vram`.

## Tests

```bash
cd hardware
python3 -m unittest discover -s tests
```
