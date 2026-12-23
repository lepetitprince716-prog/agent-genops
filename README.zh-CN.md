<p align="right"><sub><a href="README.md">English</a> · <b>简体中文</b></sub></p>

# Underlight Sketchiii

在自己电脑上画图用的一张桌子，底下是 ComfyUI。点子你出；你平时用的 AI 帮你想象，再把话写成模型听得懂的样子；画，由你自己的显卡来画。桌上没有自带的助手，你用惯了哪个 AI，就带哪个来。

这个仓库有两扇门。**想画图，接着往下看。** 用编程 agent 管图像模型的，不管是一台服务器还是好几台机器，请走[工具箱和实战手册](#给用-agent-管图像模型的人)。

## 开始

1. [下载这个仓库的压缩包](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)，全部解压。
2. 打开里面的 `underlight\setup\windows` 文件夹，双击 `Install.bat`，有的电脑上只显示成 Install。Windows 没见过这个文件，会先问你一句。
3. 选一个新文件夹，或者选你已经装好的 ComfyUI（0.46 或更新）。装完浏览器里会打开画桌，它会按你的显卡推荐一个跑得动的模型。

也可以全交给 AI，只要它能在你电脑上运行命令。把这句话发给它：

> 帮我在这台电脑上装好 Underlight Sketchiii，照这一页做：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

装在哪里它会问你，每下载一个模型之前也会再问一次。

已经有 ComfyUI，只想要其中一块，比如加标题或者查毛病？[单独取一块](underlight/README.md#one-piece-alone)。

## 需要什么

- 64 位的 Windows 10 或 11。
- NVIDIA 显卡，GTX 16、RTX 20 系列或更新，显存 8 GB 起。
- 内存 16 GB 起，有些模型要 24 或 32 GB。
- 装 ComfyUI 时要空出 15 GB，装完占 4.6 GB。模型另算：最小的一套 Anima Turbo 是 5.6 GB，MOSS-Image 是 13 GB。

所有数字都是在一块 RTX 5080 上测的：Anima Turbo 一张图约 2 秒，MOSS-Image Turbo 约 3 秒，Krea 2 Turbo 约 5 秒。更小的显卡只在这块卡上限制显存模拟过，没有用真卡试。Mac、AMD 显卡和 Linux 还没试过。

## 现在能做什么

- 说想看什么，就出一张完整的图。重画多少次都留在同一张纸上，每次用的话和设置也都在。
- 圈出一处，说想变成什么。只有圈到的那样东西会变，别处照旧。
- 拿一盏灯照在图上。变的只有明暗，线条和颜色不动。
- 给图写上标题、时间和地点。桌子会先排三张海报让你挑，字用的是真字体，不会写错。
- 模型、画风和以前的图都收在抽屉里。一个画风配不配得上，用之前就看得出来。
- 把一张图打开成排得整整齐齐的 ComfyUI 节点图，接着自己改。
- ComfyUI 打不开、图画不出来，就问它哪里坏了。它会说出原因，能修的当场修。

用自己的图教模型一种画风，功能已经做好，还没有人从头到尾跑完过一次。画桌有简体中文、繁體中文、English、日本語、한국어五种语言。

Claude、Codex、Cursor、Gemini CLI、Trae、CodeBuddy 等，画桌可以替你接好。Cherry Studio 和别的程序，画桌会写好要填的几行，你粘进去就行。用网页上的 AI，就把画桌写好的那段话复制过去，再把回答粘回来。不用 AI，自己写也行。

## 什么会离开你的电脑

图在你电脑上画，也留在你电脑上。你对 AI 说的话会发给做这个 AI 的公司，它看过的图也一样。画桌自己只在两种时候上网：下载你点过头的东西，查节点包的信息。只有 NovelAI 附加件例外：它平时关着，你打开以后，你写的话会发给 NovelAI，由它画图并收费。

## 要花多少钱

画桌和 ComfyUI 都免费，在自己电脑上画多少张都不收钱。你的 AI 原来多少钱，现在还是多少钱。每个模型有自己的使用条款，有些对商用有限制，下载前会先给你看。

## 不想要了

再打开一次 `Install.bat`，它会找到画桌在哪儿，点“撤出来”；或者叫你的 AI 来做。Underlight 只有一个文件夹，会被挪到一边，加在各个 AI 程序里的那一条也会去掉。图和模型都留着。如果 ComfyUI 是跟着 Underlight 一起装的，它就在你当初选的那个文件夹里。

想知道它是怎么搭起来的，看 [underlight/](underlight/)。

## 给用 agent 管图像模型的人

一个工具箱，让编程 agent 替你照看 ComfyUI，本机和服务器都行；再加一本实战手册，讲背后的方法。检查由脚本来做，最后给出能照抄运行的下一步命令，便宜的小模型也跟得上。

### 安装工具箱

先装好 Git 和 Python 3.10 或更新版本。用 Claude Code 的，在里面先后输入这两行：

```
/plugin marketplace add lepetitprince716-prog/agent-genops
```

```
/plugin install agent-genops@agent-genops
```

同一个市场里还有 `underlight-sketchiii`，是上面那张画桌的技能；`genops-comfyui` 只有 ComfyUI 一个技能。

用 Codex、Cursor、Grok Build 或 pi 的，在终端里运行：

```bash
git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
mkdir -p ~/.agents/skills
ln -s ~/agent-genops/{comfyui,prompt-qa,hardware,lab}/skills/* ~/.agents/skills/
```

重开 agent，给它派个活：“这个工作流报错了，帮我看看。”检查它自己会做；安装、下载、批量出图、改你的文件之前，都会先问你。

<details>
<summary>别的 agent、更新和你自己的环境</summary>

<br>

- 别的 agent：把同样几个技能文件夹并排放进它读技能的文件夹。
- 想让 Claude Code 用 DeepSeek 当模型：看 [DeepSeek 的接入说明](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code)。
- 更新：在 `~/agent-genops` 里运行 `git pull`。
- agent-genops 技能靠 `~/.config/agent-genops/LOCAL.md` 认识你的机器，可以从 [`templates/LOCAL.example.md`](templates/LOCAL.example.md) 改起。
- [`templates/agents/`](templates/agents/) 里是 subagent 定义，也写了在别的平台上各档该配多大的模型。

</details>

### 模块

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

### 工具

每个都能单独用。

- [cwc](underlight/canvas/cwc/README.zh-CN.md)：把 ComfyUI API 图编译成排好版的画布，导出的 prompt 和原来一致。
- [visual-2afc-eye](prompt-qa/visual-2afc-eye/)：盲选两图对比，给图片排名。
- [artfetch](lab/artfetch/)：从 13 个来源找插画，冻结成训练集。
- [gpt-curator](lab/gpt-curator/)：用视觉模型筛图片数据集。
- [rdbg](lab/rdbg/)：经 ssh 在 Windows 显卡机上跑 PowerShell，退出码可靠。

另有两个 ComfyUI 节点包放在独立仓库：[comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft) 给 Anima 加上 Midjourney 式的草稿模式，[comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel) 让 MOSS-Image 采样更快。

### 实战手册

模块背后的整套方法，一共十四章。agent 管计划、预算和记忆，ComfyUI 和云端服务只管出图，好不好看由你定。先读[理念](docs/zh/00-philosophy.md)，再按你的环境往下读：

- 本机一张显卡：[出图纪律](docs/zh/06-render-discipline.md)、[调试](docs/zh/05-debugging.md)、[模型上线](docs/zh/04-model-bringup.md)、[性能](docs/zh/07-performance.md)
- 只用云端服务：[服务分工](docs/zh/09-providers.md)、[提示词与评审](docs/zh/10-prompting-and-review.md)、[库存管理](docs/zh/08-inventory.md)
- 多台机器、多个 agent：[架构](docs/zh/01-architecture.md)、[环境](docs/zh/02-environment.md)、[派工](docs/zh/03-dispatch.md)、[记忆与交接](docs/zh/12-continuity.md)

每一章、每个技能、工具和模板都列在[索引](docs/INDEX.zh-CN.md)里。

### 入门包

两张不用装自定义节点的 MOSS-Image 画布、一个扫参脚本和一个技能，打成[一个 zip](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip)（568 KB，要 ComfyUI 0.42 或更新版本，[发布说明](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)）。

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py --url http://127.0.0.1:8188 probe
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

画布用到的 LoRA 在 [Civitai](https://civitai.com/user/lepetitprince716355)，最简 SDXL 工作流在 [`workflows/`](workflows/)。

## 贡献与许可

欢迎贡献，准备工作写在 [CONTRIBUTING](.github/CONTRIBUTING.md#中文)。每次提交和 pull request 都会扫描隐私和密钥，见 [PRIVACY](PRIVACY.md#中文)。安全问题按 [SECURITY](.github/SECURITY.md#中文) 里的办法报告。

[Apache-2.0](LICENSE)，两处例外：[visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) 用 MIT；[rdbg](lab/rdbg/) 在 [Apache-2.0](lab/rdbg/LICENSE-APACHE) 和 [MIT](lab/rdbg/LICENSE-MIT) 里任选。cwc 从工作流生成的文件归[该工作流的作者](underlight/canvas/cwc/LICENSE-OUTPUTS.md)所有。
