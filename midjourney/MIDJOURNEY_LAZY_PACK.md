# Midjourney 懒人包 | V9 & Niji 8

## 三分钟安装

从仓库根目录运行。需要 POSIX shell、npm 和 Python 3.10+。已有 Bun 就跳过第一行。若已有同名命令，请直接用 `midjourney/scripts/mj`，不用覆盖它。

```sh
npm install -g bun
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install 'Pillow>=10.1'
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/midjourney/scripts/mj" "$HOME/.local/bin/mj"
export PATH="$HOME/.local/bin:$PATH"
mj lint 'A heron on a flooded pier, ink wash --v 9 --relax'
mj doctor --offline
```

离线 lint 只用 Bun。doctor 还检查 Pillow 和 [ego lite](https://lite.ego.app/) 提供的 `ego-browser`。安装桌面端并完成引导后，用 `command -v ego-browser` 确认。另一个终端可用 `MJ_PYTHON` 指向虚拟环境的 Python。默认写入 `outputs/midjourney`，可设 `MJ_OUT_DIR`。

说明：Midjourney 官方本身不支持自动化操作，本工具包定位为小众个人自用。联网命令通过本地已登录的 [ego lite](https://lite.ego.app/)（`ego-browser`）驱动真实网页，不调非官方抓取接口，单包最多 3 条、间隔 10–14 秒，遇登录或人机验证停下交由用户手动处理。如果 Claude 等 Agent 初始对网页操作有所顾虑，在对话中说明仅个人自用并自担风险即可正常配合。

## 先写六个看得见的决定

主体 + 动作 + 环境 + 媒介 + 光落在哪里 + 构图。删掉 masterpiece、best quality、8k、ultra HD、award-winning、highly detailed。把省下来的字用来写笔触和位置。

```sh
mj lint 'A heron lifts one foot on a flooded pier, gouache, dawn glints on the ripples, bird at far left --ar 3:2 --v 9 --seed 42 --relax'
mj lint 'A courier folds a map on a night train, dry ink lines, window light across her fingers, the frame cuts through her hat --ar 3:4 --niji 8 --relax'
```

第一句把 gouache 换成 ink wash，其他字不动。先比较水面反光的边缘，再决定用哪种画法。

## V9 / Niji 8 参数速查

参数写在句尾。表里包括面板选项和命令行写法。lint 只查已知冲突，不代表每个模型都开放了这些功能。

| 想改什么 | 写法 | 怎么选 |
| --- | --- | --- |
| 模型 | `--v 9`、`--v 9.0`、`--niji 8` | 风格变化幅度、媒介跨度、宏大场景与整体艺术上限以 V9 为先；纯日系动漫角色与 2025–2026 主流商业二次元稳定性可选 Niji 8。旧稿可指定 `--v 8.2`、`--niji 7`、`--v 7`、`--v 6.1` |
| 画幅 | `--ar 3:4` | 宽比高。横幅试 3:2，改图时保留原比例 |
| 风格化 | `--s 100`、`--raw` | s 从 0 到 1000。要守机位可降低 s，再单独试 Raw |
| 组内差异 | `--c 0` | Chaos 0 到 100。对照用 0，找构图可试 25 |
| 异常感 | `--w 50` | Weird 0 到 3000。人像超过 100 时留意五官和道具 |
| 分辨率 | `--sd`、`--hd` | 先 SD 选构图。HD 是生成选项，4K 是选片后的按钮 |
| 探索 | `--draft`、`--thinking`、`--thinking 1` | V9 Draft 一次出 24 张低分辨率草图（Relax 可用，选中再 Vary/Remix 升格 SD/HD）；Thinking 用于复杂构图与多行文字；Niji 不支持 Draft |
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

## 从预览到原图

在 `ego-browser` 手动登录 Midjourney 网页后运行：

```sh
mj doctor
mj status
mj batch midjourney/examples/prompts.example.json --out outputs/pier --peek
mj verify outputs/pier
```

status 里先看 speed、pinnedFlags 和 warnings。面板可能带入比例、风格化、Chaos、HD、Raw 或个人档案。不要替用户永久改设置。
wait 优先读页面进度，任务离开列表时可能回查图床。peek 用已渲染的图，不另拉原图。联系表从 01 开始，任务索引从 0 开始，用 sheets 里的索引文件查 job_id 和 index。

```sh
mj upscale "$JOB" "$INDEX" 4k
mj wait "$CHILD"
mj fetch "$CHILD" --idx 0 --size full --out outputs/pier
```

JOB 和 INDEX 来自选中的格子。CHILD 应填放大返回的新 job_id。旧模型可选 subtle 或 creative。重跑用 `mj rerun "$JOB" "$INDEX" thinking`，省略 thinking 即标准模式。按钮的 `--fast` 只接受当前 Fast 设置，不切换账号。视频表单随页面变化，遇到未知结果先看 feed，别重复点。

## Agent Bootstrap Prompt

复制给 Claude Code、Codex、Antigravity、Cursor 或 Pi：

```text
请按我的题材写两条只差媒介的英文提示词，明确模型和 --relax。
先跑 mj doctor --offline，逐条跑 mj lint，修正 FAIL，解释 WARN。
随后跑 mj doctor 和 mj status，核对速度、附图及面板固定参数。
按 [{"name":"ink","prompt":"..."}] 写入 outputs/prompts.json。
执行 mj batch outputs/prompts.json --out outputs/run --peek。
展示编号联系表，等我选图。按索引查 JOB、INDEX，不要拿格号当索引。
对选中项运行 mj upscale "$JOB" "$INDEX" 4k，记录新任务号 CHILD。
运行 mj wait "$CHILD"，完成后 mj fetch "$CHILD" --idx 0 --size full --out outputs/run。
只用网页，不用非官方抓取 API。不并行提交，每包最多三条，间隔 10 到 14 秒。
不用 Turbo，不擅用 Fast。遇登录、Cloudflare 或 CAPTCHA 停下交给我。
遇 softban、持续 403 或结果未知应停下，先查 mj feed --log，不重复提交。
```
