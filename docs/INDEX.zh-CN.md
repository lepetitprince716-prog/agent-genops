# 仓库索引

[English](INDEX.md) · 中文

仓库里的所有东西，按文件夹列出。第一次来，先看 [README](../README.zh-CN.md)。

| 板块 | 是什么 | 在哪 | 从这里读起 |
|---|---|---|---|
| underlight | Underlight Sketchiii，在 ComfyUI 上画图的桌子，带安装程序和技能；模型清单也在这里，别处都读它 | `underlight/` | [README](../README.zh-CN.md)，另有 [English](../README.md)、[繁體中文](../README.zh-TW.md)、[日本語](../README.ja.md)、[한국어](../README.ko.md) |
| 附加件 | 给画桌用的 NovelAI 和 Midjourney，要自己打开才有 | `addons/` | [addons/README.md](../addons/README.md) |
| comfyui | ComfyUI 日常：查服务和工作流、解释报错、起步参数、出图、扫参、局部重画 | `comfyui/` | [comfyui/README.zh-CN.md](../comfyui/README.zh-CN.md) |
| prompt-qa | 按模型家族的读法写提示词并检查；成图审图表；盲选两图对比 | `prompt-qa/` | [prompt-qa/README.zh-CN.md](../prompt-qa/README.zh-CN.md) |
| hardware | 这台电脑能跑哪些模型，以及每个要下载的文件 | `hardware/` | [hardware/README.zh-CN.md](../hardware/README.zh-CN.md) |
| midjourney | 离线检查 Midjourney 提示词，批量生成编号联系表，只下载选中的图 | `midjourney/` | [midjourney/README.zh-CN.md](../midjourney/README.zh-CN.md) |
| lab | agent-genops 工作方法；artfetch、gpt-curator、rdbg、测速和训练集脚本、测速数据 | `lab/` | [lab/README.zh-CN.md](../lab/README.zh-CN.md) |
| 说明书 | 完整的方法：24 条规则、架构、派工、出图纪律、调试、性能、库存、记忆 | `docs/zh/`、`docs/en/` | [理念](zh/00-philosophy.md) |
| 插件 | 一个市场里三个 Claude Code 插件：画桌的技能、不含 midjourney 的工具箱、单独的 comfyui 技能 | `.claude-plugin/`、`underlight/.claude-plugin/`、`comfyui/.claude-plugin/` | [README](../README.zh-CN.md#安装工具箱) |
| 模板与工作流 | 任务包、交接、模型卡等表单；分档 subagent；三张标准 SDXL 工作流 | `templates/`、`workflows/` | [templates/README.md](../templates/README.md) |
| 伴生节点 | 可直接克隆进 `ComfyUI/custom_nodes/` 的独立自定义节点仓 | 外部独立仓 | [伴生 ComfyUI 节点](#伴生-comfyui-节点) |
| 护栏 | 隐私扫描、密钥扫描、工作流白名单、发布前核验、git hook、CI | `tools/`、`.githooks/`、`check`、`tests/`、`.github/workflows/` | [tools/README.md](../tools/README.md#中文)、[AGENTS.md](../AGENTS.md) |

## 技能

一共九个技能：三个属于 `underlight/` 的画桌，六个在工具箱里。comfyui、prompt-qa、hardware、midjourney 里的技能写给所有 agent，Flash 性价比模型也算在内：每个技能都有硬规定，配一个脚本，检查由脚本来做，最后给出完整的下一步命令。prompt-check、image-qa 和 model-picker 要读旁边的 comfyui 技能，所以得并排安装。midjourney 要装 Bun，还要操作已登录的浏览器，所以不在插件里，按它自己的说明安装。lab 里的那个技能默认你用的是强模型。

| 技能 | 管什么 | 在哪 |
|---|---|---|
| [underlight](../underlight/skills/underlight/SKILL.md) | 用画桌出图、改图，从第一天到出毛病怎么修 | `underlight/skills/underlight/` |
| [picture-prompt](../underlight/skills/picture-prompt/SKILL.md) | 把点子写成画桌上那些模型读得懂的话 | `underlight/skills/picture-prompt/` |
| [comfyui](../comfyui/skills/comfyui/SKILL.md) | 查服务和工作流，93 种已知报错和修法，71 个模型家族的起步参数，出图、扫参和按点重画 | `comfyui/skills/comfyui/` |
| [prompt-check](../prompt-qa/skills/prompt-check/SKILL.md) | 出图前用脚本检查写好的提示词，每个模型家族各有规则 | `prompt-qa/skills/prompt-check/` |
| [image-qa](../prompt-qa/skills/image-qa/SKILL.md) | 一张审图表，用户点哪儿要重画，就生成对应的重画命令 | `prompt-qa/skills/image-qa/` |
| [model-picker](../hardware/skills/model-picker/SKILL.md) | 按显存和内存挑出装得下的二次元、通用和改图模型 | `hardware/skills/model-picker/` |
| [midjourney](../midjourney/skills/midjourney/SKILL.md) | 离线检查提示词，按节奏分批提交并拼出编号联系表，只取选中的 4K 图 | `midjourney/skills/midjourney/` |
| [agent-genops](../lab/skills/agent-genops/SKILL.md) | 工作方法：角色、循环、硬规则、派工分档、何时停下问人 | `lab/skills/agent-genops/` |
| [lora-training](../underlight/skills/lora-training/SKILL.md) | 一颗 LoRA 从选材到发布：各阶段、检查、盲评、判定，以及需要人看的两处 | `underlight/skills/lora-training/` |

agent-genops 技能启动时先读本机的 `~/.config/agent-genops/LOCAL.md`，模板是 [LOCAL.example.md](../templates/LOCAL.example.md)。

说明书里提到的路由器、模型索引和账本不在这个仓库里。只有一个普通 ComfyUI 时，用 `GET /queue` 探机器，`POST /prompt` 出图，`GET /history/<id>` 取结果；也可以交给 [`comfy.py`](../comfyui/README.zh-CN.md)：`queue`、`run`，以及查文件名的 `models --find 文字`。其余的角色用什么代替，见 [SKILL.md](../lab/skills/agent-genops/SKILL.md) 的角色表。

说明书和 agent-genops 的参考篇目对应，改一边时另一边也要看一眼。

| 说明书 | skill 参考 |
|---|---|
| 理念 | SKILL.md 的硬规则 |
| 架构 | `architecture.md` |
| 派工 | `dispatch.md` |
| 模型上线 | `model-bringup.md` |
| 调试 | `debug.md`、`windows-gpu-box.md` |
| 出图纪律 | `render-discipline.md` |
| 性能 | `perf-ab.md` |
| 库存管理 | `inventory.md` |
| 服务分工 | `providers.md` |
| 提示词与评审 | `prompt-rules.md`、`review-loop.md` |
| 安全与隐私 | `safety.md` |
| 记忆与交接 | `continuity.md` |
| 环境、教训 | 无单独对应；术语表 `glossary.md` 只在 skill 里 |

## 说明书

中英各 14 篇，内容对应，中文单独写成。先读理念，再按自己的环境挑着读。

| 页面 | 讲什么 |
|---|---|
| [理念](zh/00-philosophy.md) | 24 条工作规则，分六组，附来由 |
| [架构](zh/01-architecture.md) | 控制面和执行面怎么接起来 |
| [环境](zh/02-environment.md) | 机器分哪几种角色，什么跑在哪，自己的机器要先记下什么 |
| [派工](zh/03-dispatch.md) | 什么活交给哪一档模型，任务包怎么写，结果怎么验收 |
| [模型上线](zh/04-model-bringup.md) | 新模型或新运行时，从下载到给出结论 |
| [调试](zh/05-debugging.md) | 症状、可能原因、先查什么，远程 Windows 的坑 |
| [出图纪律](zh/06-render-discipline.md) | smoke、输出隔离、队列、GPU 礼仪、清理 |
| [性能](zh/07-performance.md) | A/B 方法、方差、量化和蒸馏的结论 |
| [库存管理](zh/08-inventory.md) | 模型、LoRA、配方、输出、归档、账本 |
| [服务分工](zh/09-providers.md) | 本地机器、NovelAI、Midjourney、Civitai、GPT Image 怎么选 |
| [提示词与评审](zh/10-prompting-and-review.md) | 各模型的提示词规则、委托写提示词、审美判断 |
| [安全与隐私](zh/11-safety-and-privacy.md) | 出网管控、闸门、密钥、公开和私有的分界 |
| [记忆与交接](zh/12-continuity.md) | 记忆文件、状态快照、交接、任务库 |
| [教训](zh/13-lessons.md) | 出过的事故，以及它们变成了哪条规则 |

每个任务都走同一个循环：受理、盘点、计划、探测、smoke、运行、验收、记录、清理。每一步的停止条件在 [SKILL.md](../lab/skills/agent-genops/SKILL.md) 的循环表里。

## 模板与工作流

[templates/](../templates/README.md) 里是复制后填空即用的表单：任务包、交接、记忆条目、出图单、smoke 核对、模型卡、A/B 记录、提示词规则本、事故转规则、`LOCAL.example.md`、`fleet.example.yaml`。

`templates/agents/` 是派工分档对应的七个 worker 角色，从 `haiku-worker` 到 `fact-checker`。每个文件上面是 Claude Code 的 front matter，下面是哪家 agent 都能用的正文指令。用 Claude Code 时复制到 `~/.claude/agents/`，插件不会自动安装；用别的 agent 时，按[那里的 README](../templates/agents/README.md) 给每个角色配模型大小、推理强度和权限。

[workflows/](../workflows/README.md) 是三张最小的 SDXL 工作流：文生图、高清修复、双可选 LoRA。每个目录含手写输入图、`cwc compile` 生成的画布 `*.ui.json` 与 API 版 `*.api.json`，以及写明模型来源、许可和参数的 README。每个文件都要过 `tools/workflow_policy.py` 的白名单。这个目录留在根目录，因为发布检查的工作流白名单只认这里。

## 工具

每个工具有自己的 README 和测试，放在它服务的模块里，彼此不互相调用。护栏覆盖它们的目录。

| 工具 | 模块 | 做什么 | 读起 |
|---|---|---|---|
| `visual-2afc-eye` | prompt-qa | 盲选两图对比，最后给 Bradley-Terry 排名 | [README](../prompt-qa/visual-2afc-eye/README.md) |
| `cwc` | underlight | 把 ComfyUI API 图编译成分组、排版、原生 reroute 走线的画布，并验证导出结果与输入等价 | [README](../underlight/canvas/cwc/README.zh-CN.md)、[ARCHITECTURE](../underlight/canvas/cwc/docs/ARCHITECTURE.md) |
| `artfetch` | lab | 多来源检索插画，按完成度过滤，跨平台去重，整理成 1536 px JPEG 数据集 | [README](../lab/artfetch/README.md) |
| `gpt-curator` | lab | 用视觉模型筛图片数据集，本地台账可断点续跑 | [README](../lab/gpt-curator/README.md) |
| `perf` | lab | 测速脚本：ComfyUI 交替 A/B、GPU 内核分类、矩阵乘探针、只读 safetensors 加载 | [README](../lab/perf/README.md#中文) |
| `training` | lab | 训练集门禁、带语义去重的图库、Civitai 页面检查 | [README](../lab/training/README.md#中文) |
| `rdbg` | lab | 经系统 `ssh` 在 Windows 主机上跑 PowerShell，不受本地引号和命令行长度影响 | [README](../lab/rdbg/README.md) |

`cwc` 的流水线有两条入口：手写输入图走 normalize、instantiate，已有画布或 PNG 走 ingest，汇合后经过 annotate、layout、route、notes、verify、emit，每一步对应 `underlight/canvas/cwc/` 下一个目录。`underlight/canvas/cwc/tools/oracle/` 用真实 ComfyUI 前端测量节点尺寸和导出结果，作为测试基准；`underlight/canvas/cwc/showcase/` 有三张教学示例；`underlight/canvas/cwc/skills/` 是教 agent 写 API 图的 skill。

## 伴生 ComfyUI 节点

ComfyUI 自定义节点包保留在各自独立的公开仓库里，不作为子目录塞进本仓，这样仓库根目录直接对应 `ComfyUI/custom_nodes/<pack>/`，也避免把 PyTorch / ComfyUI 依赖带入本仓的 CI。

| 仓库 | 做什么 | Agent / 命令行入口 |
|---|---|---|
| [comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft) | 面向 Anima（28-block）的本地盲盒草图模式：多提示词 `micro_batch=4` 合批、单旋钮 `0–100` 混沌度、四类 LoRA 分组合批、独立 32 格全屏渐进预览墙、严格/创意双档高清还原 | `scripts/draft_cli.py`（`deal`、`draft`、`enhance`） |
| [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel) | 通过复用引导与线性外推跳步减少 MOSS-Image DiT 前向次数（`fast`、50 步 Base `fast_50` 2.05×、`refine` 预设），并附带零提交瘦身 Qwen3.5-9B 文本编码器加载器（`Row-W8A16` 7.94 GB / `W4A8` 4.93 GB） | MODEL 加速节点 + Slim CLIP 加载节点 + API/UI 双段工作流 |

## 护栏

| 部件 | 作用 |
|---|---|
| [privacy_scan.py](../tools/privacy_scan.py) | 扫局域网地址、家目录路径、邮箱、token 形状和出图元数据；私有规则放在仓库外 |
| `tools/secret_scan.sh` | 第二道密钥扫描，包装 Betterleaks |
| [workflow_policy.py](../tools/workflow_policy.py) | `workflows/` 白名单：只许登记过的文件、节点和模型名 |
| `check` | `./check changed` 平时用，扫改动并按路径选测试；`./check release` 由维护者在推送前跑，只读 |
| `.githooks/` | pre-commit、commit-msg、pre-push；克隆后运行 `git config core.hooksPath .githooks` 打开 |
| `tests/` | 护栏自身的测试 |
| `.github/workflows/` | `privacy.yml` 在每次推送和 pull request 都跑；各模块和工具的 CI 在推送到 `main` 和 pull request 且各自目录改动时跑；`cwc-sweeps.yml` 手动触发 |

## 怎么串起来

想在自己电脑上画图，有 `underlight/` 就够了。其余部分给用 agent 管出图的人：说明书写给人，技能写给 agent。comfyui、prompt-qa、hardware 覆盖 ComfyUI 周围的日常循环：挑一个装得下的模型、写提示词、查服务和工作流、出图、看图、把坏的地方重画。lab 放这套循环背后的方法，以及需要强模型的活：上线新模型、做数据集、测速。

agent-genops 技能读 `LOCAL.md` 认识这台机器，派工时用 `templates/` 的任务包和 subagent，出图时用 `workflows/` 的标准图。`cwc` 把 agent 写的 API 图变成人看得懂的画布，`workflows/` 就是它的产物；`rdbg` 对付[调试](zh/05-debugging.md)篇里远程 Windows 出图机的 PowerShell 问题；`artfetch` 和 `gpt-curator` 为 lora-training 那条 LoRA 产线准备训练集。

护栏覆盖所有目录，每次提交和推送都要过一遍。

## 从哪开始

| 想做的事 | 从这里开始 |
|---|---|
| 在自己电脑上画图 | [README](../README.zh-CN.md#开始) |
| 让 AI 来装画桌 | [INSTALL](../underlight/INSTALL.md) |
| 只拿画桌的一样，换模型或训练器 | [underlight/README.md](../underlight/README.md) |
| 在画桌上接着开发 | [underlight/ARCHITECTURE.md](../underlight/ARCHITECTURE.md) |
| 看什么会离开电脑 | [PRIVACY](../PRIVACY.md#underlight-sketchiii-会向网上要什么) |
| 看哪些东西来自别人、是什么许可证 | [NOTICE](../NOTICE)、[underlight/NOTICE](../underlight/NOTICE) |
| 让 ComfyUI 一直能用 | [comfyui](../comfyui/README.zh-CN.md) |
| 给某个模型家族写提示词 | 先看 [picture-prompt](../underlight/skills/picture-prompt/SKILL.md)，写完用 [prompt-check](../prompt-qa/README.zh-CN.md#prompt-check) 检查 |
| 检查成图、重画局部 | [image-qa](../prompt-qa/README.zh-CN.md#image-qa) |
| 按显卡挑模型 | [hardware](../hardware/README.zh-CN.md) |
| 用 Midjourney 出图 | [midjourney](../midjourney/README.zh-CN.md) |
| 训练一颗 LoRA | [lora-training](../underlight/skills/lora-training/SKILL.md) |
| 弄懂这套方法 | [理念](zh/00-philosophy.md)，再看 [README 里的模块](../README.zh-CN.md#模块) |
| 让自己的 agent 用上 | [README](../README.zh-CN.md#安装工具箱)，用 agent-genops 的话再填 `LOCAL.md` |
| 配分档 worker | [templates/agents/](../templates/agents/README.md)，配合[派工](zh/03-dispatch.md) |
| 直接拖进 ComfyUI 出图 | `workflows/` 里的 `*.ui.json` |
| 把 API 图变成整齐画布 | [cwc 教程](../underlight/canvas/cwc/showcase/README.zh-CN.md) |
| 比两张图谱谁快 | [lab/perf](../lab/perf/README.md#中文)，配合[性能](zh/07-performance.md) |
| 排查远程 Windows 机器 | [rdbg](../lab/rdbg/README.md)，配合[调试](zh/05-debugging.md) |
| 准备训练图 | [artfetch](../lab/artfetch/README.md)，再用 [gpt-curator](../lab/gpt-curator/README.md) 筛，最后过 [lab/training](../lab/training/README.md#中文) 的门禁 |
| 在 ComfyUI 里跑 32 格 Anima 盲盒草图 | [comfyui-blindbox-draft](https://github.com/lepetitprince716-prog/comfyui-blindbox-draft) |
| 给 ComfyUI 的 MOSS-Image 采样提速 | [comfyui-moss-accel](https://github.com/lepetitprince716-prog/comfyui-moss-accel) |
| 提交改动 | 打开 hook，运行 `./check changed`，见 [CONTRIBUTING](../.github/CONTRIBUTING.md) |
| 发布前核验 | [AGENTS.md](../AGENTS.md) 里的 `./check release` |
| 查改了什么 | [CHANGELOG](../CHANGELOG.md) |

README 里的入门包（`comfy_sweep.py`、两张 moss 工作流、`comfyui-zero-node-pilot` skill）从 [v0.1.0 发布页](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)下载，不在源码目录里。
