[English](README.md) | 中文

# ComfyUI 助手

一个命令行工具，也是一个 agent skill，管 ComfyUI 日常的那些事：服务起没起来、这个工作流能不能跑、为什么报错、参数从哪里起步、先出一张再批量。每次输出都以 `NEXT:` 行结尾，命令写全，小模型照着原样执行就行。

```text
$ python3 comfy.py --url http://127.0.0.1:8188 doctor --workflow illustrious.json
== comfy.py doctor
OK   ComfyUI 0.45.0 at http://127.0.0.1:8188
     python 3.12.4, pytorch 2.9.0+cu128, os posix
     system RAM 32.0 GB total, 20.0 GB free
     launch flags: --lowvram
     device cuda:0 NVIDIA GeForce RTX 4060 Ti (cuda): VRAM 16.0 GB total, 15.0 GB free
     which models fit 16 GB: python3 ~/.agents/skills/model-picker/scripts/pick.py --vram 16 --ram 32
OK   queue idle
OK   17 node types loaded
     models visible: 2 checkpoints, 1 diffusion models, 0 VAEs, 0 text encoders, 1 LoRAs
OK   every node type in the workflow is installed
FAIL node #1 CheckpointLoaderSimple.ckpt_name = 'Illustrious-XL-v2.0.safetensors' is not available
NEXT: download Illustrious-XL-v2.0.safetensors (illustrious-xl-v2, 6.9 GB) from https://huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0/blob/main/Illustrious-XL-v2.0.safetensors into ComfyUI/models/checkpoints/, then press R in the ComfyUI page
```

## 安装

只要 Python 3.10 或更新的版本，不装任何依赖。

| 你用的是 | 这样装 |
|---|---|
| Claude Code（模型换成 DeepSeek 也一样，设置见 [DeepSeek 的接入说明](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code)） | `/plugin marketplace add lepetitprince716-prog/agent-genops`，再 `/plugin install genops-comfyui@agent-genops` |
| 从文件夹加载 skill 的 agent | 把 `skills/comfyui/` 复制到它的 skill 目录，比如项目里的 `.agents/skills/comfyui/` |
| pi | `pi --skill path/to/comfyui/skills/comfyui` |
| 不用 agent | `python3 skills/comfyui/scripts/comfy.py doctor` |

## 命令

| 命令 | 做什么 |
|---|---|
| `doctor` | 查服务、显卡、内存、队列、模型和节点；`--workflow F` 拿工作流对照服务器检查；`--comfy-dir D` 不开服务也能查安装目录（模型放错文件夹、没下完的文件、导入失败的节点包） |
| `run F` | 按角色改工作流再出图：`--prompt --negative --seed --steps --cfg --size --sampler --scheduler --denoise --batch`，或 `--set NODE.INPUT=VALUE`；图会下载到本地；3 张以上先出 1 张，估算整批超过 `--max-minutes` 就停 |
| `sweep F --vary cfg=4,5,6` | 固定种子扫一组参数，出一张对比图 |
| `fix IMAGE.png --at X,Y` | 以成图上某一点为中心裁一个方块（`--at 0.5,0.5` 是正中；`--where bottom-left` 则取九宫格里的一整块），用成图自带的工作流、按模型家族的原生尺寸重画，羽化边缘贴回去，存成新文件（只用自带节点） |
| `explain` | 给报错文本、失败的任务（`--prompt-id`）或控制台日志（`--log`）找已知原因和按顺序的修法 |
| `preset` | 各模型家族的起步参数；`--guess` 按模型文件名认家族 |
| `models`、`nodes`、`inspect` | 服务器能加载的模型文件；工作流需要的节点包；工作流里管提示词、种子、尺寸的是哪几个节点 |
| `queue`、`cancel`、`free` | 队列数量；停掉当前任务（加 `--all` 连排队的一起清）；卸载模型 |

`F` 是 API 格式的工作流（ComfyUI 里 Comfy 菜单、File、Export (API)），或者 ComfyUI 存下来的 PNG。服务器地址用 `--url` 指定，没给就读 `COMFY_URL`，再没有就是 `http://127.0.0.1:8188`；那里没回应时，`doctor` 会顺便看看 8189、8190 和 8000（桌面版可能把服务放在这几个端口），找到就打印带地址的命令。退出码：0 正常，1 查出问题，2 用法不对，3 连不上或者服务器正忙。加 `--json` 输出同样内容的 JSON。

## 它知道什么

| 文件 | 内容 | 出处 |
|---|---|---|
| [`data/errors.json`](skills/comfyui/data/errors.json) | 93 种报错和症状，每条有原因、确认方法和按顺序的修法 | ComfyUI 源码、文档和 issue，PyTorch 与驱动文档；每条都列了来源 |
| [`data/presets.json`](skills/comfyui/data/presets.json) | 71 个模型家族的步数、CFG、采样器、调度器、尺寸和注意事项，从 SD 1.5 到 Flux、Qwen-Image、Z-Image、HiDream、Wan 2.2 | 官方工作流模板和模型卡，每条标明 official、measured 或 community |
| [`data/files.json`](skills/comfyui/data/files.json) | 365 个模型文件的下载页、该放的文件夹和大小 | Hugging Face 文件列表 |
| [`references/lessons.md`](skills/comfyui/references/lessons.md) | 我们自己在参数、LoRA、修图和服务器上踩过的坑，每条附上能查出它的办法 | 我们自己的出图记录 |
| [`references/first-image.md`](skills/comfyui/references/first-image.md) | 从没装 ComfyUI 到出第一张图，一步一步走，写明哪几步要用户自己动手 | ComfyUI 关于桌面版和工作流模板的文档 |
| [`references/models.md`](skills/comfyui/references/models.md) | 模型文件该下哪个、下完怎么核对，以及 LoRA 怎么用 | ComfyUI 文档和我们自己的出图记录 |
| [`references/remote.md`](skills/comfyui/references/remote.md) | ComfyUI 和 agent 不在同一台电脑时多走的一步：`--listen`、`--url`，以及哪些地方不一样 | ComfyUI 文档和我们自己的用法 |

参数只是起点，图好不好由看图的人定。工具只报机器查得出的问题（文件缺失、整张图一个颜色、对比图上的模糊），不替人判断画面好坏。

## 局限

- 它通过 HTTP API 操作 ComfyUI，不会替你安装 ComfyUI、下载模型或安装节点包，只告诉你该做什么、放哪里。
- 从画布保存的工作流（带 `nodes` 和 `links` 的那种）要先导出成 API 格式。
- `fix` 要求最后一个采样器带 denoise 设置（KSampler，或调度器带 denoise 的自定义采样器）。ControlNet、参考图这类由另一张图控制的输入，不会跟着重画区域一起裁切。
- 报错规则按 ComfyUI 0.45 收集、对 0.48 核对过，很老的版本报错文字可能对不上。

## 测试

```bash
cd comfyui && python3 -m unittest discover -s tests
```

测试跑在一个小的假服务器上，不需要显卡，也不需要装 ComfyUI。
