# Style-LoRA Training & Inference Speed/Fidelity Reproduction Pack

Controlled 2026-12-05 benchmark companion files covering Anima (Base v1.0) and MOSS-Image-Base (INT8 ConvRot + Blackwell Triton) on a single 16 GB RTX 5080, DGX Spark GB10 baseline, and 80 GB H100 scaling check.

## Contents

| File | Description |
| --- | --- |
| `anima_4step_dpmpp2m_sgm_api.json` | Runnable ComfyUI API workflow: Anima 4-step `dpmpp_2m / sgm_uniform`, `CFG 1.0`, `shift 1.73` (`0.856 s` bs=1 / `0.742 s/img` bs=8 at `1024x1024`, zero 1:1 drop). |
| `moss_base_ab2_20nfe.api.json` | Runnable ComfyUI API workflow: MOSS-Image-Base `tcfg_15_reuse20` (20 NFE, `4.505 s` warm with style LoRA, 1:1 pixel twin of 50-step 100-NFE baseline). |
| `moss_base_ab2_19nfe.api.json` | Runnable ComfyUI API workflow: MOSS-Image-Base `tcfg_15_reuse19` (19 NFE, `4.280 s` warm with style LoRA, 1:1 pixel twin of 50-step baseline). |
| `lora_muon.py` | Standalone PyTorch 5-step quintic Newton-Schulz `LoRAMuon` optimizer for 2D LoRA adapter matrices (`313 s` / 4 epochs on RTX 5080, 1:1 pass). |
| `bench_inference.json` / `.csv` | Full 20-row inference latency and median Laplacian sharpness ratio table (including negative controls: 4-step `er_sde`, 3-step/2-step cliff, `fp8_e4m3fn_fast`, public DMD2). |
| `bench_training.json` / `.csv` | Full 13-row training ladder table (`LoRA+ 8x` `259 s` = `11.8x` vs Spark baseline, 220-exposure floor, `Prodigy` / Turbo-Native failures, and H100 bucket fragmentation). |

## Required Custom Nodes (MOSS workflows only)

- `anima_4step_dpmpp2m_sgm_api.json`: core ComfyUI nodes only.
- `moss_base_ab2_{19,20}nfe.api.json`: [`comfyui-moss-accel`](https://github.com/lepetitprince716-prog/comfyui-moss-accel) (includes portable `MOSSQuantLoRADelivery` node `"2"` for `style_lora.safetensors`; on RTX 50-series GPUs with [`comfyui-blackwell-accel`](https://github.com/lepetitprince716-prog/comfyui-blackwell-accel), replace node `"2"` with `LoraLoaderBypassModelOnly -> BlackwellPhaseOne(bypass=True, moss_situ=True, epilogue_mode="auto")`).

Model names in the JSON files are standard bare filenames; select your own local checkpoints and LoRAs in ComfyUI.
