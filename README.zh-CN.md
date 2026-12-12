<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="assets/banner-zh-narrow-dark.svg">
  <source media="(max-width: 600px)" srcset="assets/banner-zh-narrow-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-zh-dark.svg">
  <img alt="Agent GenOps：以 Agent 平台为中心的本地生成模型工程套件与实战手册" src="assets/banner-zh-light.svg" width="880">
</picture>

<br>

**以 Agent 平台为中心的本地生成模型工程套件与实战手册**

[English](README.md) · **简体中文**

<a href="#工程套件">工程套件</a> · <a href="#快速上手">快速上手</a> · <a href="#架构与执行闭环">架构与闭环</a> · <a href="#实战手册">实战手册</a> · <a href="#仓库治理与许可">治理与许可</a>

<br>

<a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-1f2328?style=flat-square"></a>
<a href="README.md"><img alt="双语文档：EN / 中文" src="https://img.shields.io/badge/docs-EN%20%7C%20%E4%B8%AD%E6%96%87-e8590c?style=flat-square"></a>
<a href="https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0"><img alt="入门包 v0.1.0" src="https://img.shields.io/badge/starter_pack-v0.1.0-0f766e?style=flat-square"></a>
<img alt="更新于 2026 年 12 月" src="https://img.shields.io/badge/updated-2026--12-1f2328?style=flat-square">

</div>

<br>

> **Agent 负责规划、派工、验收和记录；ComfyUI 和云服务只负责出图。**
>
> 仓库沉淀自一套真实生产环境——笔记本跑编码 Agent，统筹多台本地显卡机与云端后端——涵盖 **7 个独立工程工具**、**2 套伴生 ComfyUI 节点包**、**零插件入门包**、可一键加载的 **Agent Skill**，以及保留实测数据与事故日期的 **14 章实战手册**。

---

## 工程套件

七个自包含工程项目各自独立维护 README、测试套件与构建入口：

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="lab/artfetch/README.md"><b><code>artfetch</code></b></a> &nbsp;<sub><code>Rust · CLI</code></sub><br><br>
      13 渠道插画发现与完成度过滤、裁切感知作品族聚类、可验证 S3 数据集冻结，以及支持 Gemini 与 OpenRouter 的 <b>纯 SFW Decision API 视觉初筛</b>（<code>triage</code> + 离线 <code>stage --decision-json</code>）。
    </td>
    <td width="50%" valign="top">
      <a href="lab/cwc/README.md"><b><code>cwc</code></b></a> &nbsp;<sub><code>Python · Compiler</code></sub><br><br>
      把 ComfyUI API 图编译成整洁的原生画布工作流：自动分组、预设排版、转接点走线，并做回环校验，确保导出的提示词与编译前完全一致。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="comfyui/workbench/README.md"><b><code>workbench</code></b></a> &nbsp;<sub><code>ComfyUI · 18 引擎</code></sub><br><br>
      零卡顿 18 架构 ComfyUI <code>0.4</code> 超级工作台（涵盖 SDXL、Flux 1/2/3、Anima、MOSS-Image、Qwen-Image 2.1、MiniMax-H3、HiDream 等 300+ 节点），以单层原生 Subgraph 压缩至 ~47 个顶层模块。
    </td>
    <td width="50%" valign="top">
      <a href="comfyui/canvas-turbo/README.md"><b><code>canvas-turbo</code></b></a> &nbsp;<sub><code>Frontend · 防卡顿</code></sub><br><br>
      面向 200–500+ 节点巨型工作流的零依赖 ComfyUI 前端防卡顿扩展与惰性/显存节点包：缩放自适应 LOD、离屏 Vue Nodes 2.0 DOM 冻结、预览纹理 LRU 限额与实时 HUD 诊断。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="prompt-qa/visual-2afc-eye/README.md"><b><code>visual-2afc-eye</code></b></a> &nbsp;<sub><code>Web · Pure NumPy</code></sub><br><br>
      轻量键盘驱动 2AFC 盲评视觉对照界面，内置去元数据无损 PNG 打包与纯 NumPy Bradley-Terry 排序拟合，专治模型与 LoRA 盲测。
    </td>
    <td width="50%" valign="top">
      <a href="lab/rdbg/README.md"><b><code>rdbg</code></b></a> &nbsp;<sub><code>Rust · SSH</code></sub><br><br>
      单二进制 Rust 命令行工具，复用本机 OpenSSH 配置在远程 Windows 渲染机上直接运行 PowerShell 脚本，返回干净退出码，彻底告别多层引号转义地狱。
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <a href="lab/gpt-curator/README.md"><b><code>gpt-curator</code></b></a> &nbsp;<sub><code>Python · 视觉精选</code></sub><br><br>
      Fail-closed 纯 SFW 图像数据集精选 CLI：确定性像素与 dHash 预筛、断点续跑并发 Codex 多模态九宫格初筛与原像素深审、内容寻址 SQLite 永久隔离台账、整体池级审计（OKLab 亮度分布 + 总览板）以及原子 SHA-256 数据集冻结。
    </td>
  </tr>
</table>

### 伴生 ComfyUI 自定义节点包

两套独立公开仓库，可直接 `git clone` 进 `ComfyUI/custom_nodes/` 使用：

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="https://github.com/lepetitprince716-prog/comfyui-blindbox-draft"><b><code>comfyui-blindbox-draft</code></b></a> &nbsp;<sub><code>Apache-2.0</code></sub><br><br>
      面向 Anima（28-block）的本地盲盒草图模式：真多提示词 <code>micro_batch=4</code> 合批、单旋钮 <code>0–100</code> 混沌度、四类 LoRA 分组合批、参数解耦 32 格渐进预览墙、严格/创意双档高清还原与无头 <code>draft_cli.py</code>。
    </td>
    <td width="50%" valign="top">
      <a href="https://github.com/lepetitprince716-prog/comfyui-moss-accel"><b><code>comfyui-moss-accel</code></b></a> &nbsp;<sub><code>Apache-2.0</code></sub><br><br>
      零依赖 MOSS-Image 消费级加速套件：DiT 跳步与引导复用（<code>fast</code> + <code>refine</code> 及 50 步 Base 专用 <code>fast_50</code> 2.05× 提速，4060 Ti 16 GB 约 36 秒两遍出 2MP）+ 瘦身 Qwen3.5-9B 加载器（<code>Row-W8A16</code> 7.94 GB / <code>W4A8</code> 4.93 GB）。
    </td>
  </tr>
</table>

---

## 快速上手

### 1. 零插件 ComfyUI 入门工作流包 (`v0.1.0`)

想直接拖进 ComfyUI（`>= 0.42`，`100%` 原生内置节点）开箱出图，或用零 `pip` 依赖脚本自动扫参测锐度？无需克隆整仓：

- **一键直连下载（`~568 KB`）**：**[`agent-comfyui-starter-v0.1.0.zip`](https://github.com/lepetitprince716-prog/agent-genops/releases/download/v0.1.0/agent-comfyui-starter-v0.1.0.zip)** · [发行说明](https://github.com/lepetitprince716-prog/agent-genops/releases/tag/v0.1.0)
- **内置清单**：`cwc` 编译原生分组画布（`01-moss-fast12-hires-20s`、`02-moss-style-lora-ab` 支持 `Ctrl+B` 旁路对比 + `.svg` 预览）、`comfy_sweep.py`（`probe` / `smoke` / `sweep` / 纯标准库二维拉普拉斯 `metrics`），以及 `skills/comfyui-zero-node-pilot/SKILL.md`。
- **配套开源权重与基础工作流**：免费 SFW 模型主页 **[civitai.com/user/lepetitprince716355](https://civitai.com/user/lepetitprince716355)**（`#3063613` Fast-12 OPD、`#3061816` IceBrush），仓库 [`workflows/`](workflows/) 另附最小 SDXL 标准画布。

```bash
unzip agent-comfyui-starter-v0.1.0.zip && cd agent-comfyui-starter
python3 comfy_sweep.py probe --url http://127.0.0.1:8188
python3 comfy_sweep.py smoke workflows/compiled/01-moss-fast12-hires-20s.api.json
```

### 2. 安装 Agent Skill

[`lab/skills/agent-genops/`](lab/skills/agent-genops/) 让任意编码 Agent 按需加载同一套规则、角色与参考文档。

**Claude Code（插件市场直装）：**

```text
/plugin marketplace add lepetitprince716-prog/agent-genops
/plugin install agent-genops@agent-genops
```

装好后把 [`templates/LOCAL.example.md`](templates/LOCAL.example.md) 复制到 `~/.config/agent-genops/LOCAL.md`（仅留本机），按需把 [`templates/agents/`](templates/agents/) 复制到 `~/.claude/agents/`，然后试一句：
*「用 agent-genops 给我 http://127.0.0.1:8188 上的 ComfyUI 规划一次 smoke 出图。」*

<details>
<summary><b>Codex、Cursor、Grok Build 与本地软链安装</b></summary>

<br>

```bash
git clone https://github.com/lepetitprince716-prog/agent-genops.git ~/agent-genops
mkdir -p ~/.claude/skills
ln -s ~/agent-genops/skills/agent-genops ~/.claude/skills/agent-genops
```

| Agent | Skill 目录 |
| :--- | :--- |
| **Claude Code** | `~/.claude/skills/` *(或项目内 `.claude/skills/`)* |
| **Codex** | `~/.agents/skills/` *(或项目内 `.agents/skills/`)* |
| **Cursor** | `~/.cursor/skills/` 或 `~/.agents/skills/` |
| **Grok Build** | `~/.grok/skills/` *(或项目内 `.grok/skills/`)* |

非 Claude 平台的模型档位映射见 [`templates/agents/README.md`](templates/agents/README.md)。

</details>

---

## 架构与执行闭环

<p align="center">
  <a href="assets/architecture-zh-light.svg">
    <picture>
      <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="assets/architecture-zh-narrow-dark.svg">
      <source media="(max-width: 600px)" srcset="assets/architecture-zh-narrow-light.svg">
      <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-zh-dark.svg">
      <img alt="控制面在控制机上，经薄入口层统管所有本地显卡机与云端执行面" src="assets/architecture-zh-light.svg" width="880">
    </picture>
  </a>
</p>

大多数生图 Agent 工具要么嵌在 ComfyUI 内部，要么作为桥接挂在旁边。**Agent GenOps 把 Agent 平台架在所有后端之上**——规划、派工、预算、磁盘产物验收与跨会话记忆留在控制面，每台本地显卡机或云端 API 都是可替换的执行器。

| Agent 所处位置 | 能力边界 |
| :--- | :--- |
| **在 ComfyUI 里面** *(copilot 面板、图内 LLM 节点)* | 协助搭建或修改单张画布 |
| **在 ComfyUI 旁边** *(MCP 服务、HTTP 桥接)* | 提交工作流、列模型、拉取输出 |
| **在所有后端之上** *(本仓库)* | 跨本地机器与云服务路由任务、按档位委派低成本模型、守预算、验落盘字节、沉淀长期记忆 |

<br>

<p align="center">
  <a href="assets/loop-zh-light.svg">
    <picture>
      <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="assets/loop-zh-narrow-dark.svg">
      <source media="(max-width: 600px)" srcset="assets/loop-zh-narrow-light.svg">
      <source media="(prefers-color-scheme: dark)" srcset="assets/loop-zh-dark.svg">
      <img alt="九步闭环：受理、盘点、计划、探测、smoke、运行、验收、记录、清理" src="assets/loop-zh-light.svg" width="880">
    </picture>
  </a>
</p>

无论是一张测试图，还是上线一个新 DiT 架构，都走同一条九步闭环：

> **`01 受理`** *(证明什么)* → **`02 盘点`** *(现有资产)* → **`03 计划`** *(先打印再跑)* → **`04 探测`** *(空闲且有模型)* → **`05 smoke`** *(先跑 1 张)* → **`06 运行`** *(按单隔离落盘)* → **`07 验收`** *(核对真实产物)* → **`08 记录`** *(账本与模型卡)* → **`09 清理`** *(回收测试废图)*

### 24 条规则背后的五条公理

1. **Agent 统筹，后端只出图。** 规划、派工、预算与记忆全部留在控制面。
2. **活机器与磁盘字节才是真相。** 文档、退出码和 worker 自述都只是待核实的说法。
3. **显卡时间、付费额度与人的注意力最稀缺。** 一切调度围绕节省这三样展开。
4. **机器负责淘汰，审美由人定夺。** 自动化只做初筛，绝不代人拍板最终品味。
5. **实测、假设与未验证项必须分清。** 留下带日期的教训，清掉用完的测试图。

完整查阅 **[24 条规则](docs/zh/00-philosophy.md)**：
[一、工作放在哪里](docs/zh/00-philosophy.md#一工作放在哪里)（1–4）·
[二、真相与证据](docs/zh/00-philosophy.md#二真相与证据)（5–8）·
[三、稀缺资源](docs/zh/00-philosophy.md#三稀缺资源)（9–13）·
[四、agent 与派工](docs/zh/00-philosophy.md#四agent-与派工)（14–17）·
[五、记忆与诚实](docs/zh/00-philosophy.md#五记忆与诚实)（18–21）·
[六、创作](docs/zh/00-philosophy.md#六创作)（22–24）。

---

## 实战手册

建议先读[理念](docs/zh/00-philosophy.md)，再按你的硬件环境选一条路线往下读，或直达[文档总索引](docs/INDEX.zh-CN.md)。

| 你的环境 | 推荐阅读路线 |
| :--- | :--- |
| **本机单张显卡** | [出图纪律](docs/zh/06-render-discipline.md) · [调试](docs/zh/05-debugging.md) · [模型上线](docs/zh/04-model-bringup.md) · [性能](docs/zh/07-performance.md) |
| **只用云端服务** | [服务分工](docs/zh/09-providers.md) · [提示词与评审](docs/zh/10-prompting-and-review.md) · [库存管理](docs/zh/08-inventory.md) |
| **多台机器、多个 Agent** | [架构](docs/zh/01-architecture.md) · [环境](docs/zh/02-environment.md) · [派工](docs/zh/03-dispatch.md) · [记忆与交接](docs/zh/12-continuity.md) |

<details>
<summary><b>展开全部 14 章目录、模板与辅助工具</b></summary>

<br>

| 章节 | 回答什么问题 |
| :--- | :--- |
| [00 · 理念](docs/zh/00-philosophy.md) | 24 条工作规则及其背后原因 |
| [01 · 架构](docs/zh/01-architecture.md) | 控制面与执行面如何衔接 |
| [02 · 环境](docs/zh/02-environment.md) | 参考硬件拓扑与任务落点 |
| [03 · 派工](docs/zh/03-dispatch.md) | 模型分档、任务包与验收标准 |
| [04 · 模型上线](docs/zh/04-model-bringup.md) | 接入新模型或运行时：从下载到定论 |
| [05 · 调试](docs/zh/05-debugging.md) | 症状 → 根因 → 首查项；远程 Windows 坑位 |
| [06 · 出图纪律](docs/zh/06-render-discipline.md) | smoke、隔离落盘、队列、GPU 礼仪与清理 |
| [07 · 性能](docs/zh/07-performance.md) | A/B 测速、方差控制、量化与蒸馏结论 |
| [08 · 库存管理](docs/zh/08-inventory.md) | 模型、LoRA、配方、产物、归档与账本 |
| [09 · 服务分工](docs/zh/09-providers.md) | 本地机器、NovelAI、Midjourney、Civitai、GPT Image |
| [10 · 提示词与评审](docs/zh/10-prompting-and-review.md) | 各底模提示词规范、委托写词与审美账本 |
| [11 · 安全与隐私](docs/zh/11-safety-and-privacy.md) | 受管出网、闸门、密钥与公私分离 |
| [12 · 记忆与交接](docs/zh/12-continuity.md) | 记忆文件、状态快照、交接与任务库 |
| [13 · 教训](docs/zh/13-lessons.md) | 带日期的真实事故及由此定下的规则 |

**配套目录**：[`templates/`](templates/)（任务包、模型卡、A/B 记录、出图单、交接、`LOCAL.md`、subagent 定义）、[`tools/`](tools/)（隐私与发布扫描器、GPU 内核分类器、矩阵乘探针），以及[术语表](lab/skills/agent-genops/references/glossary.md#中文)。正文提到的个人脚本（意图路由、模型索引、账本）仅作示例，未随仓分发；各角色契约见 [`SKILL.md`](lab/skills/agent-genops/SKILL.md)。

</details>

<details>
<summary><b>展开派工速查与参考硬件环境</b></summary>

<br>

#### 派工速查

| 任务类型 | 派给谁 |
| :--- | :--- |
| 大量阅读、信息提取、日志摘要、跑命令报结果 | Haiku worker |
| 多来源综合调研；Haiku 漏检后的重试 | Sonnet worker |
| 常规实现与调试 | Opus worker *(medium)* |
| 多文件改动、设计判断、有契约要守的活 | Opus worker *(high)* |
| 设计已定、纯编码推进；目标明确的长时间调优 | Sonnet worker *(max)* |
| 执行前方案审查 / 提交前事实核对 | plan reviewer / fact checker |
| 其他厂商模型并行任务 | [herdr](https://github.com/herdrdev/herdr) worker *(Cursor Composer、DeepSeek)* |

单链条到底的活留在主会话里，详见[派工](docs/zh/03-dispatch.md)与 [`templates/agents/`](templates/agents/)。

#### 参考环境

| 节点 | 硬件 | 分工 |
| :--- | :--- | :--- |
| **控制机** | MacBook Air，Apple M5（10 核），24 GB | 跑编码 Agent，不出图 |
| **Box A** | Windows · RTX 5080 16 GB · Ryzen 7 9800X3D · 48 GB 内存 | 质量线出图与 LoRA 训练 *(游戏时段让路；空闲自动睡眠)* |
| **Box B** | Windows · RTX 4060 Ti 16 GB · 32 GB 内存 | 草稿、测试与数据集 *(空闲自动睡眠)* |
| **Linux 节点** | 一对 NVIDIA DGX Spark *(主节点 + 工作节点)* | 批处理作业与模型服务 |

编排侧使用 Claude Code（`Opus 5.5` 主会话 + 分档 subagent）、[herdr](https://github.com/herdrdev/herdr) 调度外部 worker 与 [bd（beads）](https://github.com/gastownhall/beads) 任务库；渲染侧运行 ComfyUI `0.42.1` 及仅监听本机回环的新模型旁路实例。

</details>

---

## 仓库治理与许可

**隐私优先的公开仓库。** 每次提交、分支与 PR 均通过 [`tools/privacy_scan.py`](tools/privacy_scan.py) 与 Betterleaks 扫描局域网地址、本机目录、密钥及图片内嵌生成元数据。克隆后请立即启用钩子：

```bash
git config core.hooksPath .githooks
```

个人私有脱敏规则请置于仓库外的 `~/.config/agent-genops/private_rules.json`（详见 [PRIVACY.md](PRIVACY.md) 与 [SECURITY.md](SECURITY.md)）。欢迎提 Issue 与 PR，动手前请先读 [CONTRIBUTING.md](CONTRIBUTING.md)。

| 范围 | 许可协议 |
| :--- | :--- |
| 顶层文档、Skill、模板、工具、[`comfyui/workbench/`](comfyui/workbench/)、[`comfyui/canvas-turbo/`](comfyui/canvas-turbo/) | [Apache-2.0](LICENSE) |
| [`lab/artfetch/`](lab/artfetch/LICENSE) · [`lab/cwc/`](lab/cwc/LICENSE) *(编译产物归原工作流作者所有 — [说明](lab/cwc/LICENSE-OUTPUTS.md))* | Apache-2.0 |
| [`lab/rdbg/`](lab/rdbg/) | 双许可 [Apache-2.0](lab/rdbg/LICENSE-APACHE) / [MIT](lab/rdbg/LICENSE-MIT) |
| [`prompt-qa/visual-2afc-eye/`](prompt-qa/visual-2afc-eye/LICENSE) | MIT |
