<p align="right"><sub><a href="README.md">English</a> · <b>简体中文</b></sub></p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="assets/hero-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="assets/hero-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
    <img alt="左边一片随机方块，往右渐渐收成一幅水上落日" src="assets/hero-light.svg" width="828">
  </picture>
</p>

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/wordmark-dark.svg">
    <img alt="Agent GenOps" src="assets/wordmark-light.svg" height="52">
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

## Underlight Sketchiii：想直接画图，用它

<p><a href="docs/sketchiii/README.zh-CN.md"><img src="assets/underlight/front-zh-Hans.jpg" width="830" alt="夜里的水边，狐耳女孩坐在大石头一样的红毛线团上吃面，抬头看着挂在上方的一张发亮的纸。纸上是连好了 AI 的画桌：黄纸条上写着“一家人在补一只像山那么大的袜子”，按钮是“让 Claude 构思”，下面是照这句话画出来的四张画。另一张黄纸条朝她飘下来，写着：还有另一只。"></a></p>

你写一句话，你的 AI 把它写成画图模型懂的词，你自己的显卡一次画四张。[Sketchiii](docs/sketchiii/README.zh-CN.md) 是浏览器里的一张画桌，挑了这个仓库里的一部分功能，做得简单好上手。它给不想打开 ComfyUI、只想画图的人用；底下干活的还是 ComfyUI，安装时会一起装好。

平时就在 ComfyUI 里干活，或者让 agent 替你管 ComfyUI 的，用下面这套工具箱。它仍是底座：调度 agent 的方法、技能、LoRA 训练和各种工具都在这里继续更新，Sketchiii 不代替它们。两套分开维护、分开安装。加入 Sketchiii 之前的完整版本保留为 [v0.2.0](https://github.com/lepetitprince716-prog/agent-genops/tree/v0.2.0)。

## 安装

先装好 Git 和 Python 3.10 或更新版本。

1. 装技能。用 Claude Code 的，在里面先后输入这两行：

   ```
   /plugin marketplace add lepetitprince716-prog/agent-genops
   ```

   ```
   /plugin install agent-genops@agent-genops
   ```

   用 Codex、Cursor、Grok Build 或 pi 的，在终端里运行：

   ```bash
   git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
   mkdir -p ~/.agents/skills
   ln -s ~/agent-genops/{comfyui,prompt-qa,hardware,lab}/skills/* ~/.agents/skills/
   ```

2. 重开 agent，把你的情况告诉它：
   - 没用过 ComfyUI：「我没装过 ComfyUI，显卡 8GB，内存 16GB，帮我装好，出第一张图。」它会先看你的电脑能跑什么，再一步步带你装、下模型。
   - 已经在用：「这个工作流报错了，帮我看看。」再把报错贴给它。

能自己查的它会自己查；装东西、下载、批量出图、改你的文件之前，都会先问你。

<details>
<summary>别的 agent、更新和你自己的环境</summary>

<br>

- 别的 agent：把同样几个技能文件夹并排放进它读技能的文件夹。
- 想让 Claude Code 用 DeepSeek 当模型：看 [DeepSeek 的接入说明](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code)。
- 更新：在 `~/agent-genops` 里运行 `git pull`。
- agent-genops 技能靠 `~/.config/agent-genops/LOCAL.md` 认识你的机器，可以从 [`templates/LOCAL.example.md`](templates/LOCAL.example.md) 改起。
- [`templates/agents/`](templates/agents/) 里是 subagent 定义，也写了在别的平台上各档该配多大的模型。

</details>

## 模块

<p>
  <a href="comfyui/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-comfyui-zh-dark.svg">
    <img alt="comfyui：查服务，查工作流，讲清报错怎么修；出图、扫参、局部重画。" src="assets/card-comfyui-zh-light.svg" width="410">
  </picture></a>
  <a href="prompt-qa/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-prompt-qa-zh-dark.svg">
    <img alt="prompt-qa：按模型读得懂的写法写提示词；成图哪里坏了，点哪里重画。" src="assets/card-prompt-qa-zh-light.svg" width="410">
  </picture></a>
  <a href="hardware/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-hardware-zh-dark.svg">
    <img alt="hardware：说出你的显卡装得下哪些模型，每个文件去哪下、放哪里。" src="assets/card-hardware-zh-light.svg" width="410">
  </picture></a>
  <a href="midjourney/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-midjourney-zh-dark.svg">
    <img alt="midjourney：离线检查提示词，给出图编号，只下载你选中的。" src="assets/card-midjourney-zh-light.svg" width="410">
  </picture></a>
  <a href="lab/"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-lab-zh-dark.svg">
    <img alt="lab：训练 LoRA、做数据集、测速，还有背后的整套工作方法。" src="assets/card-lab-zh-light.svg" width="410">
  </picture></a>
  <a href="docs/INDEX.zh-CN.md"><picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/card-manual-zh-dark.svg">
    <img alt="实战手册：十四章实战经验，讲怎么让 agent 管好本地出图。" src="assets/card-manual-zh-light.svg" width="410">
  </picture></a>
</p>

comfyui、prompt-qa、hardware、midjourney 里的技能什么 agent 都能用，lab 面向能力较强的 agent。midjourney 要装 Bun，还要用你已登录的浏览器，所以按[它自己的说明](midjourney/README.zh-CN.md)单独装。

## 工具

每个都能单独用。

- [cwc](lab/cwc/README.zh-CN.md)：把 ComfyUI API 图编译成排好版的画布，导出的 prompt 和原来一致。
- [workbench](comfyui/workbench/README.zh-CN.md)：一张 ComfyUI 画布装下 18 种模型架构。
- [canvas-turbo](comfyui/canvas-turbo/README.zh-CN.md)：200 到 500 个节点的大工作流，在浏览器里也不卡。
- [visual-2afc-eye](prompt-qa/visual-2afc-eye/)：盲选两图对比，给图片排名。
- [artfetch](lab/artfetch/)：从 13 个来源找插画，冻结成训练集。
- [gpt-curator](lab/gpt-curator/)：用视觉模型筛图片数据集。
- [rdbg](lab/rdbg/)：经 ssh 在 Windows 显卡机上跑 PowerShell，退出码可靠。

另有两个 ComfyUI 节点包放在独立仓库：[comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft) 给 Anima 加上 Midjourney 式的草稿模式，[comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel) 让 MOSS-Image 采样更快。

## 实战手册

模块背后的整套方法，一共十四章。agent 管计划、预算和记忆，ComfyUI 和云端服务只管出图，好不好看由你定。先读[理念](docs/zh/00-philosophy.md)，再按你的环境往下读：

- 本机一张显卡：[出图纪律](docs/zh/06-render-discipline.md)、[调试](docs/zh/05-debugging.md)、[模型上线](docs/zh/04-model-bringup.md)、[性能](docs/zh/07-performance.md)
- 只用云端服务：[服务分工](docs/zh/09-providers.md)、[提示词与评审](docs/zh/10-prompting-and-review.md)、[库存管理](docs/zh/08-inventory.md)
- 多台机器、多个 agent：[架构](docs/zh/01-architecture.md)、[环境](docs/zh/02-environment.md)、[派工](docs/zh/03-dispatch.md)、[记忆与交接](docs/zh/12-continuity.md)

每一章、每个技能、工具和模板都列在[索引](docs/INDEX.zh-CN.md)里。

## 入门包

两张不用装自定义节点的 MOSS-Image 画布、一个扫参脚本和一个技能，打成[一个 zip](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip)（568 KB，要 ComfyUI 0.42 或更新版本，[发布说明](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)）。

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py --url http://127.0.0.1:8188 probe
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

画布用到的 LoRA 在 [Civitai](https://civitai.com/user/lepetitprince716355)，最简 SDXL 工作流在 [`workflows/`](workflows/)。

## 贡献与许可

欢迎贡献，准备工作写在 [CONTRIBUTING](.github/CONTRIBUTING.md#中文)。每次提交和 pull request 都会扫描隐私和密钥，见 [PRIVACY](PRIVACY.md#中文)。安全问题按 [SECURITY](.github/SECURITY.md#中文) 里的办法报告。

[Apache-2.0](LICENSE)，两处例外：[visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) 用 MIT；[rdbg](lab/rdbg/) 在 [Apache-2.0](lab/rdbg/LICENSE-APACHE) 和 [MIT](lab/rdbg/LICENSE-MIT) 里任选。cwc 从工作流生成的文件归[该工作流的作者](lab/cwc/LICENSE-OUTPUTS.md)所有。
