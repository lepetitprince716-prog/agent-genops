[English](README.md) | 中文

# 选模型

一个 agent skill，回答「我这张显卡该下哪个模型」。它按二次元、通用、改图三种用途，各挑出一套装得进你显存和
内存的模型，列出每个文件该放的 ComfyUI 文件夹、大小、下载页和使用条款。

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="../assets/ask-hardware-zh-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="../assets/ask-hardware-zh-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="../assets/ask-hardware-zh-dark.svg">
    <img alt="你说：我显卡 8G、内存 16G，想画二次元，下哪个模型好？脚本检查：OK anime: Anima Turbo (4.2 GB in the diffusion model, 5.6 GB to download)。models/diffusion_models/anima-turbo-v1.2b.safetensors 4.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/diffusion_models/anima-turbo-v1.2b.safetensors。models/text_encoders/qwen_3_06b_base.safetensors 1.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/text_encoders/qwen_3_06b_base.safetensors。models/vae/qwen_image_vae.safetensors 0.3 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/vae/qwen_image_vae.safetensors。terms: https://huggingface.co/circlestone-labs/Anima/blob/main/LICENSE.md。also fits: Anima Aesthetic, Illustrious XL 2.0。agent 照做：NEXT: show the user these picks; download only the build the user chooses, each file from its page into the ComfyUI models subfolder printed beside it" src="../assets/ask-hardware-zh-light.svg" width="830">
  </picture>
</p>

图里这次选型用的命令：

```bash
python3 skills/model-picker/scripts/pick.py --vram 8 --ram 16 --want anime
```

不带参数时，它先问正在运行的 ComfyUI；没有的话就读它所在的这台电脑：NVIDIA 显卡用 `nvidia-smi` 读型号和
显存，Apple 芯片的 Mac 读内存大小，只输出这几个数。`--mac 24` 用来描述一台 Mac，`--url` 读另一台电脑上的
ComfyUI。

装了 [Underlight 画桌](../underlight/)就用不着它：画桌读的是同一份清单，自己会推荐模型，你点头后替你下载。
这个脚本留给没有画桌的 ComfyUI、服务器、另一台电脑和 Mac。

## 安装

需要 Python 3.10 或更新版本、以 `comfyui` 为名放在旁边的 [comfyui skill](../comfyui/skills/comfyui/)，还有模型
清单。用插件或从克隆下来的仓库做链接，三样都现成。

| 你用的是 | 这样装 |
|---|---|
| Claude Code | 装工具箱插件，见[安装工具箱](../README.zh-CN.md#安装工具箱) |
| 其他从文件夹加载 skill 的 agent | 照那里的写法从克隆下来的仓库做链接。想复制的话，把 `skills/model-picker/` 和 `../comfyui/skills/comfyui/` 并排放好，再把 [`models.json`](../underlight/models/models.json) 放进 `model-picker/data/` |
| pi | 在仓库根目录运行：`pi --skill hardware/skills/model-picker --skill comfyui/skills/comfyui` |

## 它推荐什么

| 用途 | 来自模型清单，按清单顺序 | 没试过，给更大或更小的卡 |
|---|---|---|
| anime | Anima Turbo、Anima Aesthetic、Illustrious XL 2.0 | |
| general | MOSS-Image、Krea 2 Turbo；条款特殊的有 Qwen-Image 2.1 Turbo、Ideogram 4.6 | Qwen-Image 2512 (fp8)、Stable Diffusion 1.5 |
| edit | MOSS-Image Edit；条款特殊的有 Qwen-Image 2.1 Turbo、Ideogram 4.6 | Qwen-Image-Edit 2511 (fp8) |

名字、文件、大小、配置要求和条款都写在[模型清单](../underlight/models/README.md)里，要加要改都去那里。
[`data/picks.json`](skills/model-picker/data/picks.json) 只写哪种用途用哪些家族，以及没试过的那几套。

## 怎么判断装不装得下

清单里的模型，显卡和内存够得上清单写的要求就算装得下。没试过的，按估算来：扩散模型加 1.5 GB 放得进显存，所有
文件加 4 GB 放得进内存。不知道内存多大时跳过这项，输出里会写明。排在最前、装得下的那套就是推荐；还能给别的程序
留出内存的，排在刚刚够用的前面。

清单是照 NVIDIA 显卡定的，所以在 Apple 芯片的 Mac 上每一套都标成没试过，按估算判断，内存的三分之二算显存。
Metal 跑不了 fp8，这类文件在 Mac 上不会推荐。

## 局限

这些数按模型原生尺寸出图来算。图更大、批量出图、挂 LoRA 或 ControlNet 都要更多显存。没有 ComfyUI 时只能自动读
NVIDIA 显卡和 Apple 芯片，其他显卡请用 `--vram` 告诉它。

## 测试

```bash
cd hardware
python3 -m unittest discover -s tests
```
