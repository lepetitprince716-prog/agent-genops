# Privacy

English | [中文](#中文)

This page says two things: what the desk sends over the network, and what never goes into this repository.

## What Underlight Sketchiii asks the network for

Drawing happens on your computer, and pictures and words stay there. The desk has no account and counts nothing.
It goes online by itself for the files below, and to ask whether a node pack is still in good standing. What it
sends is a plain request: no name, no token, no cookie, and nothing that says it comes from Underlight. As with
every download, a place sees the internet address that asks and what is asked for.

Each file has a place that is asked first. If that one is slow, does not answer or cannot be reached, the desk asks
the others in the same row too and loads the rest from the fastest. Many are copies kept by universities, companies and volunteers. None of
them is trusted: a file counts only when its SHA-256, or for archives of source code the hash of its contents,
is the one written in this repository.

| When, and what it loads | Places |
| --- | --- |
| You press "Install it there" in the installer: ComfyUI, and the unpacker 7zr where Windows cannot open the archive itself, as on Windows 10 (not tried) | github.com, gh-proxy.org, gh-proxy.com |
| You say yes to a model or a style: its files | modelscope.cn, huggingface.co, hf-mirror.com, civitai.com, and for one small file github.com, gh-proxy.org, gh-proxy.com |
| You say yes to a node pack: its archive | codeload.github.com, gh-proxy.org, gh-proxy.com, cdn.comfy.org |
| You say yes to a node pack: the Python packages it needs | files.pythonhosted.org, repo.huaweicloud.com, mirrors.aliyun.com, mirror.sjtu.edu.cn |
| You open the list of node packs or start ComfyUI with one from it (once a day at most), or add one: whether a version is still in good standing. The name and version of the pack are sent | api.comfy.org |
| You ask for more typefaces for a title in Chinese, Japanese or Korean, or your AI does and you say yes: the typefaces of that script | raw.githubusercontent.com, cdn.jsdelivr.net, gcore.jsdelivr.net, cdn.jsdmirror.com, gh-proxy.org, and for two of them github.com, gh-proxy.com and unpkg.com |
| You save a picture for a print shop for the first time: the colour profile of the printing press, 8.7 MB. You are not asked again before it | registry.color.org |
| You say yes to a trainer: the trainer | github.com, gh-proxy.org, gh-proxy.com |
| You say yes to a trainer: its Python | github.com, registry.npmmirror.com, gh-proxy.org, gh-proxy.com |
| You say yes to a trainer: its Python packages | files.pythonhosted.org, download.pytorch.org, repo.huaweicloud.com, mirrors.aliyun.com, mirror.sjtu.edu.cn |
| You say yes to a trainer: the models and word lists it learns with | modelscope.cn, huggingface.co, hf-mirror.com |

github.com, huggingface.co, hf-mirror.com, modelscope.cn, civitai.com, registry.npmmirror.com and mirror.sjtu.edu.cn
hand a file over from other addresses, such as their own storage, and the desk follows them. The places are written in
[`nearest.json`](underlight/hub/nearest.json) and beside each file in
[`engine.json`](underlight/setup/engine.json), [`models.json`](underlight/models/models.json),
[`offers.json`](underlight/packs/offers.json), [`faces.json`](underlight/poster/faces.json),
[`profiles.json`](underlight/export/profiles.json),
[`pins.json`](underlight/training/trainers/pins.json), the `about.json` of each trainer beside it and the
`wheels.json` of the node packs and the trainers.

Your browser asks the desk on this computer and nobody else. The links on its pages lead to other sites only
when you click them.

Five things are outside of this:

- **Your AI.** What you write to it, and every picture it looks at, goes to the company behind it. It also reads the sheets on
  the desk: what you typed on the page, the words and values of each picture, the names of your models and styles with their notes, and what the page
  says when something goes wrong. The prompt and notes stored inside the file of a picture that was not made on the desk stay here until you say yes. When you speak of a file by
  its name, the desk looks through the file names in ComfyUI's input folder, Pictures, Desktop, Downloads, Documents and the folders of OneDrive, Dropbox and iCloud, and tells it only those that match;
  of a folder it hears how many pictures lie in it.
- **Other devices, when ComfyUI was started with `--listen`.** Whoever reaches its address sees the desk with your pictures and words, can
  draw, and can change what lies on the desk, such as values, marks and the settings you kept. Everything else, such as downloading, installing or calling your AI, can only be done at the computer itself. A reverse proxy on the same computer looks like that computer, so whoever comes through it
  may do all that you may: let it ask for a password.
- **ComfyUI and your own node packs.** What they ask for is up to them.
- **Add-ons.** They are in [`addons/`](addons/) and are off until you switch one on. The NovelAI one draws on NovelAI's
  computers: when you press its button or say yes to your AI, your words, your settings and your NovelAI key go to
  image.novelai.net, and NovelAI charges your account. The key also goes there when you type it in or ask what is
  left of your balance, and each time the name of this program goes along.
  The Midjourney one sends nothing: you copy the words and paste them there.
- **A training job you take to another computer.** Its folder holds your pictures and descriptions. Its `start.sh` asks
  once and then loads what is missing onto that computer: the trainer from github.com, models from huggingface.co or
  modelscope.cn, and Python packages from where `pip` is set to look there.

## What never goes into this repository

Personal data does not belong here, and every commit is scanned for it. The scanners run on your machine and in CI, and
never print or send a value they find. Contributors: see [tools/README.md](tools/README.md), with
[Second scan: Betterleaks](tools/README.md#second-scan-betterleaks) for false positives and
[If something leaks](tools/README.md#if-something-leaks).

## How a picture gets in

Only when a page or a card needs it to be understood, and then:

- It was drawn with the desk itself, or it is in the public domain. A work of somebody else is named with its source in
  [`underlight/NOTICE`](underlight/NOTICE). Nothing made by a paid service, and no real person of today.
- It is saved anew, as WebP, PNG or JPEG, without any metadata. The scanner refuses a picture that still carries some.
- Somebody looks at it at full size first. No path, account, address, name of a computer, browser tab or bookmark is on it.

## 中文

这里写两件事：画桌会往网上发什么，以及什么绝不放进这个仓库。

### Underlight Sketchiii 会向网上要什么

画是在你的电脑上画的，图片和文字都留在本机。画桌没有账号，也不统计任何东西。它自己上网只为下面这些文件，再就是问一声某个节点包现在有没有问题。发出去的只是一个普通的请求：没有名字，没有令牌，没有 cookie，也不说明自己是 Underlight。和任何下载一样，对方能看到发出请求的网络地址，以及要的是什么。

每个文件都有首选的下载地址。它太慢、没有回应或者连不上时，画桌会同时去问同一行里的其他地方，剩下的从最快的那个下载。其中不少是大学、公司和志愿者保存的副本。我们不靠信任它们：只有 SHA-256（源代码压缩包则是里面内容的哈希）和本仓库写明的一致，文件才算数。

| 什么时候，要什么 | 向哪里要 |
| --- | --- |
| 在安装窗口里点“就装这儿”：ComfyUI；Windows 自己解不开压缩包时，还有解压工具 7zr，比如在 Windows 10 上（没有试过） | github.com、gh-proxy.org、gh-proxy.com |
| 同意下载模型或画风：它的文件 | modelscope.cn、huggingface.co、hf-mirror.com、civitai.com；有一个小文件来自 github.com、gh-proxy.org、gh-proxy.com |
| 同意添加节点包：节点包的压缩包 | codeload.github.com、gh-proxy.org、gh-proxy.com、cdn.comfy.org |
| 同意添加节点包：它要用的 Python 包 | files.pythonhosted.org、repo.huaweicloud.com、mirrors.aliyun.com、mirror.sjtu.edu.cn |
| 打开节点包列表，或者带着其中的包启动 ComfyUI（一天最多一次），或者添加节点包：问这个版本现在有没有问题，会发出节点包的名字和版本 | api.comfy.org |
| 给中文、日文或韩文标题多要几种字体，或者 AI 来要、你点了头：那种文字的字体 | raw.githubusercontent.com、cdn.jsdelivr.net、gcore.jsdelivr.net、cdn.jsdmirror.com、gh-proxy.org；其中两款来自 github.com、gh-proxy.com 和 unpkg.com |
| 第一次把图片存成印刷厂用的文件：印刷机的颜色配置文件，8.7 MB，下载前不再另外问你 | registry.color.org |
| 同意下载训练器：训练器 | github.com、gh-proxy.org、gh-proxy.com |
| 同意下载训练器：它的 Python | github.com、registry.npmmirror.com、gh-proxy.org、gh-proxy.com |
| 同意下载训练器：它的 Python 包 | files.pythonhosted.org、download.pytorch.org、repo.huaweicloud.com、mirrors.aliyun.com、mirror.sjtu.edu.cn |
| 同意下载训练器：训练用的模型和词表 | modelscope.cn、huggingface.co、hf-mirror.com |

github.com、huggingface.co、hf-mirror.com、modelscope.cn、civitai.com、registry.npmmirror.com 和 mirror.sjtu.edu.cn 会把下载转到别的地址，比如它们自己的存储，画桌会跟过去。这些地方写在 [`nearest.json`](underlight/hub/nearest.json) 里，各个文件自己的地址写在 [`engine.json`](underlight/setup/engine.json)、[`models.json`](underlight/models/models.json)、[`offers.json`](underlight/packs/offers.json)、[`faces.json`](underlight/poster/faces.json)、[`profiles.json`](underlight/export/profiles.json) 和 [`pins.json`](underlight/training/trainers/pins.json) 以及旁边每个训练器的 `about.json`、节点包和训练器的 `wheels.json` 里。

你的浏览器只跟这台电脑上的画桌说话。页面上通往别处的链接，你点了才会打开。

有五样不归上面管：

- **你的 AI。** 你写给它的话，和它看过的每张图片，都会到提供它的公司那里。它也读得到画桌上的内容：你在页面上打的字、每张图的提示词和参数、你的模型和画风的名字和说明，还有出错时页面上写的话。不是在画桌上画的图，文件里附带的提示词和说明要你点了头它才看得到。你用名字说起一个文件时，画桌会在 ComfyUI 的输入文件夹、图片、桌面、下载、文档，以及 OneDrive、Dropbox 和 iCloud 的文件夹里看一遍文件名，只把对得上的告诉它；说起一个文件夹，它只知道里面有几张图。
- **别的设备，如果 ComfyUI 是带着 `--listen` 启动的。** 谁连得上它的地址，谁就能看到画桌、你的图和你的话，能画图，也能改画桌上的东西，比如参数、标记和你存下的设置。别的事，比如下载、安装、叫你的 AI，只能在电脑本机上做。同一台电脑上的反向代理看起来就像本机，从它那里进来的人能做你能做的一切，所以要让它先问密码。
- **ComfyUI 和你自己装的节点包。** 它们要什么，由它们决定。
- **附加件。** 放在 [`addons/`](addons/) 里，平时都关着，要你自己打开。NovelAI 附加件在 NovelAI 的电脑上画图：你按下它的按钮，或者 AI 来问、你点了头，你写的话、设置和你的 NovelAI 密钥就会发到 image.novelai.net，费用由 NovelAI 从你的账号里扣。填密钥、查余额的时候，密钥也会发到那里；每次都会带上这个程序的名字。Midjourney 附加件什么都不发：话由你复制，自己粘到那边。
- **带到另一台电脑上的训练。** 那个文件夹里有你的图片和描述。里面的 `start.sh` 先问一次，再把缺的东西下载到那台电脑上：训练器来自 github.com，模型来自 huggingface.co 或 modelscope.cn，Python 包从那台电脑的 `pip` 设定的地方来。

### 绝不放进来的内容

这个仓库不收个人信息，每次提交都会扫描检查。扫描器在你自己的机器和 CI 里运行，命中的内容不打印，也不外传。贡献者请看 [tools/README.md](tools/README.md#中文)，误报见[第二道扫描：Betterleaks](tools/README.md#第二道扫描betterleaks)，出了事见[万一泄露了](tools/README.md#万一泄露了)。

### 图片怎么进来

只有一页说明或一张卡片离了它就看不懂的时候才放，而且：

- 是画桌自己画的，或者属于公有领域。别人的作品要在 [`underlight/NOTICE`](underlight/NOTICE) 里写明是谁的、从哪来。付费服务画的、有当今真人的，都不放。
- 重新存成 WebP、PNG 或 JPEG，不带任何元数据。还带着的，扫描器会拒绝。
- 放进来之前有人按原大看过：上面没有路径、账号、地址、电脑的名字，也没有浏览器的标签页和书签。
