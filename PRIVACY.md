# Privacy

English | [中文](#中文)

Two things stand here: what the desk sends over the network, and what never goes into this repository.

## What Underlight Sketchiii asks the network for

Drawing happens on your computer, and pictures and words stay there. The desk has no account and counts nothing.
It goes online by itself for the files below, and to ask whether a node pack is still in good standing. What it
sends is a plain request: no name, no token, no cookie, and nothing that says it comes from Underlight. As with
every download, a place sees the internet address that asks and what is asked for.

The files have a first place. While that one is slow, silent or out of reach, the others in its row are asked
too, and the fastest gives the rest. Many are copies kept by universities, companies and volunteers. None of
them is trusted: a file counts only when its SHA-256, or for archives of source code the hash of its contents,
is the one written in this repository.

| When | What | Places |
| --- | --- | --- |
| You press "Install it there" in the installer | ComfyUI, and on Windows 10 the unpacker 7zr | github.com, gh-proxy.org, gh-proxy.com |
| You say yes to a model or a style | the model files | modelscope.cn, huggingface.co, hf-mirror.com, civitai.com, and for one small file github.com, gh-proxy.org, gh-proxy.com |
| You say yes to a node pack | its archive | codeload.github.com, gh-proxy.org, gh-proxy.com, cdn.comfy.org |
| | the Python packages it needs | files.pythonhosted.org, repo.huaweicloud.com, mirrors.aliyun.com, mirror.sjtu.edu.cn |
| You open the list of node packs or start ComfyUI with one from it (once a day at most), or add one | whether a version is still in good standing; the name and version of the pack are sent | api.comfy.org |
| You ask for more typefaces for a title in Chinese, Japanese or Korean, or your AI does and you say yes | the typefaces of that script | raw.githubusercontent.com, cdn.jsdelivr.net, gcore.jsdelivr.net, cdn.jsdmirror.com, gh-proxy.org, and for two of them github.com, gh-proxy.com and unpkg.com |
| You prepare a picture for a print shop for the first time | the colour profile of the printing press, 8.7 MB. You are not asked again before it | registry.color.org |
| You say yes to a trainer | the trainer | github.com, gh-proxy.org, gh-proxy.com |
| | its Python | github.com, registry.npmmirror.com, gh-proxy.org, gh-proxy.com |
| | its Python packages | files.pythonhosted.org, download.pytorch.org, repo.huaweicloud.com, mirrors.aliyun.com, mirror.sjtu.edu.cn |
| | the models and word lists it learns with | modelscope.cn, huggingface.co, hf-mirror.com |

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
  says when something goes wrong. The words inside pictures that were not made on the desk stay here until you say yes. When you speak of a file by
  its name, the desk looks through the file names in ComfyUI's input folder, Pictures, Desktop, Downloads, Documents and your cloud folders, and tells it only those that match;
  of a folder it hears how many pictures lie in it.
- **Other devices, when ComfyUI was started with `--listen`.** Whoever reaches its address sees the desk with your pictures and words, and can
  draw. Everything else on the desk is done at the computer itself. A reverse proxy on the same computer looks like that computer, so whoever comes through it
  may do all that you may: let it ask for a password.
- **ComfyUI and your own node packs.** What they ask for is up to them.
- **Add-ons.** They lie in [`addons/`](addons/) and are off until you switch one on. The NovelAI one draws on NovelAI's
  computers: when you press its button or say yes to your AI, your words, your settings and your NovelAI key go to
  image.novelai.net, and NovelAI charges your account. The key also goes there when you type it in or ask what is
  left of your balance, and each time the name of this program goes along.
  The Midjourney one sends nothing: you copy the words and paste them there.
- **A training you take to another computer.** Its folder holds your pictures and descriptions. Its `start.sh` asks
  once and then loads what is missing onto that computer: the trainer from github.com, models from huggingface.co or
  modelscope.cn, and Python packages from where `pip` is set to look there.

## What this repository never holds

This repository is public, and so is every commit in its history. It holds methods, templates
and generic tools. It never holds anything that identifies a person, a machine or a network.

- IP and MAC addresses, hostnames, tunnel names, domains of private services, private ports.
- Emails, usernames, account handles other than the repo's own, home-directory paths.
- API keys, tokens, cookies, passwords, credential file locations, anything token-shaped.
- Names of private repositories, private tools that reveal infrastructure, personal characters.
- Generated images and videos as they come out of a program. They carry the full workflow in their
  metadata (prompts, paths, model files). Which picture may go in is written [below](#how-a-picture-gets-in).
- Model weights, datasets, ledgers, logs and screenshots of private systems.
- Health or personal details about anyone.

Content that must stay private lives in separate private repositories with their own gates.
Code that is generic by nature (a scanner, a template, an A/B harness with no hostnames) may
move here, after the scan below passes.

## How a picture gets in

Only when a page or a card needs it to be understood, and then:

- It was drawn with the desk itself, or it is in the public domain. A work of somebody else is named with its source in
  [`underlight/NOTICE`](underlight/NOTICE). Nothing made by a paid service, and no real person of today.
- It is saved anew, as WebP, PNG or JPEG, without any metadata. The scanner refuses a picture that still carries some.
- Somebody looks at it at full size first. No path, account, address, name of a computer, browser tab or bookmark is on it.

## How the guard works

[`tools/privacy_scan.py`](tools/privacy_scan.py) is a standard-library Python scanner. It never
prints a matched value; it prints the rule that fired and where.

- Built-in rules in [`tools/privacy_rules.json`](tools/privacy_rules.json) cover LAN and other
  IP addresses, home paths, Windows user paths, emails, token shapes, MAC addresses, tunnel and
  LAN hostnames, embedded generation metadata in images, and undecodable binaries.
- Images and WOFF2 fonts are the only binary files that may go in, and each must be in the format
  its suffix names. A font may carry no metadata or private block. Pixels and the compressed font
  tables, the font's name table among them, are not checked: look at those yourself.
- Your own patterns go in `~/.config/agent-genops/private_rules.json` (same format). That file
  stays on your machine. Set `git config genops.mode maintainer` in your maintainer clone (or set
  `AGENT_GENOPS_REQUIRE_PRIVATE=1`) so the hooks and `./check` fail closed if the private rules
  file is missing, empty, or invalid.
- Git hooks. Each one also runs the Betterleaks wrapper (see the second scan below). Turn them on
  once per clone:
  - `pre-commit` checks your commit identity, the staged files and their names.
  - `commit-msg` checks the message.
  - `pre-push` checks each ref being pushed: the pushed commit and its whole history, every
    historical path, and the target ref name. It only warns when other local refs have findings.
    A push that deletes a remote branch publishes nothing, so the ref name is not checked.
  - In maintainer mode `pre-push` also refuses a remote whose URL is not the registered upstream
    (or the one in `genops.allowedPushUrl`). Contributor mode does not look at the URL.
  - Running `.githooks/pre-push` by hand with no arguments scans the whole history.

```bash
git config core.hooksPath .githooks
```

- Sensitive file paths and ref names that match a rule are replaced with redacted aliases in
  scanner output instead of being printed verbatim. Submodules (`160000`), Git LFS pointers, and
  active `refs/replace/*` entries fail closed.
- CI runs the built-in privacy and Betterleaks scans on every push (branches and tags) and every
  pull request, in jobs separate from the repository's tests. CI never loads maintainer private
  rules.
  - On a push, the scanner, rules and ignore files are the ones in the pushed commit.
  - On a pull request, the scanner, rules, wrapper, template and ignore files are loaded from the
    exact commit of the base branch, never from the pull request. The pull request's own commits
    are then scanned once more with inline allow comments switched off, so a pull request cannot
    exempt its own finding. An exemption that is already in the base branch still applies.
- Commit with a GitHub noreply address; the identity check rejects anything else.
- The hooks and the scanner cover the whole repository, the project folders `underlight/canvas/cwc/`, `lab/rdbg/` and
  `lab/artfetch/` included. Those folders carry no hooks or scanner of their own.

Run daily or pre-release checks from the repository root:

```bash
./check changed
./check release --to origin --ref refs/heads/main --commit <full-sha>
python3 tools/privacy_scan.py --tracked --history
```

`./check release` is read-only and never pushes: it judges the candidate with the checker and
scanners of the remote's current `main` commit and writes a redacted verification snapshot outside
the repository. [AGENTS.md](AGENTS.md) describes the command and its options.

## Second scan: Betterleaks

Two scanners run side by side. `tools/privacy_scan.py` knows this repository's own rules: addresses,
home paths, emails, hostnames, image metadata, and the private patterns on your machine.
[Betterleaks](https://github.com/betterleaks/betterleaks) is an offline secret scanner with a broad
rule set for provider keys and tokens, and it also looks at entropy. Neither replaces the other; a
change must pass both. Betterleaks never prints a value (`--redact`), a finding is one line,
`rule path:line commit`.

[`tools/secret_scan.sh`](tools/secret_scan.sh) wraps it, and the hooks call it after the privacy scan:

| Hook | Runs | Looks at |
| --- | --- | --- |
| `pre-commit` | `sh tools/secret_scan.sh ignore-check --index`, then `staged` | what the next commit adds |
| `commit-msg` | `sh tools/secret_scan.sh ignore-check --index`, then `message` on the text the privacy scan wrote with `--as-committed` | the commit message as it will be stored: every line (`#` lines included), except the comment lines and `-v` diff that git strips after an editor |
| `pre-push` | `sh tools/secret_scan.sh ignore-check <sha>`, then `rev <sha>`, for each pushed ref | the pushed commit and its history, with the commit and tag messages |

Started by hand with no arguments, `pre-push` runs `ignore-check HEAD` and `history` instead, which
covers every commit diff on any ref. [`tools/README.md`](tools/README.md#secret-scan-wrapper) lists
all modes and the exit codes.

Install it once per machine: `brew install betterleaks`, or a release from
https://github.com/betterleaks/betterleaks/releases. Without it on `PATH` the hooks fail (exit 3)
and say so: a guard that skips itself is no guard. CI installs the pinned release 1.10.1, checks its
SHA-256 and runs `sh tools/secret_scan.sh history`; on a pull request it also scans the pull
request's own commits with `range`. A separate job runs all tests of the guard with
`python3 -B -m unittest discover -s tests`, which you can run locally too. Live validation is off,
because it would send candidates to the network, and the repository's own Betterleaks config is not
loaded.

A false positive, checked on 1.10.1:

- Put `betterleaks:allow` (or `gitleaks:allow`) in a comment on the same line. This also works for a
  commit message line.
- Or list its fingerprint, one per line, in `.betterleaksignore` at the repository root. There are
  two forms, both built from the finding line. `path:rule:line` allows that finding in the staged
  files and in every commit of history. `commit:path:rule:line` (the full commit hash from the
  finding line) allows it in that one commit. The file is committed, so the exception is reviewed.
- Content git treats as binary (a NUL byte, non-UTF-8 bytes, a PNG, or `binary` or `-diff` in any
  attributes file git reads) is read again by the wrapper in raw form, with non-printable bytes
  isolated so tokens touching binary bytes are found, and with PNG `tEXt`/`zTXt`/`iTXt` chunks
  decoded. Each finding carries a stable per-file fingerprint (`path:rule:line` or
  `commit:path:rule:line`; decoded PNG text chunks use `path#png-text`). Inline `betterleaks:allow`
  comments do not apply to binary content: allow a false positive through `.betterleaksignore` (or
  `--approve-exemption` in `./check release`).
- Commit objects, tag objects, and direct blob refs carry OID-scoped fingerprints
  (`<oid>:.git/commit:rule:line`, `<oid>:.git/tag:rule:line`, `<oid>:.git/blob:rule:line`); only
  the full OID-scoped form applies. Bare `:rule:line` entries in `.betterleaksignore` are never
  honoured in any mode, and uncommitted commit messages (`secret_scan.sh message`) do not apply
  `.betterleaksignore` (use an inline `betterleaks:allow` comment on the line).
- The three hooks refuse when `.betterleaksignore` or `.gitleaksignore` in the working tree differs
  from the version in the index (`pre-commit`, `commit-msg`) or in the pushed commit (`pre-push`).
  Stage the ignore file together with the change that needs it. The hooks and `./check changed`
  themselves still honour the working-tree ignore file and inline comments.
- An exemption that a change adds itself does not count where it is judged. In CI on a pull request,
  and in `./check release`, the ignore file comes from the trusted base, and the candidate's own
  commits are scanned again with inline allow comments off. The release check scans the commits
  from the remote's current branch (from the trusted baseline for a new branch) to the candidate.
  A maintainer who accepts such a finding passes `--approve-exemption <commit>:<path>:<rule>:<line>`
  once for each finding to `./check release`, and the manifest lists them. Passing the same flags
  again to `--verify-manifest` is required.
- A secret that sits in an already pushed commit message cannot be allowed with a comment. Revoke
  it, then decide with the owner whether history is rewritten.

## If something leaks

Assume a pushed secret is already copied. Revoke or rotate it first, then remove it from the
tree, then decide with the owner whether history needs rewriting. Record the incident with
[`templates/incident-rule.md`](templates/incident-rule.md) and add a rule so the scanner catches
the same shape next time.

---

## 中文

这里写两件事：画桌会往网上发什么，以及什么绝不放进这个仓库。

### Underlight Sketchiii 会向网上要什么

画是在你的电脑上画的，图片和文字都留在本机。画桌没有账号，也不统计任何东西。它自己上网只为下面这些文件，
再就是问一声某个节点包现在有没有问题。发出去的只是一个普通的请求：没有名字，没有令牌，没有 cookie，
也不说明自己是 Underlight。和任何下载一样，对方能看到发出请求的网络地址，以及要的是什么。

文件都有首选的地方。它太慢、不出声或者连不上时，会同时问同一行里的其他地方，剩下的由最快的那个给。
其中不少是大学、公司和志愿者保存的副本。我们不靠信任它们：只有 SHA-256（源代码压缩包则是里面内容的哈希）
和本仓库写明的一致，文件才算数。

| 什么时候 | 要什么 | 向哪里要 |
| --- | --- | --- |
| 在安装窗口里点“就装这儿” | ComfyUI；Windows 10 上还有解压工具 7zr | github.com、gh-proxy.org、gh-proxy.com |
| 同意下载模型或画风 | 模型文件 | modelscope.cn、huggingface.co、hf-mirror.com、civitai.com；有一个小文件来自 github.com、gh-proxy.org、gh-proxy.com |
| 同意添加节点包 | 节点包的压缩包 | codeload.github.com、gh-proxy.org、gh-proxy.com、cdn.comfy.org |
| | 它要用的 Python 包 | files.pythonhosted.org、repo.huaweicloud.com、mirrors.aliyun.com、mirror.sjtu.edu.cn |
| 打开节点包列表，或者带着其中的包启动 ComfyUI（一天最多一次），或者添加节点包 | 这个版本现在有没有问题；会发出节点包的名字和版本 | api.comfy.org |
| 给中文、日文或韩文标题多要几种字体，或者 AI 来要、你点了头 | 那种文字的字体 | raw.githubusercontent.com、cdn.jsdelivr.net、gcore.jsdelivr.net、cdn.jsdmirror.com、gh-proxy.org；其中两款来自 github.com、gh-proxy.com 和 unpkg.com |
| 第一次为印刷厂准备图片 | 印刷机的颜色配置文件，8.7 MB，下载前不再另外问你 | registry.color.org |
| 同意下载训练器 | 训练器 | github.com、gh-proxy.org、gh-proxy.com |
| | 它的 Python | github.com、registry.npmmirror.com、gh-proxy.org、gh-proxy.com |
| | 它的 Python 包 | files.pythonhosted.org、download.pytorch.org、repo.huaweicloud.com、mirrors.aliyun.com、mirror.sjtu.edu.cn |
| | 训练用的模型和词表 | modelscope.cn、huggingface.co、hf-mirror.com |

github.com、huggingface.co、hf-mirror.com、modelscope.cn、civitai.com、registry.npmmirror.com 和 mirror.sjtu.edu.cn 会把下载转到别的地址，比如它们自己的存储，画桌会跟过去。
这些地方写在 [`nearest.json`](underlight/hub/nearest.json) 里，各个文件自己的地址写在
[`engine.json`](underlight/setup/engine.json)、[`models.json`](underlight/models/models.json)、
[`offers.json`](underlight/packs/offers.json)、[`faces.json`](underlight/poster/faces.json)、
[`profiles.json`](underlight/export/profiles.json)、
[`pins.json`](underlight/training/trainers/pins.json)、旁边每个训练器的 `about.json` 以及节点包和训练器的 `wheels.json` 里。

你的浏览器只跟这台电脑上的画桌说话。页面上通往别处的链接，你点了才会打开。

有五样不归上面管：

- **你的 AI。** 你写给它的话，和它看过的每张图片，都会到提供它的公司那里。它也读得到画桌上的画纸：你在页面上打的字、每张图的话和数值、你的模型和风格的名字和说明，
  还有出错时页面上写的话。不是在画桌上画的图，里面写的话要你点了头它才看得到。你用名字说起一个文件时，画桌会在 ComfyUI 的输入文件夹、图片、桌面、下载、文档和你的云盘文件夹里看一遍文件名，
  只把对得上的告诉它；说起一个文件夹，它只知道里面有几张图。
- **别的设备，如果 ComfyUI 是带着 `--listen` 启动的。** 谁连得上它的地址，谁就能看到画桌、你的图和你的话，也能画图。画桌上别的事都要在电脑本机上做。
  同一台电脑上的反向代理看起来就像本机，从它那里进来的人能做你能做的一切，所以要让它先问密码。
- **ComfyUI 和你自己装的节点包。** 它们要什么，由它们决定。
- **附加件。** 放在 [`addons/`](addons/) 里，平时都关着，要你自己打开。NovelAI 附加件在 NovelAI 的电脑上画图：你按下它的按钮，或者 AI 来问、你点了头，
  你写的话、设置和你的 NovelAI 密钥就会发到 image.novelai.net，费用由 NovelAI 从你的账号里扣。填密钥、查余额的时候，
  密钥也会发到那里；每次都会带上这个程序的名字。Midjourney 附加件什么都不发：话由你复制，自己粘到那边。
- **带到另一台电脑上的训练。** 那个文件夹里有你的图片和描述。里面的 `start.sh` 先问一次，再把缺的东西下载到那台电脑上：
  训练器来自 github.com，模型来自 huggingface.co 或 modelscope.cn，Python 包从那台电脑的 `pip` 设定的地方来。

### 绝不放进来的内容

这个仓库是公开的，提交历史也一样公开。这里只放方法、模板和通用工具，不放任何能认出一个人、一台机器或一个网络的东西。

- IP 和 MAC 地址、主机名、隧道名、私有服务的域名、私有端口。
- 邮箱、用户名、除本仓库账号以外的账号名、用户目录路径。
- API key、token、cookie、密码、凭据文件位置，以及一切长得像密钥的字符串。
- 私有仓库的名字、会暴露基础设施的私有工具名、私人角色。
- 从程序里直接拿出来的图片和视频。它们的元数据里带着完整的工作流（提示词、路径、模型文件名）。什么样的图可以进来，见[下面](#图片怎么进来)。
- 模型权重、数据集、账本、日志，以及私有系统的截图。
- 任何人的健康或个人细节。

必须保密的内容放在单独的私有仓库里，由那边自己的闸门把关。天生通用的代码（扫描器、模板、不含主机名的 A/B 测试工具）可以搬过来，前提是先通过下面的扫描。

### 图片怎么进来

只有一页说明或一张卡片离了它就看不懂的时候才放，而且：

- 是画桌自己画的，或者属于公有领域。别人的作品要在 [`underlight/NOTICE`](underlight/NOTICE) 里写明是谁的、从哪来。付费服务画的、有当今真人的，都不放。
- 重新存成 WebP、PNG 或 JPEG，不带任何元数据。还带着的，扫描器会拒绝。
- 放进来之前有人按原大看过：上面没有路径、账号、地址、电脑的名字，也没有浏览器的标签页和书签。

### 防护怎么工作

[`tools/privacy_scan.py`](tools/privacy_scan.py) 是一个只用标准库的 Python 扫描器。它从不打印命中的内容，只报告是哪条规则、在哪个位置。

- 内置规则在 [`tools/privacy_rules.json`](tools/privacy_rules.json)，覆盖局域网和其他 IP 地址、用户目录路径、Windows 用户路径、邮箱、密钥形态、MAC 地址、隧道和局域网主机名、图片里嵌的生成参数，以及无法解码的二进制文件。
- 二进制文件只收图片和 WOFF2 字体，而且内容必须是后缀所说的格式。字体不能带元数据块或私有数据块。像素和字体里压缩的表（包括名称表）不检查，要自己看一眼。
- 你自己的规则写在 `~/.config/agent-genops/private_rules.json`（格式相同），只留在你的机器上。维护者克隆可设置 `git config genops.mode maintainer`（或设置 `AGENT_GENOPS_REQUIRE_PRIVATE=1`），确保私有规则缺失、为空或损坏时 hook 与 `./check` 直接拒绝而不静默降级。
- git hook：每个 hook 还会运行 Betterleaks 包装脚本（见下面的第二道扫描）。每个克隆打开一次即可（命令见上文英文部分）。
  - `pre-commit` 检查提交身份、暂存的文件和它们的路径名。
  - `commit-msg` 检查提交信息。
  - `pre-push` 对每个被推送的 ref 检查：被推送的提交和它的全部历史、每个历史路径，以及目标 ref 名。本地其他 ref 有命中时只告警，不拦。删除远端分支的推送不发布任何内容，所以不检查 ref 名。
  - 维护者模式下，`pre-push` 还会拒绝 URL 不是登记的上游（或 `genops.allowedPushUrl`）的远端；贡献者模式不看 URL。
  - 不带参数手动运行 `.githooks/pre-push` 时，扫描整个历史。
- 命中规则的文件路径名和 ref 名会以脱敏别名输出，不原样打印。未扫描内容的子模块（`160000`）、Git LFS 指针与 `refs/replace/*` 替换引用会默认拒绝。
- CI 在每次 push（全部分支与标签）和每个 pull request 时用内置公开规则跑隐私与 Betterleaks 扫描，扫描 job 与测试 job 分开运行。CI 永远不加载维护者私有规则。
  - push 事件用被推送的提交自己的扫描器、规则和 ignore 文件。
  - pull request 上，扫描器、规则、包装脚本、模板和 ignore 文件从 base 分支的那个提交精确提取，不用 pull request 自己带的版本。然后再把 pull request 自己的提交关掉行内豁免扫一遍，所以 pull request 没法给自己的命中放行。base 分支里已有的豁免照常生效。
- 提交时请用 GitHub 的 noreply 邮箱，身份检查会拒绝其他地址。
- hook 和扫描器管整个仓库，项目文件夹 `underlight/canvas/cwc/`、`lab/rdbg/`、`lab/artfetch/` 也包括在内。这些文件夹自己不带 hook 和扫描器。
- 日常开发在仓库根目录运行 `./check changed`，发布前用 `./check release --to origin --ref refs/heads/main --commit <完整SHA>` 生成脱敏清单（只读、绝不执行推送）。发布检查用远端当前 `main` 提交里的检查器和扫描器来判，用法和选项见 [AGENTS.md](AGENTS.md)。

### 第二道扫描：Betterleaks

两个扫描器并行。`tools/privacy_scan.py` 管本仓库自己的规则：地址、用户目录路径、邮箱、主机名、图片元数据，以及你本机的私有规则。[Betterleaks](https://github.com/betterleaks/betterleaks) 是离线的密钥扫描器，内置覆盖各家服务商密钥和令牌的规则集，也看熵值。两者互不替代，一次改动必须同时通过。Betterleaks 从不打印密钥本身（`--redact`），一条命中就是一行 `规则 路径:行号 提交`。

[`tools/secret_scan.sh`](tools/secret_scan.sh) 包装了它，hook 在隐私扫描之后调用：`pre-commit` 先跑 `ignore-check --index`，再跑 `staged`（这次提交新增的内容）；`commit-msg` 先跑 `ignore-check --index`，再对隐私扫描用 `--as-committed` 写出的内容跑 `message`（提交信息存下来的样子：每一行都算，`#` 开头的也算，只有开了编辑器之后 git 会删掉的注释行和 `-v` 的 diff 不算）；`pre-push` 对每个被推送的 ref 先跑 `ignore-check <sha>`，再跑 `rev <sha>`（被推送的提交和它的历史，加上提交信息和标签信息）。不带参数手动运行 `pre-push` 时，改跑 `ignore-check HEAD` 和 `history`，后者覆盖所有引用上的每个提交 diff。全部模式和退出码见 [`tools/README.md`](tools/README.md#密钥扫描包装脚本)。

每台机器装一次：`brew install betterleaks`，或到 https://github.com/betterleaks/betterleaks/releases 下载。`PATH` 上找不到它时 hook 会失败（退出码 3）并说明原因：找不到工具就放行，等于没有守卫。CI 安装钉死的 1.10.1 发布包，校验 SHA-256，然后跑 `sh tools/secret_scan.sh history`；pull request 上还会用 `range` 扫 pull request 自己的提交。另一个 job 用 `python3 -B -m unittest discover -s tests` 跑防护的全部测试，本地也可以这样跑。在线验证是关着的，因为它会把候选密钥发到外面；仓库自己的 Betterleaks 配置也不会被加载。

误报的放行办法（在 1.10.1 上验证过）：

- 在同一行的注释里写 `betterleaks:allow`（`gitleaks:allow` 也认）。提交信息的行同样适用。
- 或者把指纹逐行写进仓库根目录的 `.betterleaksignore`。有两种写法，都从命中那一行取值：`路径:规则:行号` 对暂存区的文件和历史里的每个提交都放行；`提交:路径:规则:行号`（提交取命中那一行里的完整哈希）只对那一个提交放行。这个文件会被提交，所以例外是过了审的。
- git 当作二进制的内容（含 NUL 字节、非合法 UTF-8 字节、PNG，或 git 读到的任一属性文件里标了 `binary`、`-diff`）会由包装脚本再读一遍：原始字节、把非可打印字节隔离后的视图（捕获紧贴二进制字节的令牌），以及解码后的 PNG `tEXt`/`zTXt`/`iTXt` 文本块。每条命中带稳定的按文件指纹（`路径:规则:行号` 或 `提交:路径:规则:行号`；PNG 解码文本块的路径为 `路径#png-text`）。二进制内容不认行内 `betterleaks:allow` 注释，误报只能写进 `.betterleaksignore`（或在 `./check release` 里用 `--approve-exemption` 批准）。
- 提交对象、标签对象和直接指向 blob 的引用使用带完整对象哈希的指纹（`<oid>:.git/commit:规则:行号`、`<oid>:.git/tag:规则:行号`、`<oid>:.git/blob:规则:行号`），且只认带哈希的写法。任何模式都不认不带路径的 `:规则:行号` 条目；尚未提交的提交信息（`secret_scan.sh message`）不读 `.betterleaksignore`（需要时用同行 `betterleaks:allow` 注释）。
- 工作区里的 `.betterleaksignore` 或 `.gitleaksignore` 和暂存区里的版本（`pre-commit`、`commit-msg`），或被推送提交里的版本（`pre-push`）不一致时，三个 hook 都会拒绝。要把 ignore 文件和需要它的改动一起暂存。hook 和 `./check changed` 自己仍然认工作区里的 ignore 文件和行内豁免。
- 改动自己新加的豁免，在做裁决的地方不算数。pull request 上的 CI 和 `./check release` 的 ignore 文件都取自可信基线，候选自己的提交会关掉行内豁免再扫一遍。发布检查扫的是从远端当前分支（新分支则从可信基线）到候选的那些提交。维护者认可这样的命中时，给 `./check release` 逐条传 `--approve-exemption <提交>:<路径>:<规则>:<行号>`，清单里会列出来；`--verify-manifest` 时必须把同样的参数再传一遍。
- 已经推送出去的提交信息里的密钥无法用注释放行。先吊销，再和仓库主人商量要不要改写历史。

### 万一泄露了

推送出去的密钥，默认已经被人拷走了。先吊销或更换，再从文件里删掉，然后和仓库主人商量要不要改写历史。用 [`templates/incident-rule.md`](templates/incident-rule.md) 记下这次事故，并补一条规则，让扫描器下次能抓住同样的形态。
