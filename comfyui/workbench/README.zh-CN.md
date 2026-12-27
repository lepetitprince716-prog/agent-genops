# ComfyUI 工作台（`v1.0`）

一张 ComfyUI 画布装下 18 个模型家族，修脸、放大、调色、转视频这几步按需打开。每次只选一个家族，其余 17 个静音，所以只要下载你在用的那个家族的模型。

![主画布总览](dist/omni_ubisoft_workbench_root.svg)

## 怎么用

1. 装好 [`dist/custom_nodes_manifest.json`](dist/custom_nodes_manifest.json) 里的 15 个节点包（可以用 ComfyUI-Manager），重启 ComfyUI。
2. 把 [`dist/omni_ubisoft_workbench.ui.json`](dist/omni_ubisoft_workbench.ui.json) 拖进 ComfyUI 页面。
3. 在最左边的 `⚡ ENGINE RADIO SWITCH` 里打开一个模型。一开始打开的是 `E01`（SDXL 和 Illustrious）。
4. 在那个模块上选好自己的模型文件；文本编码器、VAE 等其他文件，双击模块进去选。写好提示词，按 Queue。
5. 要修脸、放大、胶片调色或视频，就在 `🛠 UBISOFT STATION MATRIX` 里打开对应的工位。`S01` 到 `S06` 一开始都是关着的。

## 为什么不卡

- **主画布上的块少。** 342 个节点里有 294 个装在 24 个只有一层的子图里，ComfyUI 只画 48 个块。没有 `Use Everywhere` 节点，图像对比器也只有一个。
- **静音的模型不占资源。** ComfyUI 检查工作流之前会去掉静音的节点，没下载的模型不会报错。
- **每个模型用自己的设置。** 每个引擎都有自己的加载器、文本编码器、采样器和 VAE，交出来的是成图，切模型不会串。
- **做效果之前清显存。** `🛠 S07 · Low-VRAM Auto-Flush Gate` 在修脸和放大之后、胶片效果和视频之前清显存。修脸和放大还要用出图的模型，8 GB 显卡可以先不开它们。

各引擎和工位用到的节点，见[英文版的表格](README.md#model-engines)。

## 本地重建与校验

在仓库根目录运行：

```bash
python3 comfyui/workbench/build_workbench.py
python3 comfyui/workbench/validate_workbench.py
python3 comfyui/workbench/render_preview.py
python3 -B -m unittest discover -s comfyui/workbench/tests
```

配合 [`../canvas-turbo/`](../canvas-turbo/) 使用，大图在浏览器里会更顺。
