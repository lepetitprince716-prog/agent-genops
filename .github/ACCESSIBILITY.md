# Accessibility

English | [中文](#中文)

This repository is mostly text: Markdown pages in English and Chinese, SVG diagrams, command-line
tools, ComfyUI workflow files, and two ComfyUI frontend extensions (`comfyui/canvas-turbo/` and
`underlight/`). This page says what works, what does not yet, and how to report a barrier. Last
checked on 2026-12-22.

## What the repository aims for

- Every page reads as plain text: with a screen reader, a text browser or a translation tool, in
  either language.
- Every image says what it shows in its alt text. On 2026-12-22 all 38 images in the Markdown
  files had alt text.
- The README pictures come in light and dark versions, and the wide ones also in narrow versions for
  small screens. The reader's theme and screen width pick the version. The module cards repeat their
  title and text in the alt text.
- `./check` and the Python tools under `tools/` print plain text without colour codes, so no
  result depends on colour.

## Where it runs

- Pages: GitHub's web view and any Markdown reader.
- `comfyui/canvas-turbo/`: inside the ComfyUI frontend, in the browsers ComfyUI supports.
- `underlight/`: its page in a current Chrome, Edge or Firefox, its other parts inside ComfyUI's editor.
- Workflow files: ComfyUI. Their accessibility is that of ComfyUI's own canvas, which this
  repository does not change.

## Known barriers

- Alt text on the larger diagrams is a summary, so not every label in a diagram is available as
  text.
- `canvas-turbo` adds a small panel to the ComfyUI canvas. Its buttons are native buttons with
  text labels, so the keyboard reaches them. The audit panel they open is not marked as a dialog:
  focus does not move into it, and Escape does not close it; use its Close button. The panel keeps
  fixed dark colours and does not follow the ComfyUI theme. The setting `CanvasTurbo.ShowHUD`
  hides it.
- The page of `underlight/` has not been tried with a screen reader. Marking a place on a picture and
  moving the lamp need a pointer.

## Report a barrier

Open an issue with the
[accessibility form](https://github.com/lepetitprince716-prog/agent-genops/issues/new?template=accessibility.yml).
Say where the barrier is, what you use to read or operate the page or tool, and what would help.
If you prefer not to write in public, use the private form described in [SECURITY.md](SECURITY.md)
and start the title with `Accessibility:`.

## For contributors

- Give every new image alt text that says what it shows. A new README diagram follows the
  existing ones, with light, dark and narrow versions.
- Do not carry meaning by colour alone, in pages, command-line output or interface code.
- Use native controls (`<button>`, `<input>`) in interface code, with visible text labels.
- Say in the pull request when a change affects how people read or operate something.

## Maintenance

One person maintains this repository. Accessibility reports are handled with the other issues,
without a fixed response time.

---

## 中文

这个仓库大部分是文字：中英文 Markdown 页面、SVG 图表、命令行工具、ComfyUI 工作流文件，外加两个 ComfyUI 前端扩展（`comfyui/canvas-turbo/` 和 `underlight/`）。这一页写清楚哪些已经做到、哪些还没做到，以及遇到障碍怎么报告。最后检查于 2026-12-22。

### 目标

- 每个页面都能当纯文本读：用读屏软件、文本浏览器或翻译工具，中英文都一样。
- 每张图都用替代文字说明画的是什么。2026-12-22 检查时，Markdown 文件里的 38 张图都有替代文字。
- README 里的图有浅色、深色两个版本，宽图还有给小屏幕用的窄版，按读者的主题和屏幕宽度自动选择。模块卡片上的标题和说明，替代文字里也有。
- `./check` 和 `tools/` 下的 Python 工具输出纯文本，不带颜色控制码，结果不靠颜色区分。

### 运行环境

- 页面：GitHub 网页和任何 Markdown 阅读器。
- `comfyui/canvas-turbo/`：在 ComfyUI 前端里运行，浏览器以 ComfyUI 支持的为准。
- `underlight/`：它的页面用当前版本的 Chrome、Edge 或 Firefox 打开，其余部分在 ComfyUI 的编辑器里运行。
- 工作流文件：在 ComfyUI 里打开，可访问性取决于 ComfyUI 自己的画布，本仓库不改动它。

### 已知障碍

- 较大图表的替代文字只是概括，图里的标签不一定都有对应的文字。
- `canvas-turbo` 会在 ComfyUI 画布上加一个小面板。上面的按钮是带文字标签的原生按钮，键盘可以访问。按钮打开的审计面板没有标成对话框：焦点不会移进去，按 Escape 也关不掉，请用面板上的 Close 按钮。小面板固定用深色配色，不跟随 ComfyUI 主题；设置项 `CanvasTurbo.ShowHUD` 可以把它隐藏。
- `underlight/` 的页面没有用读屏软件试过。在图上标位置和移动灯需要指针设备。

### 报告障碍

用 [accessibility 表单](https://github.com/lepetitprince716-prog/agent-genops/issues/new?template=accessibility.yml)开一个 issue，写清楚障碍在哪里、你用什么方式阅读或操作，以及怎样会有帮助。不想公开写的话，用 [SECURITY.md](SECURITY.md) 里说的私密表单，标题以 `Accessibility:` 开头。

### 给贡献者

- 新加的图都要写替代文字，说明画的是什么。README 里新加的图表照现有的做法，准备浅色、深色和窄版。
- 不要只靠颜色传达意思，页面、命令行输出和界面代码都一样。
- 界面代码用原生控件（`<button>`、`<input>`），并带可见的文字标签。
- 改动会影响别人阅读或操作的方式时，在 pull request 里说明。

### 维护

这个仓库只有一位维护者。可访问性的报告和其他 issue 一起处理，没有固定的回复时限。
