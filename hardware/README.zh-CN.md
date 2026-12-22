[English](README.md) | 中文

# 选模型

一个 agent skill，回答「我这张显卡该下哪个模型」。它按二次元、通用、改图三种用途，各挑出一套装得进你显存和
内存的模型，列出每个文件该放的 ComfyUI 文件夹、大小和下载页。

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="../assets/ask-hardware-zh-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="../assets/ask-hardware-zh-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="../assets/ask-hardware-zh-dark.svg">
    <img alt="你说：我显卡 8G、内存 16G，想画二次元，下哪个模型好？脚本检查：OK anime: Anima Aesthetic 1.1 (4.2 GB on the GPU, 5.6 GB to download); the official aesthetic version of Anima; tags with spaces or sentences, no quality tags。models/diffusion_models/anima-aesthetic-v1.1.safetensors 4.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/diffusion_models/anima-aesthetic-v1.1.safetensors。models/text_encoders/qwen_3_06b_base.safetensors 1.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/text_encoders/qwen_3_06b_base.safetensors。models/vae/qwen_image_vae.safetensors 0.3 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/vae/qwen_image_vae.safetensors。also fits: WAI-Illustrious v17, Illustrious XL 2.0。agent 照做：NEXT: show the user these picks; download only the build the user chooses, each file from its page into the ComfyUI models subfolder printed beside it" src="../assets/ask-hardware-zh-light.svg" width="830">
  </picture>
</p>

图里这次选型用的命令：

```bash
python3 skills/model-picker/scripts/pick.py --vram 8 --ram 16 --want anime
```

不带参数时，它先问正在运行的 ComfyUI；没有的话就读它所在的这台电脑：NVIDIA 显卡用 `nvidia-smi` 读型号和
显存，Apple 芯片的 Mac 读内存大小，只输出这几个数。`--mac 24` 用来描述一台 Mac，`--url` 读另一台电脑上的
ComfyUI。

## 安装

需要 Python 3.10 或更新版本，并且要把 [comfyui skill](../comfyui/skills/comfyui/) 以 `comfyui` 为文件夹名放在它旁边：它读那个 skill 的模型文件表和预设。

| 你用的是 | 这样装 |
|---|---|
| Claude Code（模型换成 DeepSeek 也一样），或其他从文件夹加载 skill 的 agent | 把 `skills/model-picker/` 和 `../comfyui/skills/comfyui/` 并排复制进 agent 的 skills 文件夹，比如项目里的 `.claude/skills/` |
| pi | 在仓库根目录运行：`pi --skill hardware/skills/model-picker --skill comfyui/skills/comfyui` |

## 它推荐什么

| 用途 | 按尝试顺序排列 |
|---|---|
| anime | Anima Aesthetic 1.1、WAI-Illustrious v17、Illustrious XL 2.0 |
| general | Qwen-Image 2512 (fp8)、Krea 2 Turbo (fp8)、Z-Image Turbo (int8)、MOSS-Image SFT (int8)、Z-Image Turbo (GGUF Q4)、Stable Diffusion 1.5 |
| edit | Qwen-Image-Edit 2511 (fp8)、FLUX.1 Kontext dev (fp8)、FLUX.1 Kontext dev (GGUF Q4) |

顺序是我们自己定的：显卡装得下时我们会先试的那套排在前面。文件大小和下载页来自 comfyui skill 的
[`files.json`](../comfyui/skills/comfyui/data/files.json)（Hugging Face 文件列表），WAI-Illustrious 的来自它的
Civitai 页面。两个 GGUF 文件是 Hugging Face 上的社区转换版，其余文件都来自模型自己的仓库或 Comfy-Org。清单在
[`data/picks.json`](skills/model-picker/data/picks.json)。

## 怎么判断装不装得下

扩散模型本身加 1.5 GB 运算空间放得进显存，并且所有文件加 4 GB 放得进系统内存，就算装得下。单文件 checkpoint
只按其中的 UNet 算扩散模型。不知道内存多大时跳过内存检查，输出里会写明。排在最前面、装得下的那套就是推荐。
Apple 芯片的 Mac 系统和 GPU 共用一块内存：三分之二算显存，全部算系统内存。

## 局限

这条规则按模型原生尺寸出图来估。图更大、批量出图、挂 LoRA 或 ControlNet 都要更多显存；稍大一点的模型 ComfyUI
也能把一部分挪到内存里跑，只是更慢。GGUF 那几套要装 ComfyUI-GGUF 自定义节点包。没有 ComfyUI 时只能自动读
NVIDIA 显卡和 Apple 芯片，其他显卡请用 `--vram` 告诉它。

## 测试

```bash
cd hardware
python3 -m unittest discover -s tests
```
