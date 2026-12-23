[English](README.md) | 中文

# Lab

开发、训练和研究，写给能力强的编程 agent 和操作它们的人。日常 ComfyUI 的活在 [comfyui](../comfyui/)，
提示词和查图在 [prompt-qa](../prompt-qa/)，按显卡选模型在 [hardware](../hardware/)。

## Skill

| Skill | 管什么 |
|---|---|
| [agent-genops](skills/agent-genops/SKILL.md) | 整套工作方法：角色分工、agent 循环、新模型上手、排障、出图纪律、A/B 测试、资产盘点、服务商和派工 |
| [lora-training](../underlight/skills/lora-training/SKILL.md) | 在一条稳定产线上从头到尾训一个 LoRA：选料、打标、训练、评测、发布 |

安装时把 skill 文件夹复制进 agent 的 skills 文件夹（Claude Code 是项目里的 `.claude/skills/`），或者装仓库根目录的
插件（工具箱是 agent-genops，lora-training 在画桌的 underlight-sketchiii 里）。

## 工具

| 工具 | 做什么 |
|---|---|
| [cwc](../underlight/canvas/cwc/README.zh-CN.md) | 把 ComfyUI 的 API 图编译成分好组、排好版的画布，导出的 prompt 与原图一致 |
| [artfetch](artfetch/) | 跨来源找插画、去重，整理成训练集 |
| [gpt-curator](gpt-curator/) | 用视觉模型筛 SFW 图片数据集，本地台账可断点续跑 |
| [rdbg](rdbg/) | 通过 ssh 在 Windows 主机上跑 PowerShell，不受引号转义困扰 |
| [perf](perf/) | 测速脚本：交替 A/B、GPU 内核分类、矩阵乘探针、只读 safetensors 加载 |
| [training](training/) | 训练 LoRA 前后的检查：数据集门禁、图库、Civitai 页面检查 |
| [benchmarks](benchmarks/) | 我们测速用的工作流、脚本和原始数据 |

每个工具都有自己的 README。artfetch、gpt-curator、rdbg 在各自文件夹里构建和测试，各有 CI 工作流；perf 和 training 的脚本从仓库根目录运行，由根目录的 `tests/` 来测。
