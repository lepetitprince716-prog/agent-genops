<p align="right"><sub><a href="README.md">English</a> · <b>简体中文</b></sub></p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/wordmark-dark.svg">
    <img alt="Agent GenOps" src="assets/wordmark-light.svg" width="230" height="40">
  </picture>
</p>

Agent GenOps 把本地出图的日常活交给编程 agent。管 ComfyUI、提示词和选模型的技能（skill）都带脚本：检查由脚本来做，最后给出能照抄运行的下一步命令，DeepSeek 这类 Flash 性价比模型也跟得上。

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="assets/ask-zh-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="assets/ask-zh-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="assets/ask-zh-dark.svg">
    <img alt="你说：我的 ComfyUI 开在 http://127.0.0.1:8188，看看这个工作流能不能跑。脚本检查：OK every node type in the workflow is installed。FAIL node #1 CheckpointLoaderSimple.ckpt_name = 'Illustrious-XL-v2.0.safetensors' is not available。agent 照做：NEXT: download Illustrious-XL-v2.0.safetensors (illustrious-xl-v2, 6.9 GB) from https://huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0/blob/main/Illustrious-XL-v2.0.safetensors into ComfyUI/models/checkpoints/, then press R in the ComfyUI page" src="assets/ask-zh-light.svg" width="830">
  </picture>
</p>

## 在 Claude Code 里安装

```
/plugin marketplace add lepetitprince716-prog/agent-genops
```

```
/plugin install agent-genops@agent-genops
```

一个插件装上全部技能。脚本只要 Python 3.10 或更新的版本，别的都不用装。Claude Code 也可以换成 DeepSeek 当模型（见 [DeepSeek 的接入说明](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code)）。

## 其他 agent

别的 agent 从一个文件夹里读技能，把技能文件夹并排放进去就行：image-prompt、image-qa 和 model-picker 会读旁边的 comfyui 技能。用 pi 的话，在克隆下来的仓库里运行：

```bash
pi --skill comfyui/skills/comfyui \
   --skill prompt-qa/skills/image-prompt \
   --skill prompt-qa/skills/image-qa \
   --skill hardware/skills/model-picker
```

<details>
<summary>Claude Code、Codex、Cursor、Grok Build 的技能文件夹</summary>

<br>

| Agent | 技能文件夹 |
| :--- | :--- |
| Claude Code | `~/.claude/skills/`，或项目里的 `.claude/skills/` |
| Codex | `~/.agents/skills/`，或项目里的 `.agents/skills/` |
| Cursor | `~/.cursor/skills/` 或 `~/.agents/skills/` |
| Grok Build | `~/.grok/skills/`，或项目里的 `.grok/skills/` |

把全部技能链接进 `~/.agents/skills/`：

```bash
git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
cd ~/agent-genops
mkdir -p ~/.agents/skills
for s in \
  comfyui/skills/comfyui \
  prompt-qa/skills/image-prompt \
  prompt-qa/skills/image-qa \
  hardware/skills/model-picker \
  lab/skills/agent-genops \
  lab/skills/lora-training
do
  ln -s "$PWD/$s" ~/.agents/skills/
done
```

agent-genops 技能会读你本机的 `~/.config/agent-genops/LOCAL.md`，可以从 [`templates/LOCAL.example.md`](templates/LOCAL.example.md) 改起。[`templates/agents/`](templates/agents/) 里是 subagent 定义，它的 README 写了在别的平台上各档 worker 该配多大的模型。

</details>

## 模块

comfyui、prompt-qa、hardware 三个模块写给所有 agent 用：每个技能都有硬规定，检查交给脚本。lab 面向能力较强的编程 agent。

### [comfyui](comfyui/)

检查 ComfyUI 服务和工作流，收录 93 种报错及修法，给出 71 个模型家族的起步参数；能出图、扫参数，也能只重画图上的一小块。

技能：[comfyui](comfyui/skills/comfyui/)。工具：[workbench](comfyui/workbench/)、[canvas-turbo](comfyui/canvas-turbo/)。

### [prompt-qa](prompt-qa/)

按各模型家族能读懂的写法写提示词，出图前先检查；把成图排到一张审图页上，点哪儿就重画哪儿。

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="assets/ask-prompt-qa-zh-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="assets/ask-prompt-qa-zh-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="assets/ask-prompt-qa-zh-dark.svg">
    <img alt="你说：帮我检查这段 Qwen-Image 提示词：masterpiece, best quality, 1girl, (red scarf:1.3), standing in the rain, no umbrella。脚本检查：WARN this family reads sentences, and the prompt is a tag list: write one to three plain sentences (who, doing what, where, light, style)。FAIL weights (red scarf:1.3): ComfyUI turns weight parsing off for this family's text encoder, so brackets and numbers reach the model as text. Say it in words (a large, bright red scarf)。agent 照做：NEXT: rewrite the prompt so that no FAIL line is left, then run this command again with the new prompt" src="assets/ask-prompt-qa-zh-light.svg" width="830">
  </picture>
</p>

技能：[image-prompt](prompt-qa/skills/image-prompt/)、[image-qa](prompt-qa/skills/image-qa/)。工具：[visual-2afc-eye](prompt-qa/visual-2afc-eye/)。

### [hardware](hardware/)

按显存和内存说出这台电脑能跑哪些模型，列出每个文件该放的 ComfyUI 文件夹、大小和下载页。

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="assets/ask-hardware-zh-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="assets/ask-hardware-zh-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="assets/ask-hardware-zh-dark.svg">
    <img alt="你说：我显卡 8G、内存 16G，想画二次元，下哪个模型好？脚本检查：OK anime: Anima Aesthetic 1.1 (4.2 GB on the GPU, 5.6 GB to download); the official aesthetic version of Anima; tags with spaces or sentences, no quality tags。models/diffusion_models/anima-aesthetic-v1.1.safetensors 4.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/diffusion_models/anima-aesthetic-v1.1.safetensors。models/text_encoders/qwen_3_06b_base.safetensors 1.2 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/text_encoders/qwen_3_06b_base.safetensors。models/vae/qwen_image_vae.safetensors 0.3 GB https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/vae/qwen_image_vae.safetensors。also fits: WAI-Illustrious v17, Illustrious XL 2.0。agent 照做：NEXT: show the user these picks; download only the build the user chooses, each file from its page into the ComfyUI models subfolder printed beside it" src="assets/ask-hardware-zh-light.svg" width="830">
  </picture>
</p>

技能：[model-picker](hardware/skills/model-picker/)。

### [lab](lab/)

开发、训练和研究：agent-genops 工作方法，以及从选材到发布的 LoRA 产线。

技能：[agent-genops](lab/skills/agent-genops/)、[lora-training](lab/skills/lora-training/)。工具：[cwc](lab/cwc/)、[artfetch](lab/artfetch/)、[gpt-curator](lab/gpt-curator/)、[rdbg](lab/rdbg/)、[benchmarks](lab/benchmarks/)。

<details>
<summary>agent 怎么干活</summary>

<br>

大多数出图 agent 工具要么嵌在 ComfyUI 里，要么作为桥接挂在旁边。Agent GenOps 把 agent 放在所有后端之上：预算、任务队列、对产出文件的核对和长期记忆都留在 agent 这边，每台本地显卡机或云端服务都是可替换的执行器。

- ComfyUI 里面（copilot 面板、图里的 LLM 节点）：搭或改一张画布。
- ComfyUI 旁边（MCP 服务、HTTP 桥接）：提交工作流、列模型、取回输出。
- 所有后端之上（本仓库）：在本地显卡和云端 API 之间分派、把活交给 Flash 性价比模型、守预算、核对落盘文件、留下学到的东西。

从一张测试图到上线一个新模型，每件活都走同样九步：受理（要证明什么）、盘点（已有什么）、计划（先打印再跑）、探测（机器空闲、模型在）、smoke（先出一张）、运行（落进自己的文件夹）、验收（看真实文件）、记录（账本和模型卡）、清理（回收测试废图）。

[24 条工作规则](docs/zh/00-philosophy.md)背后是五个想法：

1. agent 统筹，后端只出图。规划、派工、预算和记忆都留在 agent 这边。
2. 磁盘上的文件和活着的机器才是真相。文档、退出码和 worker 的自述都只是待核实的说法。
3. 显卡时间、付费额度和人的注意力都稀缺，按这个顺序省。
4. 机器负责筛掉候选，审美由人来定。
5. 实测和假设分开放。留下带日期的教训，清掉用完的测试图。

</details>

<details>
<summary>每个工具做什么</summary>

<br>

- [workbench](comfyui/workbench/)：一张 ComfyUI 画布装下 18 种模型架构，折成扁平子图，页面不卡。
- [canvas-turbo](comfyui/canvas-turbo/)：前端扩展加节点包，让 200 到 500 个节点的大工作流在浏览器里也不卡。
- [visual-2afc-eye](prompt-qa/visual-2afc-eye/)：用键盘做盲选两图对比，先抹掉元数据，最后给 Bradley-Terry 排名。
- [cwc](lab/cwc/)：把 ComfyUI API 图编译成分好组、排好版的画布，并核对导出的 prompt 与原工作流一致。
- [artfetch](lab/artfetch/)：从 13 个来源找插画，把同一张作品的裁切版归到一组，再冻结成训练集。
- [gpt-curator](lab/gpt-curator/)：用视觉模型筛图片数据集，去掉近似重复，冻结结果；中途停了能接着跑。
- [rdbg](lab/rdbg/)：借你现成的 ssh 配置在 Windows 显卡机上跑 PowerShell 脚本，退出码可靠，不用套多层引号。

另有两个 ComfyUI 节点包放在独立仓库，直接克隆进 `ComfyUI/custom_nodes/`：

- [comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft)：给 Anima 用的 Midjourney 式草稿模式，一批四条提示词、一个 0 到 100 的混乱度旋钮、32 格预览墙和高清增强，也能从命令行跑。
- [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel)：跳过部分 DiT 前向，让 MOSS-Image 采样更快；另带更省显存的 Qwen3.5-9B 文本编码器加载器。

</details>

## 入门包

[`agent-comfyui-starter-v0.1.0.zip`](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip)（568 KB，[发布说明](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)）里有三样东西：

- 两张 MOSS-Image 画布，只用 ComfyUI 0.42 及以上版本的内置节点
- `comfy_sweep.py`，不用装任何东西就能跑探测、smoke、扫参和清晰度指标
- 一个技能，告诉 agent 怎么驱动它们

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py --url http://127.0.0.1:8188 probe
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

画布用到的 LoRA 在 [Civitai](https://civitai.com/user/lepetitprince716355)，最简 SDXL 工作流在 [`workflows/`](workflows/)。

## 实战手册

中英文各十四章。先读[理念](docs/zh/00-philosophy.md)，再按你的环境选一条路线读，或者直接看[索引](docs/INDEX.zh-CN.md)。

- 本机一张显卡：[出图纪律](docs/zh/06-render-discipline.md)、[调试](docs/zh/05-debugging.md)、[模型上线](docs/zh/04-model-bringup.md)、[性能](docs/zh/07-performance.md)
- 只用云端服务：[服务分工](docs/zh/09-providers.md)、[提示词与评审](docs/zh/10-prompting-and-review.md)、[库存管理](docs/zh/08-inventory.md)
- 多台机器、多个 agent：[架构](docs/zh/01-architecture.md)、[环境](docs/zh/02-environment.md)、[派工](docs/zh/03-dispatch.md)、[记忆与交接](docs/zh/12-continuity.md)

<details>
<summary>全部 14 章、模板与辅助工具</summary>

<br>

| 章节 | 回答什么问题 |
| :--- | :--- |
| [理念](docs/zh/00-philosophy.md) | 24 条工作规则和每条背后的原因 |
| [架构](docs/zh/01-architecture.md) | 控制面和执行面怎么衔接 |
| [环境](docs/zh/02-environment.md) | 参考硬件和各类活放在哪跑 |
| [派工](docs/zh/03-dispatch.md) | 模型分档、任务包和验收 |
| [模型上线](docs/zh/04-model-bringup.md) | 接入新模型或运行时：从下载到定论 |
| [调试](docs/zh/05-debugging.md) | 症状、原因、先查什么；远程 Windows 的坑 |
| [出图纪律](docs/zh/06-render-discipline.md) | smoke、隔离落盘、队列、GPU 礼仪和清理 |
| [性能](docs/zh/07-performance.md) | A/B 测速、方差控制、量化和蒸馏结论 |
| [库存管理](docs/zh/08-inventory.md) | 模型、LoRA、配方、产物、归档和账本 |
| [服务分工](docs/zh/09-providers.md) | 本地机器、NovelAI、Midjourney、Civitai、GPT Image |
| [提示词与评审](docs/zh/10-prompting-and-review.md) | 各底模的提示词规则、委托写词和审美账本 |
| [安全与隐私](docs/zh/11-safety-and-privacy.md) | 受管出网、闸门、密钥和公私分离 |
| [记忆与交接](docs/zh/12-continuity.md) | 记忆文件、状态快照、交接和任务库 |
| [教训](docs/zh/13-lessons.md) | 带日期的真实事故和由此定下的规则 |

[`templates/`](templates/) 里有任务包、模型卡、A/B 记录、出图单、交接、`LOCAL.md` 和 subagent 定义；[`tools/`](tools/) 里有隐私和发布检查、GPU 内核分类器和矩阵乘探针；[术语表](lab/skills/agent-genops/references/glossary.md#中文)解释各个说法。正文提到的个人脚本（意图路由、模型索引、个人账本）不随仓库分发，各角色要做到什么写在 [`SKILL.md`](lab/skills/agent-genops/SKILL.md) 里。

</details>

<details>
<summary>派工分档和参考环境</summary>

<br>

| 任务类型 | 派给谁 |
| :--- | :--- |
| 大量阅读、信息提取、日志摘要、跑命令报结果 | Haiku worker |
| 多来源调研；Haiku 漏了之后的重试 | Sonnet worker |
| 常规实现与调试 | Opus worker，medium 档 |
| 多文件改动、设计判断、有契约要守的活 | Opus worker，high 档 |
| 设计已定的编码；目标明确的长时间调优 | Sonnet worker，max 档 |
| 执行前审方案；提交前核对说法 | plan reviewer、fact checker |
| 交给其他厂商模型的并行任务 | [herdr](https://github.com/herdrdev/herdr) worker（Cursor Composer、DeepSeek） |

一条链做到底的活留在主会话，详见[派工](docs/zh/03-dispatch.md)和 [`templates/agents/`](templates/agents/)。

- 控制机：MacBook Air，Apple M5（10 核），24 GB。跑编程 agent，不出图。
- Box A：Windows，RTX 5080 16 GB，Ryzen 7 9800X3D，48 GB 内存。质量线出图和 LoRA 训练；打游戏时让路，空闲自动睡眠。
- Box B：Windows，RTX 4060 Ti 16 GB，32 GB 内存。草稿、测试和数据集；空闲自动睡眠。
- Linux 节点：两台 NVIDIA DGX Spark，主节点加工作节点。批处理作业和模型服务。

编排用 Claude Code（Opus 5.5 主会话加分档 subagent），外部 worker 用 [herdr](https://github.com/herdrdev/herdr) 调度，任务库用 [bd（beads）](https://github.com/gastownhall/beads)。渲染跑 ComfyUI 0.42.1，新架构另开只监听本机回环的旁路实例。

</details>

## 仓库治理与许可

每次提交、分支和 pull request 都会在本地和 CI 里经过 [`tools/privacy_scan.py`](tools/privacy_scan.py) 和 Betterleaks 扫描，查局域网地址、本机路径、凭据和图片里内嵌的生成元数据。克隆后马上启用仓库自带的 Git 钩子：

```bash
git config core.hooksPath .githooks
```

个人的排除规则放在仓库外的 `~/.config/agent-genops/private_rules.json`（见 [PRIVACY.md](PRIVACY.md) 和 [SECURITY.md](SECURITY.md)）。欢迎贡献，动手前请先读 [CONTRIBUTING.md](CONTRIBUTING.md)。

- [Apache-2.0](LICENSE)：下面没列到的全部内容，包括文档、技能、模板、工具、`comfyui/`、`prompt-qa/`、`hardware/`、`lab/gpt-curator/`、`lab/benchmarks/`
- Apache-2.0：[`lab/artfetch/`](lab/artfetch/LICENSE) 和 [`lab/cwc/`](lab/cwc/LICENSE)；cwc 从工作流生成的文件归该工作流的作者所有（[说明](lab/cwc/LICENSE-OUTPUTS.md)）
- [Apache-2.0](lab/rdbg/LICENSE-APACHE) 或 [MIT](lab/rdbg/LICENSE-MIT) 二选一：[`lab/rdbg/`](lab/rdbg/)
- [MIT](prompt-qa/visual-2afc-eye/LICENSE)：[`prompt-qa/visual-2afc-eye/`](prompt-qa/visual-2afc-eye/)
