<p align="right"><sub><a href="README.md">English</a> · <b>简体中文</b> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></sub></p>

<p><img src="../../assets/underlight/front-zh-Hans.jpg" width="100%" alt="夜里的水边，狐耳女孩坐在大石头一样的红毛线团上吃面，抬头看着挂在上方的一张发亮的纸。纸上是连好了 AI 的画桌：黄纸条上写着“一家人在补一只像山那么大的袜子”，按钮是“让 Claude 构思”，下面是照这句话画出来的四张画。另一张黄纸条朝她飘下来，写着：还有另一只。"></p>

# Underlight Sketchiii

**给你常用的 AI 添一张画桌。**

你写一句话，比如“一家人在补一只像山那么大的袜子”。剩下的由你的 AI 去想：画哪一刻，光从哪里来，每个人站在什么位置，再按画图模型最好懂的写法写成英文。画得好不好，很大程度上就看这段词。你自己的显卡照着它一次画四张，四张差多远由你定。挑一张接着来，可以告诉 AI，也可以自己动手：拖一下滑杆，挪一挪灯，或者把那个地方圈出来。

这些都在“画桌”上做。它是浏览器里的一个网页，就开在聊天窗口旁边：上面一张纸条，用来写字，下面是你画过的所有画。它自己不带 AI，要连上你平时用的那个，比如 Claude、Codex 或 Trae，页面上有个按钮能叫它。在底下干活的是免费软件 ComfyUI。画桌有五套主题、手作和玻璃两种皮肤，可以选白天、夜里或跟随系统，也能自己配一套颜色，铺一张自己的壁纸。

<p><img src="../../assets/underlight/envelope-draw-zh-Hans.webp" width="100%" alt="生成。一张黄纸条，写着：一家人在补一只像山那么大的袜子。旁边是照这句话画出来的四张画：近看，远看，从袜子里往外看，夜里从天上看。"></p>

四张里的第一张，AI 写了一大段英文，这是其中几句：

> High on a wooden ladder stands the grandmother in a dark green coat and a white bun, tiny before the wall of wool, and pushes a steel needle as long as an oar through a round patch of dark red wool with both hands. […] It is the last hour of the afternoon in winter: a low golden sun shines from the left edge over the snow […]

<p><img src="../../assets/underlight/beside-zh-Hans.webp" width="100%" alt="左边是和 AI 的聊天。右边是画桌：上面是写字的纸条，中间是 AI 刚画好的四张画，下面是七类能做的事。"></p>

<!-- FILM: put the address here -->
<p><a href="../../assets/underlight/film-zh-Hans.webp"><img src="../../assets/underlight/film-zh-Hans.webp" width="100%" alt="播放短片：一句话怎么变成一张画，一分钟。"></a></p>

## 能做什么

<p>
  <img src="../../assets/underlight/envelope-lines-zh-Hans.webp" width="49%" alt="线稿。画好的袜子，和同一张画的黑白线稿。">
  <img src="../../assets/underlight/envelope-colour-zh-Hans.webp" width="49%" alt="上色。线稿，和每一块都铺了一种颜色的同一张。">
  <img src="../../assets/underlight/envelope-change-zh-Hans.webp" width="49%" alt="编辑。画上用黄圈圈了一处，改完只有那样东西变了。">
  <img src="../../assets/underlight/envelope-motion-zh-Hans.webp" width="49%" alt="视频。静止的画，和起了风的同一张画。">
  <img src="../../assets/underlight/envelope-3d-zh-Hans.webp" width="49%" alt="3D。画里的袜子，和转到侧面的袜子模型。">
  <img src="../../assets/underlight/envelope-use-zh-Hans.webp" width="49%" alt="导出。原来的画，和加了标题、时间的海报。">
</p>

- **生成**：一句话出四张，像一点还是差远一点，由你定。还在找感觉时，先出二十张小草图；找到了，再出 4K，也能直接出手机、电脑和带鱼屏的壁纸。
- **线稿**：照片、草稿、画好的图，都能变成黑白线稿。
- **上色**：给线稿的每一块铺平一种颜色，点哪块换哪块。
- **编辑**：圈一处，说想变成什么，画的其余部分照旧。我们试了 51 种不同的改法，每种一次，改对 42 个：换颜色、改脸、加东西、去掉东西，几乎都对。还不稳的是手（三次都没成）、招牌上的字，还有在空地上添一只动物，大约一半是完整的。
- **视频**：雨、风、头发、灯光，动上几秒。
- **3D**：把画里的东西变成能转着看、能拿去打印的模型。背面在画里看不到，是猜的。
- **导出**：加标题，放大，或者导出印刷要的文件。

海报上的字不是画图模型画的，是用真字体排的，时间和地点也一起排好：

<p><img src="../../assets/underlight/posters-zh-Hans.webp" width="100%" alt="并排三张海报。《退潮》：女孩和小狗走在水上的木板路上。《深夜面包店》：红头发的女人在向日葵里大笑。《灯塔守夜人》：穿红大衣的女人在雨里等电车。"></p>

## 开始

1. [下载压缩包](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)（30 MB，文件名里的 agent-genops 是这个仓库的名字），全部解压。
2. 打开 `underlight\setup\windows`，双击 `Install.bat`。Windows 没见过这个文件，会先问一句，点“运行”。如果弹出的是蓝色窗口，点“更多信息”，再点“仍要运行”。
3. 选一个新文件夹，或者选你已经有的 ComfyUI（0.46 或更新），点“就装这儿”。

不需要管理员权限，也不动你的显卡驱动。选了新文件夹，装好后点“打开画桌”。装进已有的 ComfyUI，就重启 ComfyUI，再打开 `http://127.0.0.1:8188/underlight/`。画桌会先看看你的显卡，推荐一个带得动的模型，写明多大，然后等你点头。

也可以交给能在你电脑上动手的 AI。把这句话给它，动手安装之前会弹出一个小窗口问你：

> 在这台电脑上装好 Underlight Sketchiii，照这份说明做：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**要等多久。** 时间大多花在下载上：ComfyUI 2.1 GB，最小的一套模型 5.6 GB。每秒 10 MB 大约一刻钟，每秒 2 MB 大约一小时，其余的事五分钟左右。安装窗口中途可以关，下次打开从断的地方接着下。

**能接哪些 AI。** 点“连上我的 AI”，Claude、Codex、Cursor、Gemini CLI、Trae、CodeBuddy、Qwen Code、Kimi Code、opencode、Cline、Zed、VS Code 的 Copilot 等都能替你接好。别的程序如果有 MCP 设置，把画桌给出的几行复制进去。只在网页上聊天的 AI 也能用：在这台电脑的浏览器里打开它，点画桌上的“复制给 AI”，贴进聊天，再把回答贴回来。不用 AI，自己写提示词也行。

第一次这样开始：点画桌顶上的“连上我的 AI”，再点你那个程序旁边的“连接”，然后把那个程序关掉重开，Claude Code 新开一个会话就行。在画桌上写一句话，点“让 Claude 构思”；第一次要你自己在聊天里把那行话发出去，聊天里没有就粘贴一下。也可以直接对 AI 说：“在我的 Underlight 画桌上画一只母鸡，夜里，在谷仓里。”以后双击桌面上的 Underlight 快捷方式就能打开；装进已有 ComfyUI 的，启动 ComfyUI，再打开同一个网址。

界面有简体中文、繁體中文、English、日本語、한국어。

## 需要什么

- Windows 11，64 位。
- NVIDIA 显卡，RTX 20 系列或更新，显存 8 GB 起。型号和显存在任务管理器的“性能”里看。3D 只在 16 GB 的卡上试过。
- 电脑内存 16 GB，大一些的模型要 24 或 32 GB。
- 硬盘空出 15 GB，够装 ComfyUI（装完占 4.6 GB）和最小的一套模型 Anima Turbo（5.6 GB）。别的模型另算：用一句话改图的 FLUX.2 klein 4B 8.4 GB，MOSS-Image Turbo 13 GB，Krea 2 Turbo 18.6 GB，做短片的 Wan 2.2 要 18 到 38 GB。

在 RTX 5080 上，从第二张起，Anima Turbo 约 2 秒一张，MOSS-Image Turbo 约 3 秒，Krea 2 Turbo 约 5 秒。局部重绘约 4 秒。从没载入模型开始算，一张 4K 用 MOSS-Image Turbo 约 18 秒，用 Krea 2 Turbo 约 32 秒。三段三秒的短片一起做，连载入一共 2 分 40 秒。

这些都是在 Windows 11 和这一块卡上试的。把它的显存压到 8 GB，“文生图”和“局部重绘”也能跑完，真正 8 GB 的卡还没试过。Windows 10、AMD 显卡、Mac、Linux、ComfyUI 桌面版和 Stability Matrix 也都没试过。

<p>
  <img src="../../assets/underlight/lion.webp" width="32%" alt="狮子坐在理发椅上，鬃毛正被吹干。">
  <img src="../../assets/underlight/hen.webp" width="32%" alt="谷仓里点着灯，母鸡的影子是一头霸王龙，狐狸正要溜走。">
  <img src="../../assets/underlight/snowman.webp" width="32%" alt="雪人用手替蜡烛挡雨，自己正在融化。">
</p>

三张都是在 RTX 5080 上画的，用的是 MOSS-Image 和画桌里能选的画风。

## 用起来是这样

**一个按钮就能叫来你的 AI。** 点“让 Claude 构思”（按钮上写的是你连上的那个 AI 的名字），你开着的那个聊天就会接手，写好词，画出来。参数里的“让 Claude 调”，会先看画，动两三个滑杆，再告诉你为什么。Claude Code 和 Codex 只要在聊天里用过一次画桌，之后会自己应声；这在 Windows 上用 Claude Code 2.1.263 和 Codex 0.180.0 试过。换成别的程序，网页会把一句话放进聊天，由你发出去。手边没有 AI，就把整段请求复制下来，贴给哪个聊天都行。

**你定的数，一路都是它。** 比如 CFG，它管的是画面跟你的话跟得多紧。在网页上定好再画，AI 读到的是这个数，ComfyUI 的节点里也是这个数。已经画好的那张，在聊天里说一声，或者在节点里改，另一边跟着变。

<p><img src="../../assets/underlight/number-zh-Hans.webp" width="100%" alt="同一个 CFG 2.3 出现三次：在网页的参数里亲手拧到的，聊天里 AI 说出来的，ComfyUI 的节点里的。"></p>

**你自己拧过的数会变成黄色。** 你的 AI 看得见，想改得先问你。点一下参数的名字，就恢复原样。

**ComfyUI 的工作流也在。** ComfyUI 输出文件夹里的每张画都带着它，把画拖进 ComfyUI 就能打开，也可以让 AI 替你在那边打开。从那里画，提交的是同一个任务。

**画不下去，它会说原因。** 比如：“画的时候显存满了。把图画小一点，或者关掉其他占用显卡的程序，会有帮助。”下面的按钮是“再画一次，1088 × 720”。

**下载模型之前先问你。** 多大，先写给你看。这台电脑上别的 ComfyUI 已经有的，不再下载：在同一块硬盘上的直接共用，不多占地方；在另一块硬盘上的，会复制一份过来。

## 什么会离开你的电脑

画是在你电脑上画的，也留在你电脑上。你跟 AI 说的话会到它的公司那里，跟现在一样；它在画桌上读到、看到的也会过去。画桌自己只在三件事上联网：下载你同意的东西，查 ComfyUI 的扩展有没有问题，第一次导出印刷文件时取一次颜色配置文件。[它会去的每个地址](../../PRIVACY.md#underlight-sketchiii-会向网上要什么)都列出来了。

NovelAI 是附加的，平时关着。你打开以后，你写的话会发到那里，由它来画，由它收费。Midjourney 附加件什么都不发，话由你自己复制过去。

## 要花多少钱

画桌和 ComfyUI 免费，自己的显卡画多少张都不收钱。你的 AI 原来多少钱，现在还是多少钱。

模型是各家做的，条款各不相同。用 Anima 画的图可以卖；Krea 2 要年营收不到一百万美元才可以卖；少数模型只能试用；视频模型 MiniMax H3 在美国、欧盟、英国和韩国不能用，做出来的短片也不能在那里用。每个模型的条款，画桌的“模型”里都有一句话写明。

## 卸载

再打开一次 `Install.bat`，点“撤出来”，或者叫你的 AI 来做。画桌只有一个文件夹，在 `custom_nodes` 里，会改成以 `.disabled` 结尾的名字，ComfyUI 不再载入它，你可以删掉；各个 AI 程序里加过的设置也会去掉。画、模型和跟画桌一起装的 ComfyUI 都留着。这些也不想要，就对你的 AI 说“把 Underlight 全部拿掉”。会先弹出一个小窗口问你，你点了“是”，它把画拷到“图片”文件夹，其余的放进回收站。没有 AI 的话，关掉 ComfyUI，存好想留的画，再把当初选的那个文件夹删掉。

<p><img src="../../assets/underlight/rain.webp" width="100%" alt="狐耳女孩把 R、A、I、N 四个字母晾在横过街道的绳子上。"></p>

## 已经在用 ComfyUI 的话

可以不装整张画桌，只拿其中一样。解压以后，在 `underlight` 文件夹里打开终端，用你那个 ComfyUI 的 Python 运行这一行，就能装上加标题的功能：

```
E:\ComfyUI_windows_portable\python_embeded\python.exe cli.py take poster --into "E:\ComfyUI_windows_portable"
```

两处路径都换成你自己的。想拿别的，就换掉 `poster`：

| 写什么 | 拿到什么 |
|---|---|
| `poster` | 给图加标题、时间、地点，用真字体 |
| `circle` | 局部重绘 |
| `light` | 一盏灯，照在画上 |
| `doctor` | 看看 ComfyUI 哪里坏了，能修的就修 |
| `training` | 用自己的图训练画风 |
| `cards` | “文生图”和“草图”，也能存成工作流文件给别人 |
| `skills` | 只要给 AI 读的那几页：怎么给画图模型写提示词 |

重启 ComfyUI，打开 `http://127.0.0.1:8188/underlight/`。每样约 18 MB，网页和“文生图”会一起带上。`skills` 只有约 150 KB 文字，不用重启。

**训练用你已经有的训练器。** 用 sd-scripts，四十张画在 RTX 5080 上 23 分钟学成一个 Anima 画风 LoRA；用 musubi-tuner，四十张画也给 Krea 2 完整训练过一次。kohya_ss、ai-toolkit、OneTrainer、DiffSynth-Studio 和 Fizgig 只试了 30 到 80 步。SimpleTuner 和 diffusion-pipe 接上了，还没跑过。ZenTrainer 不能从 Underlight 里启动，用它练好的画风可以拿进来用。

各部分怎么搭在一起，看 [ARCHITECTURE](../../underlight/ARCHITECTURE.md)。

## 它背后的工具箱

Sketchiii 是前端，后端是这个仓库里的工具箱 [Agent GenOps](../../README.zh-CN.md)。新的技术都先进工具箱：怎么调度多台机器上的 agent，管 ComfyUI、写提示词、检查图片的技能，LoRA 训练的整条流程，还有工作流编译器这类工具。Sketchiii 挑出其中一部分，做得简单好上手。

它不能代替工具箱：平时就在 ComfyUI 里干活，或者让 agent 管 ComfyUI 的，用工具箱更合适。两套分开维护、分开安装，只装哪一套都能用。画桌自己带着要用的那份代码，所以工具箱里的新东西，要等画桌后面的版本才会有。

## 贡献与许可

欢迎贡献，准备工作写在 [CONTRIBUTING](../../.github/CONTRIBUTING.md#中文)。每次提交和 pull request 都会扫描隐私和密钥，见 [PRIVACY](../../PRIVACY.md#中文)。安全问题按 [SECURITY](../../.github/SECURITY.md#中文) 里的办法报告。

[Apache-2.0](../../LICENSE)，有几处例外：[visual-2afc-eye](../../prompt-qa/visual-2afc-eye/LICENSE) 用 MIT；[rdbg](../../lab/rdbg/) 在 [Apache-2.0](../../lab/rdbg/LICENSE-APACHE) 和 [MIT](../../lab/rdbg/LICENSE-MIT) 里任选；Underlight 里的字体和部分代码有[各自的许可](../../underlight/NOTICE)。cwc 从工作流生成的文件归[该工作流的作者](../../underlight/canvas/cwc/LICENSE-OUTPUTS.md)所有。
