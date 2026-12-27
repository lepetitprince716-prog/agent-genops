English | [中文](README.zh-CN.md)

# Model picker

An agent skill that answers "which model should I download for my graphics card". For anime,
general and editing pictures it names the build that fits your GPU memory and system RAM, and lists
each file with its ComfyUI folder, size and download page.

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="../assets/ask-hardware-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="../assets/ask-hardware-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="../assets/ask-hardware-dark.svg">
    <img alt="You ask: I have an 8 GB graphics card and 16 GB of RAM. Which model should I download for anime pictures? Script checks: OK anime: Anima Aesthetic 1.1 (4.2 GB on the GPU, 5.6 GB to download); the official aesthetic version of Anima; tags with spaces or sentences, no quality tags. models/diffusion_models/anima-aesthetic-v1.1.safetensors 4.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/diffusion_models/anima-aesthetic-v1.1.safetensors. models/text_encoders/qwen_3_06b_base.safetensors 1.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/text_encoders/qwen_3_06b_base.safetensors. models/vae/qwen_image_vae.safetensors 0.3 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/vae/qwen_image_vae.safetensors. also fits: WAI-Illustrious v17, Illustrious XL 2.0. Agent follows: NEXT: show the user these picks; download only the build the user chooses, each file from its page into the ComfyUI models subfolder printed beside it" src="../assets/ask-hardware-light.svg" width="830">
  </picture>
</p>

The command behind this pick:

```bash
python3 skills/model-picker/scripts/pick.py --vram 8 --ram 16 --want anime
```

With no flags it asks a running ComfyUI, or reads the computer it runs on: the card's name and
memory from `nvidia-smi` for an NVIDIA card, the memory size on a Mac with Apple silicon. It prints
only those numbers. `--mac 24` describes a Mac, and `--url` reads the ComfyUI of another computer.

## Install

The skill needs Python 3.10 or newer and the [comfyui skill](../comfyui/skills/comfyui/) beside
it, copied under the name `comfyui`: it reads that skill's model file table and presets.

| You use | Do this |
|---|---|
| Claude Code (also with DeepSeek as the model), or another agent that loads skills from a folder | copy `skills/model-picker/` and `../comfyui/skills/comfyui/` side by side into the agent's skills folder, for example `.claude/skills/` in your project |
| pi | from the repository root: `pi --skill hardware/skills/model-picker --skill comfyui/skills/comfyui` |

## What it suggests

| Use | Builds, in the order tried |
|---|---|
| anime | Anima Aesthetic 1.1, WAI-Illustrious v17, Illustrious XL 2.0 |
| general | Qwen-Image 2512 (fp8), Krea 2 Turbo (fp8), Z-Image Turbo (int8), MOSS-Image SFT (int8), Z-Image Turbo (GGUF Q4), Stable Diffusion 1.5 |
| edit | Qwen-Image-Edit 2511 (fp8), FLUX.1 Kontext dev (fp8), FLUX.1 Kontext dev (GGUF Q4) |

The order is ours: the builds we would try first on a card that holds them. Sizes and pages come
from the comfyui skill's [`files.json`](../comfyui/skills/comfyui/data/files.json) (Hugging Face
file listings), WAI-Illustrious's from its Civitai page. The two GGUF files come from community
conversions on Hugging Face; every other file is from its model's own repository or Comfy-Org. The
list lives in [`data/picks.json`](skills/model-picker/data/picks.json).

## How it decides

A build fits when its diffusion model plus 1.5 GB of working memory fits in GPU memory, and all its
files plus 4 GB fit in system RAM. For a single-file checkpoint only its UNet counts as the
diffusion model. When the RAM is unknown the RAM check is skipped, and the output says so. The first
build that fits is the pick. A Mac with Apple silicon shares one memory between the system and the
GPU: two thirds of it count as GPU memory, and all of it as system RAM.

## Limits

The rule is an estimate for pictures at the model's own size. Larger pictures, batches, LoRAs and
ControlNets need more memory, and ComfyUI can still run a slightly larger model by moving parts of
it to system RAM, more slowly. GGUF builds need the ComfyUI-GGUF custom node pack. Without ComfyUI,
only NVIDIA cards and Apple silicon are read automatically; for other GPUs give `--vram`.

## Tests

```bash
cd hardware
python3 -m unittest discover -s tests
```
