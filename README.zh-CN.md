<p align="right"><sub><a href="README.md">English</a> · <b>简体中文</b> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></sub></p>

<img src="assets/underlight/front-zh-Hans.jpg" width="100%" alt="夜里的水边，狐耳女孩坐在大石头一样的红毛线团上吃面。头顶挂着一张透亮的图纸，从下面能看见上面的画和参数：一家人在补一只像山那么大的袜子。一张黄纸条朝她飘下来，写着：还有另一只。">

# Underlight Sketchiii

**ComfyUI，就放在你常用的 AI 旁边。**

你说一句话。剩下的由你的 AI 来想，写成画图模型看得懂的英文。画，是你自己的显卡画的。差一点的时候你就伸手：拧一下尺子，挪一挪灯，把不对的那一处圈出来。

这里面没有 AI 助手。你平时用哪个，就带哪个来。你们聊，画就摆在旁边。

<!-- FILM: put the address here -->
<a href="assets/underlight/film-zh-Hans.webp"><img src="assets/underlight/film-zh-Hans.webp" width="100%" alt="播放短片：一张画，从第一句话到印好的海报，三四分钟。"></a>

<img src="assets/underlight/beside-zh-Hans.webp" width="100%" alt="左边是和 AI 的聊天。右边的网页上是聊出来的那张画、AI 写给模型的英文，还有可以拧的参数。">

## 桌上有什么

<p>
  <img src="assets/underlight/envelope-draw-zh-Hans.webp" width="820" alt="出图。一张黄纸条，写着：一家人在补一只像山那么大的袜子。旁边是照这句话画出来的画。">
  <img src="assets/underlight/envelope-lines-zh-Hans.webp" width="410" alt="线稿。画好的袜子，和同一张画的黑白线稿。">
  <img src="assets/underlight/envelope-colour-zh-Hans.webp" width="410" alt="上色。线稿，和每一块都铺了一种颜色的同一张。">
  <img src="assets/underlight/envelope-change-zh-Hans.webp" width="410" alt="改图。画上用黄圈圈了一处，改完只有那样东西变了。">
  <img src="assets/underlight/envelope-motion-zh-Hans.webp" width="410" alt="动起来。静止的画，和起了风的同一张画。">
  <img src="assets/underlight/envelope-3d-zh-Hans.webp" width="410" alt="3D。画里的袜子，和转到侧面的袜子模型。">
  <img src="assets/underlight/envelope-use-zh-Hans.webp" width="410" alt="拿去用。原来的画，和加了标题、日期的海报。">
</p>

- **出图**：写一句，画一张。也可以先看 32 张小样，挑一张。
- **线稿**：照片、草稿、画好的图，都能变成黑白线稿。
- **上色**：每一块先铺平一种颜色，点哪块换哪块。
- **改图**：圈一处，说想变成什么，画的其余部分照旧。试过 51 个要求，一次就做对 36 个。手和窗外的景它改不好。
- **动起来**：雨、风、头发、灯光，动上几秒。
- **3D**：把画里的东西变成能转着看、能拿去打印的模型。背面是猜的。
- **拿去用**：加标题，放大，或者导出印刷要的文件。标题用的是真字体。

## 开始

1. [下载压缩包](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)，全部解压。
2. 打开 `underlight\setup\windows`，双击 `Install.bat`。Windows 不认识这个文件，可能会先问你一句。
3. 选一个新文件夹，或者选你已经有的 ComfyUI（0.46 或更新；0.46 里的节点没有尺子）。

选了新文件夹，装好后浏览器里会打开画桌，也就是 Underlight 的网页。装进已有的 ComfyUI，就重启 ComfyUI，再打开 `http://127.0.0.1:8188/underlight/`。画桌会先看看你的显卡，推荐一个带得动的模型，写明多大，然后等你点头。

也可以把这句话交给能在你电脑上动手的 AI：

> 在这台电脑上装好 Underlight Sketchiii，照这份说明做：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**要等多久。** 时间大多花在下载上：ComfyUI 2.1 GB，最小的一套模型 5.6 GB。每秒 10 MB 大约一刻钟，每秒 2 MB 大约一小时，其余的事五分钟左右。安装窗口中途可以关，下次打开从断的地方接着下。

**能接哪些 AI。** Claude、Codex、Cursor、Gemini CLI、Trae 等，点“连上我的 AI”就能接。别的程序只要支持 MCP，画桌会写好几行，你粘进去。网页上的 AI 也能用：把想法复制给它，再把回答贴回来。不用 AI，自己写给模型也行。

界面有简体中文、繁體中文、English、日本語、한국어。

## 需要什么

- Windows 11，64 位。
- NVIDIA 显卡，RTX 20 系列或更新，显存 8 GB 起。3D 只在 16 GB 的卡上试过。
- 内存 16 GB，大一些的模型要 24 或 32 GB。
- 装 ComfyUI 时硬盘要空出 15 GB，装完占 4.6 GB。模型另算：Anima Turbo 5.6 GB，MOSS-Image Turbo 13 GB，Krea 2 Turbo 18.6 GB，做短片的 Wan 2.2 要 38 GB 起。

在 RTX 5080 上，从第二张起，Anima Turbo 约 2 秒一张，MOSS-Image Turbo 1.1 约 3 秒，Krea 2 Turbo 约 5 秒。圈一处改约 4 秒。三段三秒的短片一起做，连载入一共 2 分 40 秒。

这些都是在 Windows 11 和这一块卡上试的。把它的显存压到 8 GB，“新的一张”和“圈一处改”也跑得完，真正 8 GB 的卡还没试过。Windows 10、AMD 显卡、Mac、Linux、ComfyUI 桌面版和 Stability Matrix 也都没试过。

<p>
  <img src="assets/underlight/lion.webp" width="270" alt="狮子坐在理发椅上，鬃毛正被吹干。">
  <img src="assets/underlight/hen.webp" width="270" alt="谷仓里点着灯，母鸡的影子是一头霸王龙，狐狸正要溜走。">
  <img src="assets/underlight/snowman.webp" width="270" alt="雪人用手替蜡烛挡雨，自己正在融化。">
</p>

## 用起来会发现的五件事

**黄色的是你的。** 你拧过的数会变成黄色。你的 AI 看得见，想改得先问你。点“CFG 交给 AI”，它才能再动。

**一个数，三个地方。** CFG 可以在网页上拧，可以在聊天里说，也可以在 ComfyUI 的节点里填。改了哪边，另外两边都跟着变。

**网页背后就是画这张画的工作流。** 点“看节点”，它就在 ComfyUI 里打开。从那里画，送进去的活一样。

<img src="assets/underlight/number-zh-Hans.webp" width="100%" alt="同一个 CFG 2.3 出现三次：网页上是黄色的，聊天里 AI 说的是它，ComfyUI 的节点里填的也是它。">

**画不下去的时候，有一句话和一个按钮。** 比如：“载入模型时显存满了。关掉其他占用显卡的程序会有帮助。”下面的按钮是“腾空显存再画一次”。

<img src="assets/underlight/stopped-zh-Hans.webp" width="820" alt="网页上提示载入模型时显存满了，下面的按钮写着：腾空显存再画一次。">

**下载模型之前先问你。** 多大，先写给你看。这台电脑上别的 ComfyUI 已经有的，不再下载；在另一块硬盘上的，会复制一份过来。

## 什么会离开你的电脑

画是在你电脑上画的，也留在你电脑上。你跟 AI 说的话会到它的公司那里，跟现在一样；它看了你的画，那张画也会过去。画桌自己只在两件事上联网：下载你点过头的东西，查节点包。

NovelAI 是附加的，平时关着。你打开以后，你写的话会发到那里，由它来画，由它收费。Midjourney 附加件什么都不发，话由你自己复制过去。

## 要花多少钱

画桌和 ComfyUI 免费，自己的显卡画多少张都不收钱。你的 AI 原来多少钱，现在还是多少钱。

模型是各家做的，条款各不相同。多数允许你卖画出来的图，有的只允许收入在一定数目以下的人卖，少数只能试用，个别在一些国家不能用。下载前可以在画桌的“模型”里看。

## 不想要了

再打开一次 `Install.bat`，点“撤出来”，或者叫你的 AI 来做。画桌只有一个文件夹，会被挪到一边；各个 AI 程序里加过的设置也会去掉。画和模型都留着。跟画桌一起装的 ComfyUI 也留着，就在你当初选的文件夹里，不要了自己删。

## 只拿一样

<img src="assets/underlight/rain.webp" width="100%" alt="狐耳女孩把 R、A、I、N 四个字母晾在横过街道的绳子上。">

你已经有自己的 ComfyUI，只想要这里的某一样？解压以后，在 `underlight` 文件夹里打开终端，把那一样复制过去。比如加标题：

```
python cli.py take poster --into "E:\ComfyUI_windows_portable"
```

`python` 要用跑 ComfyUI 的那一个，便携版里是 `python_embeded\python.exe`。最后的文件夹换成你自己的。想拿别的，就换掉 `poster`：

| 写什么 | 拿到什么 |
|---|---|
| `poster` | 给图加标题、时间、地点，用真字体 |
| `circle` | 圈一处改 |
| `light` | 一盏灯，照在画上 |
| `doctor` | 看看 ComfyUI 哪里坏了，能修的就修 |
| `training` | 用自己的图训练画风 |
| `cards` | “新的一张”和“先看 32 张”，也能存成工作流文件给别人 |
| `skills` | 只要给 AI 读的那几页：怎么给画图模型写提示词 |

重启 ComfyUI，打开 `http://127.0.0.1:8188/underlight/`。每样约 16 MB，网页和“新的一张”会一起带上。`skills` 只有 120 KB 文字，不用重启。

**训练用你已经有的训练器。** 用 sd-scripts，四十张画在 RTX 5080 上 23 分钟学成一个 Anima 画风 LoRA。kohya_ss、musubi-tuner、ai-toolkit、OneTrainer、DiffSynth-Studio 和 Fizgig 只试了 30 到 80 步。SimpleTuner、diffusion-pipe 和 ZenTrainer 接上了，还没跑过。

各部分怎么搭在一起，看 [ARCHITECTURE](underlight/ARCHITECTURE.md)。

<img src="assets/underlight/noodles.webp" width="100%" alt="夜里的谷仓，狐耳女孩坐在木桶上吃面，黄纸条像雨一样落在她身上。">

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

十四章，讲模块背后的方法：agent 管计划、预算和记忆，ComfyUI 只管出图，好不好看由你定。先读[理念](docs/zh/00-philosophy.md)；每一章、每个技能、工具和模板都列在[索引](docs/INDEX.zh-CN.md)里。

两张不用装自定义节点的 MOSS-Image 画布和一个扫参脚本，放在[入门包](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)里（568 KB，要 ComfyUI 0.42 或更新）。最简 SDXL 工作流在 [`workflows/`](workflows/)。

## 贡献与许可

欢迎贡献，准备工作写在 [CONTRIBUTING](.github/CONTRIBUTING.md#中文)。每次提交和 pull request 都会扫描隐私和密钥，见 [PRIVACY](PRIVACY.md#中文)。安全问题按 [SECURITY](.github/SECURITY.md#中文) 里的办法报告。

[Apache-2.0](LICENSE)，两处例外：[visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) 用 MIT；[rdbg](lab/rdbg/) 在 [Apache-2.0](lab/rdbg/LICENSE-APACHE) 和 [MIT](lab/rdbg/LICENSE-MIT) 里任选。cwc 从工作流生成的文件归[该工作流的作者](underlight/canvas/cwc/LICENSE-OUTPUTS.md)所有。
