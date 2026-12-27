# ComfyUI workbench (`v1.0`)

One ComfyUI canvas for 18 model families, with optional face repair, upscaling, colour and video steps. You pick one family; the other 17 stay muted, so you only need the model files of the one you use.

![Root Overview](dist/omni_ubisoft_workbench_root.svg)

## Use it

1. Install the 15 node packs in [`dist/custom_nodes_manifest.json`](dist/custom_nodes_manifest.json), for example with ComfyUI-Manager, and restart ComfyUI.
2. Drag [`dist/omni_ubisoft_workbench.ui.json`](dist/omni_ubisoft_workbench.ui.json) into the ComfyUI page.
3. On the far left, in `⚡ ENGINE RADIO SWITCH`, turn on one model. `E01` (SDXL and Illustrious) is on at the start.
4. Choose your model file on that block, and double-click the block for the other files it loads, such as the text encoder and VAE. Write the prompts and press Queue.
5. For repair, upscaling, film colour or video, turn on the stations you want in `🛠 UBISOFT STATION MATRIX`. `S01` to `S06` are off at the start.

## How it stays responsive

- **Few blocks on the main canvas.** Of 342 nodes, 294 sit inside 24 subgraphs that are one level deep, so ComfyUI draws 48 blocks instead of all of them. There are no `Use Everywhere` nodes and only one image comparer.
- **Muted models cost nothing.** ComfyUI drops muted nodes before it checks the workflow, so a model you have not downloaded causes no error.
- **Each model keeps its own settings.** Every engine has its own loader, text encoder, sampler and VAE, and hands over a finished picture. Switching models cannot mix them up.
- **Memory is cleared before the effects.** `🛠 S07 · Low-VRAM Auto-Flush Gate` clears GPU memory after the detailer and upscaler, before film effects and video. The detailer and upscaler still need the image model, so on an 8 GB card start with them off.

## Model engines

| Bank | Capsule | Architecture / Highlights |
| :--- | :--- | :--- |
| **Bank A · Anime & Classic** | `E01` SDXL / Illustrious / iLustMix | `CheckpointLoaderSimple`, `CLIPSetLastLayer(-2)`, `LoraManager`, `Power Lora`, `FreeU_V2`, `IPAdapter`, `ControlNet Union`, `DetailDaemon` |
| | `E02` NoobAI / Illustrious V-Pred | `ModelSamplingDiscrete(v_prediction, zsnr=True)` + `RescaleCFG(0.7)` |
| | `E03` Pony V6 XL | Auto `score_9, score_8_up` prefix injector + SDXL eps |
| | `E04` Anima 2.9B / 3.8B | Cosmos DiT + `CLIPLoader(stable_diffusion)` + `AuraFlow 1.73` + optional Turbo LoRA & `TeaCache` |
| | `E05` SD 1.5 / Classic LCM | Legacy checkpoint + bypassable LCM sampling toggle |
| **Bank B · Flux & Flow** | `E06` Flux.1 Dev / Schnell | `UnetLoaderGGUF` + `DualCLIPLoader(flux)` + `ModelSamplingFlux` + `TeaCache` + `FluxGuidance` + `DetailDaemon` |
| | `E07` Flux.1 Kontext (Edit) | `FluxKontextImageScale` + `ReferenceLatent` + `FluxGuidance` |
| | `E08` Flux.2 Klein / Dev | `UnetLoaderGGUF` + `CLIPLoader(flux2)` + `Flux2Scheduler` + `EmptyFlux2LatentImage` |
| | `E09` Flux.3 Layout + KV | `CLIPLoader(flux3)` + `FluxKVCache` + `EmptyFlux2LatentImage` |
| | `E10` Chroma Uncensored | `CLIPLoader(chroma)` + `ModelSamplingAuraFlow` |
| **Bank C · Asian & Mega DiT** | `E11` MOSS-Image INT8/DMD8 | `CLIPLoader(moss_image)` + `AuraFlow 5.0` + bypassable DMD8 8-step LoRA + `VAEDecodeTiled` |
| | `E12` Qwen-Image 2.1 CJK | `CLIPLoader(qwen_image)` + `TextEncodeQwenImage21` + `AuraFlow 3.1` |
| | `E13` Krea-2 Photoreal | `CLIPLoader(krea2)` + 8-step `ConditioningZeroOut` |
| | `E14` MiniMax-H3 SplitSigma | `CLIPLoader(minimax)` + `MiniMaxH3ImageConditioning` + 2-stage `ManualSigmas` |
| | `E15` SD 3.5 Large / Med | `TripleCLIPLoader` + `ModelSamplingSD3(3.0)` + `EmptySD3LatentImage` |
| **Bank D · Quad-CLIP & Niche** | `E16` HiDream-I1 / O1 | `QuadrupleCLIPLoader` + `EmptyHiDreamO1LatentImage` + `TeaCache` |
| | `E17` Lumina-2 / Z-Image | `CLIPLoader(lumina2)` + `CLIPTextEncodeLumina2` + `AuraFlow 6.0` |
| | `E18` Niche 14-Arch Vault | Dropdown-selectable `CLIPLoader.type` covering `omnigen2`, `hunyuan_image`, `longcat_image`, `ovis`, `pixeldit`, `ideogram4`, `boogu`, `joyimage`, `mage`, `fibo2`, `pan2`, `pixart`, `cosmos`, `stable_cascade` |

## Stations (`🛠`)

- `S01` **Prompt, Wildcards & VLM Intelligence Lab**: `Florence2Run` reverse captioning + `easy wildcards` + `TriggerWord Toggle (LoraManager)` + `PromptAssistantNode` LLM expansion.
- `S02` **ControlNet & IPAdapter Armory**: `AIO_Preprocessor`, `DWPreprocessor`, `DepthAnythingV2Preprocessor` + lazy `easy anythingIndexSwitch` + `ControlNetLoader`.
- `S03` **Anatomy SEGS Surgical Lab**: 4-organ sequential refinement (`Face`, `Eyes`, `Hands`, `Feet`) via `UltralyticsDetectorProvider`, `FaceDetailer`, and `DetailerForEach`.
- `S04` **Dual-Track 4x GAN & Tiled HiRes Forge**: Architecture-agnostic `4x-UltraSharp` pixel upscale + target megapixel clamp + optional `UltimateSDUpscale` tiled 2nd pass.
- `S05` **Film, Relight & De-AI Darkroom**: `LayerColor` (ColorBalance, Levels, Brightness & Contrast) + `LayerFilter: FilmPost` (35mm grain/halation/vignette) + `ChromaticAberration` + `ImageSharpen` + optional `BiRefNetUltraV2` alpha cutout.
- `S06` **Motion & Video Tail**: Optional `Wan 2.2 I2V` / `LTX-V 2` keyframe animation switcher.
- `S07` **Low-VRAM Auto-Flush Gate**: clears GPU memory between `S04` and `S05`.

## Build and check

From the repository root:

```bash
python3 comfyui/workbench/build_workbench.py
python3 comfyui/workbench/validate_workbench.py
python3 comfyui/workbench/render_preview.py
python3 -B -m unittest discover -s comfyui/workbench/tests
```

Use it with [`../canvas-turbo/`](../canvas-turbo/), which keeps large graphs responsive in the browser.
