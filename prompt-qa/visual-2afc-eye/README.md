# Visual 2AFC Eye · 图像盲选

Compare two images at a time on a black canvas. Candidate names stay hidden until the last vote. An optional reference stays in the middle. Runs on your CPU; the server listens only on loopback.

## Quick start · 快速开始

From the repository root on macOS or Linux, with Python 3.10 or newer:

```sh
cd prompt-qa/visual-2afc-eye
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
```

Try it with two synthetic PNGs. Run this once from `prompt-qa/visual-2afc-eye/`; it creates `demo-images/` and refuses to overwrite an existing directory.

```sh
python3 - <<'PY'
from pathlib import Path
from PIL import Image

folder = Path("demo-images")
folder.mkdir()
Image.new("RGB", (96, 64), "#4f83cc").save(folder / "sample-a.png")
Image.new("RGB", (96, 64), "#d6824a").save(folder / "sample-b.png")
PY
python3 eye.py ./demo-images --out ./demo-session
```

Open the HTTP address printed by the command. The default `--port 0` picks a free port. Stop with Ctrl+C. Restart with the same images and output directory to resume; for a new review, choose a new output directory. Use one server per session.

For your own review, create `images/` and put at least two supported images in it, or use the matched folder layout below. Run `python3 eye.py ./images --out ./session`; the app creates the output directory.

在仓库根目录执行第一段命令。演示会生成两张 PNG，不覆盖已有的 `demo-images/`。用自己的图片时，先按下文准备 `images/`，再运行 `python3 eye.py ./images --out ./session`；程序会创建输出目录。

运行后打开终端打印的 HTTP 地址即可，不需要证书或代理。刷新会回到当前题，重启时使用相同图库和会话目录可续评。换一轮盲评时，请指定新的 `--out`。

## Inputs · 放图方式

- **Flat folder:** put two or more PNG, JPEG or WebP files directly in `images/`. Each file is a candidate. Four files give six distinct pairs.
- **Matched folders:** use one subfolder per version with the same filenames in every folder, e.g. `images/v1/day.png`, `images/v2/day.png` and corresponding `night.png` files. Only images of the same scene are compared. An optional `images/_reference/` folder supplies one reference per scene. Use either flat or matched input, not both.
- With two version folders the default visits every scene. With more versions it covers every version pair once (twice when multiple scenes exist). Four versions take 6–12 decisions. Override with e.g. `--trials 8`; budgets larger than the available pairs permit repeats.
- Files are decoded into memory at full resolution. Display PNGs are losslessly encoded **after** orientation and color normalization; they are not archival copies of source files. Image metadata and filenames are not served during voting. Use still images and a folder that fits in RAM.

散图直接放在同一目录，每个文件就是一个候选。多版本同题比较时，每个版本建一个子目录，对应图片的**完整文件名应相同**；可用 `_reference` 子目录提供居中参考图。两版本默认逐场景看完，四版本默认 6–12 题。可用 `--trials` 自定题数。图库以原尺寸读入内存，仅支持静态图。

## Controls · 操作

| Key | Action / 动作 |
| --- | --- |
| A / ← | Choose left / 选左图 |
| B / → | Choose right / 选右图 |
| T / Space / 3 | Tie / 两图难分 |
| U / Backspace | Undo last vote, even on the results screen / 撤销上一票，出结果后也可撤销 |
| Z / click an image | Toggle fit ↔ one source pixel per device pixel; scroll to inspect / 切换适应窗口与原像素查看，可滚动看细节 |

Buttons also work by touch. Vote when the next pair is ready; holding a key does not cast repeated votes. Browser pinch zoom remains available.

## Results · 结果

The final screen ranks versions by centered Bradley–Terry log-odds (higher is preferred). Ties count as half a win for each side. Within the least-used version pairs, selection maximizes local D-optimal information gain. A Gaussian prior keeps estimates finite. Small samples are a quick comparison, not a precision benchmark.

Each accepted action atomically replaces `votes.jsonl` in the directory set by `--out`. Line one records the catalog identity, names, scene order, seed and budget. Each subsequent line is an active vote: `trial = [scene_index, left_index, right_index]` (zero-based), `choice = left | right | tie`. Undo removes the last row from that same snapshot. Keep the session directory private if filenames are sensitive.

完成即显示排名；分数越高，代表本轮总体更偏好该版本。平票双方各记半胜。结果文件首行是会话说明，随后每行是一票；撤销的票不计分，也不留在有效记录里。会话文件含原始文件名，请按需保密。

## Verification · 验证

Run from `prompt-qa/visual-2afc-eye/` with the virtual environment active:

```sh
python3 -m unittest -v
python3 -m pip install playwright
python3 -m playwright install chromium
python3 verify_browser.py
```

For an existing Chrome installation, set `EYE_BROWSER_CHANNEL=chrome` instead of installing Chromium. The browser suite runs on plain loopback HTTP and prints renderer key-to-ready latency. Tests generate tiny synthetic images in fresh system scratch folders; they leave these folders available for inspection. 浏览器测试会打印逐键切换的延迟统计，仓库无需自带图片。
