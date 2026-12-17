# Midjourney parameters

## V9 / Niji 8 参数速查

参数写在句尾。表里包括面板选项和命令行写法。lint 只查已知冲突，不代表每个模型都开放了这些功能。

| 想改什么 | 写法 | 怎么选 |
| --- | --- | --- |
| 模型 | `--v 9`、`--v 9.0`、`--niji 8` | 风格广度、媒介表现、宏大场景与艺术上限以 V9 为先；纯日系动漫与角色稳定性可对照 Niji 8。旧稿可指定 `--v 8.2`、`--niji 7`、`--v 7`、`--v 6.1` |
| 画幅 | `--ar 3:4` | 宽比高。横幅试 3:2，改图时保留原比例 |
| 风格化 | `--s 100`、`--raw` | s 从 0 到 1000。要守机位可降低 s，再单独试 Raw |
| 组内差异 | `--c 0` | Chaos 0 到 100。对照用 0，找构图可试 25 |
| 异常感 | `--w 50` | Weird 0 到 3000。人像超过 100 时留意五官和道具 |
| 分辨率 | `--sd`、`--hd` | 先 SD 选构图。HD 是生成选项，4K 是选片后的按钮 |
| 探索 | `--draft`、`--thinking`、`--thinking 1` | V9 Draft 单次出 24 张低成本草图（选中再 Vary/Remix 升格），Thinking 强化复杂结构与文字；Niji 不用 Draft |
| 平铺 | `--tile`、`--tile x`、`--tile y` | 双向、水平、竖直。把两份图拼起来看接缝 |
| 对照 | `--seed 42`、`--exp 10` | 固定种子，每次只改一个变量。exp 试验画面表现，Niji 8 不用。换版本不保证复现 |
| 风格参考 | `--sref random`、`--sref CODE --sw 150` | 先抽风格，再用返回的码或参考图 URL。sw 0 到 1000 控制强度 |
| 图像参考 | `URL subject --iw 1` | 图址放开头。iw 调原图影响，和 sw 分开测 |
| 个性化 | `--p`、`--p CODE` | 使用默认档案或指定档案。Moodboards 用 `mj moodboard list` 返回的 flag，不要公开该值 |
| 编辑 | `--edit URL` | V9 写清改什么、保留什么，如 Change the sail to ochre. Keep the hull blue. |
| 排除 | `--no text, logo` | 可能逐词解释。不要用 `--no modern clothing` 排除时代感，直接描述需要的服装 |
| 可见性 | `--stealth`、`--public` | 按套餐和分享意图二选一，不要把本地输出目录当成隐私设置 |
| 速度 | `--relax`、`--fast` | 提示词必须明确选一个。禁用 `--turbo` |
| 视频 | `mj animate JOB 0 --motion low --sd --bs 1 --prompt 'ripples spread'` | low 或 high，批量 1、2、4。循环加 `--loop`，自然镜头可省略。HD 需面板 Fast 和 `--hd --fast` |

旧写法：V7 及以后和 Niji 7/8 不用 `::`、`--stop`。V8 及以后和 Niji 8 不用 `--q`、`--quality`、`--oref`、`--cref`。V8/V9 不用 `--sv 4`。Niji 4 到 8 不用 `--draft`。

单词可能引起歧义。无边框用 borderless 代替 full-bleed，调音台按形状写 fader 或 dial 代替 knob，翘发用 stray hair curl 代替 ahoge，胸甲用 cuirass 代替 breastplate。这是措辞提醒，不是审核预测。
