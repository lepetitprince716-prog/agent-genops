[English](README.md) | 中文

# 提示词与成图检查

两个 agent skill，给通过 API 使用的 ComfyUI，比如服务器上的那台。**prompt-check** 用 `prompt_lint.py` 在出图前把
写好的提示词按模型家族的规则查一遍。**image-qa** 把成图放上审图页，你在页面上点出要重画的部分，它把这些部分送回
ComfyUI 重绘。

提示词本身用 [picture-prompt](../underlight/skills/picture-prompt/SKILL.md) 来写。用 [Underlight 画桌](../underlight/)的话，
「圈一处改」这张卡就能重画圈出来的地方，两个 skill 都不需要。

<p>
  <picture>
    <source media="(prefers-color-scheme: dark) and (max-width: 700px)" srcset="../assets/ask-prompt-qa-zh-narrow-dark.svg">
    <source media="(max-width: 700px)" srcset="../assets/ask-prompt-qa-zh-narrow-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="../assets/ask-prompt-qa-zh-dark.svg">
    <img alt="你说：帮我检查这段 Qwen-Image 提示词：masterpiece, best quality, 1girl, (red scarf:1.3), standing in the rain, no umbrella。脚本检查：WARN this family reads sentences, and the prompt is a tag list: write one to three plain sentences (who, doing what, where, light, style)。FAIL weights (red scarf:1.3): ComfyUI turns weight parsing off for this family's text encoder, so brackets and numbers reach the model as text. Say it in words (a large, bright red scarf)。agent 照做：NEXT: rewrite the prompt so that no FAIL line is left, then run this command again with the new prompt" src="../assets/ask-prompt-qa-zh-light.svg" width="830">
  </picture>
</p>

图里这次检查用的命令：

```bash
python3 skills/prompt-check/scripts/prompt_lint.py "masterpiece, best quality, 1girl, (red scarf:1.3), standing in the rain, no umbrella" \
    --model qwen_image_fp8_e4m3fn.safetensors
```

## 安装

两个 skill 都要 Python 3.10 以上，并且要把本仓库的 [comfyui skill](../comfyui/skills/comfyui/) 以 `comfyui` 为文件夹名放在它们旁边：它们读 comfyui
skill 里的模型家族表，也用它的 PNG 读取和 ComfyUI 客户端。

| 你用的是 | 这样装 |
|---|---|
| Claude Code（底层模型换成 DeepSeek 也一样），或其它从文件夹加载 skill 的 agent | 把 `skills/prompt-check/`、`skills/image-qa/` 和 `../comfyui/skills/comfyui/` 并排复制进 agent 的 skills 文件夹，比如项目里的 `.claude/skills/` |
| pi | `pi --skill prompt-qa/skills/prompt-check --skill prompt-qa/skills/image-qa --skill comfyui/skills/comfyui` |

## prompt-check

脚本从模型文件名认出家族，按这个家族的规则检查提示词。加 `--workflow F` 时，通过后会打印出这一张图的
`comfy.py run` 命令。

| lint 查什么 | 例子 |
|---|---|
| 写法 | 读句子的家族给了一串 tag，读 tag 的家族给了句子 |
| 质量词 | Anima 上写 `masterpiece`（直接 FAIL），Pony 以外写 `score_9`，Pony 漏了 score 前缀 |
| 权重 | ComfyUI 把括号当普通文字传给模型的家族里写 `(x:1.3)`；`[x]` 和 `{x}` 在 ComfyUI 里从来不算权重；名字里带括号的 tag 要加反斜杠 |
| 人物 | 人数前后对不上（`1girl` 和 `2girls`），写了 `solo` 却有两个人，Anima 上的角色没写发色和瞳色 |
| 负面提示词 | cfg 为 1 时还写负面提示词（ComfyUI 这时直接跳过它）；正面里写 `no hat` |
| 套路词 | `bokeh`、`glowing`、`hyperrealistic` 这类会把每张图拉成同一个样子的词 |
| 文字 | 写了 `sign`、`poster`、`logo`，却没把要出现的字放进引号 |

每个家族怎么读提示词（写法、权重是否生效、要不要质量词）记在 comfyui skill 的
[`presets.json`](../comfyui/skills/comfyui/data/presets.json) 的 `prompt` 字段里，已对照 ComfyUI 源码里的
文本编码器核过。

[`families.md`](skills/prompt-check/references/families.md) 讲 SDXL 一系读 tag 的模型（SDXL、Illustrious、NoobAI、
Pony），每家附一段提示词；还讲同一个模型换个版本、换个设置，读法会怎么变。

## image-qa

```text
$ python3 qa.py prepare shot1.png shot2.png --out qa
== qa.py prepare
OK   2 picture(s) on the review sheet /home/me/renders/qa/sheet.html
NEXT: show the user the sheet: python3 -m webbrowser -t file:///home/me/renders/qa/sheet.html
NEXT: then stop and wait: the user clicks the parts to repaint and sends you the commands from the bottom of the sheet. Run each exactly as sent. Repaint nothing the user did not mark; if you see a problem, tell the user so they can mark it
```

审图页按给定顺序列出所有图。在图上画坏的地方点一下，就以那一点为中心标出一个方块（再点方块即可取消）；
页面底部按图汇总成命令，一张图一条，比如 `comfy.py fix shot1.png --at 0.17,0.46 --at 0.62,0.80`。整张只有一种颜色的图标为坏图；没带工作流的 PNG
标为无法重绘。

`comfy.py fix` 把标出的每个方块裁下来，用这张图自带的工作流、按模型家族的原生尺寸重画（默认 denoise 0.4），
再羽化边缘贴回去，存成新文件。只用 ComfyUI 自带的节点。

我们测下来，视觉模型写的备注分不清手画坏了还是没坏，所以由看审图页的人来定。能看图的模型仍然可以写备注
（`qa.py notes`），备注会显示在每张图下面。DeepSeek 里 deepseek-flash 能看图，deepseek-v4-pro 不能（2026 年
12 月）。

## 测试

```bash
cd prompt-qa && python3 -m unittest discover -s tests
```

测试需要本仓库的 comfyui 模块在同级目录；不需要 GPU，也不需要装 ComfyUI。
