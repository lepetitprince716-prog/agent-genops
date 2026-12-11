# Installing ComfyUI, model folders, custom nodes, launch flags

Facts below were checked against ComfyUI 0.45 to 0.48 (December 2026). When a command here fails,
ComfyUI's installation guide, `docs/installation.md` in https://github.com/Comfy-Org/ComfyUI, has the
current one.

## Pick one way to install

| The user has | Install | Start it | Address |
|---|---|---|---|
| Windows or Mac and wants the easy way | Desktop app from https://comfy.org/download | open the app | 8188, or the next free port when 8188 is busy (Manage panel, About tab) |
| Windows with an NVIDIA card | Portable build: `ComfyUI_windows_portable_nvidia.7z` from https://github.com/Comfy-Org/ComfyUI/releases/latest | `run_nvidia_gpu.bat` (`advanced\run_cpu.bat` runs on the CPU only) | http://127.0.0.1:8188 |
| Linux, or full control | Manual install, below | `python main.py` | http://127.0.0.1:8188 |

The portable NVIDIA build needs a 20-series card or newer. For 10-series and older cards use
`ComfyUI_windows_portable_nvidia_cu126.7z`. Portable builds for AMD and Intel cards are on the same
release page. Extract with 7-Zip or Windows Explorer; if extraction fails, right-click the file,
Properties, Unblock.

## Manual install

1. `git clone https://github.com/Comfy-Org/ComfyUI` and `cd ComfyUI`.
2. Make a virtual environment with Python 3.13 (3.12 if a custom node will not install on 3.13):
   `python3 -m venv venv`, then `source venv/bin/activate` (Windows: `venv\Scripts\activate`).
3. Install PyTorch for the GPU:

   | GPU | Command |
   |---|---|
   | NVIDIA 20-series or newer | `pip install torch torchvision torchaudio --extra-index-url https://download.pytorch.org/whl/cu130` |
   | NVIDIA 10-series or older | same, with `whl/cu126` |
   | AMD on Linux | `pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/rocm7.2` |
   | Intel Arc | `pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/xpu` |
   | AMD on Windows | follow the AMD Windows section of ComfyUI's installation guide |
   | Mac with Apple silicon | install the PyTorch nightly from Apple's guide, https://developer.apple.com/metal/pytorch/ |

4. `pip install -r requirements.txt`
5. `python main.py`, then open http://127.0.0.1:8188.
6. Check it: `comfy.py doctor`.

"Torch not compiled with CUDA enabled" means the CPU build of PyTorch got installed: run
`pip uninstall torch`, then the NVIDIA command from step 3 again.

## Where model files go

All folders are under `ComfyUI/models/`. After adding files, press `R` in the ComfyUI page (or
restart) so the lists refresh.

| File | Folder | Loaded by |
|---|---|---|
| All-in-one checkpoint (model, text encoder and VAE in one file; SD 1.5, SDXL, Pony, Illustrious) | `checkpoints/` | Load Checkpoint |
| Diffusion model alone (Flux, Qwen-Image, Anima, Wan, most newer models) | `diffusion_models/` (older name `unet/`) | Load Diffusion Model |
| Text encoder (CLIP, T5, Qwen, Gemma) | `text_encoders/` (older name `clip/`) | Load CLIP, DualCLIPLoader |
| VAE | `vae/` | Load VAE |
| LoRA | `loras/` | LoraLoader, LoraLoaderModelOnly |
| ControlNet | `controlnet/` | Load ControlNet Model |
| Upscaler (ESRGAN and similar) | `upscale_models/` | Load Upscale Model |
| CLIP vision | `clip_vision/` | Load CLIP Vision |
| Embedding | `embeddings/` | written in the prompt as `embedding:name` |
| GGUF diffusion model | `diffusion_models/` | Unet Loader (GGUF), from the ComfyUI-GGUF pack; ComfyUI's README recommends its native formats (int8 convrot, w6a8) instead, as more than 2x faster |

- `comfy.py doctor --comfy-dir <ComfyUI folder>` reads each file's header and reports files in the
  wrong folder, half-downloaded files and Git LFS pointer files (a few hundred bytes instead of
  gigabytes).
- A workflow that names a file you do not have: `comfy.py doctor --workflow F` prints the official
  download page and the folder when it knows the file.
- To share model folders with another program, rename `extra_model_paths.yaml.example` in the
  ComfyUI folder to `extra_model_paths.yaml` and edit the paths.

## Custom nodes

1. Find the packs a workflow needs: `comfy.py nodes F --lookup`.
2. Install them with ComfyUI-Manager, or by hand.
   - Manager in the desktop app: built in.
   - Manager in a portable or manual install: install it once with ComfyUI's own Python
     (portable: `python_embeded\python.exe -m pip install -r ComfyUI\manager_requirements.txt`;
     manual: `pip install -r manager_requirements.txt`), then add `--enable-manager` to the launch flags.
   - By hand: `git clone <pack repository>` inside `ComfyUI/custom_nodes/`, then install the pack's
     `requirements.txt` with that same Python (portable:
     `python_embeded\python.exe -m pip install -r ComfyUI\custom_nodes\<pack>\requirements.txt`).
3. Restart ComfyUI. `comfy.py doctor --comfy-dir <folder>` lists packs that failed to import.

A custom node pack is a program that runs with your user's rights: install packs from sources
you trust. Renaming a pack folder to end in `.disabled` makes ComfyUI skip it.

## Launch flags

Start with no flags. ComfyUI's README says the flags people claim improve performance do the
opposite; add one only to fix a problem you can name, and remove it if it does not help.

Where flags go:

- Manual install: after `main.py`, for example `python main.py --listen --port 8188`.
- Portable build: at the end of the `python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build`
  line in `run_nvidia_gpu.bat`.
- Desktop app: the instance's Manage panel, Startup Args tab, field Startup Arguments (the gear icon
  next to it lists the flags by category).

| Flag | Effect |
|---|---|
| `--listen` | accept connections from other computers (default: this computer only) |
| `--port N` | serve on port N (default 8188) |
| `--reserve-vram GB` | keep that much video memory free for the system and other programs |
| `--lowvram` | runs the text encoders on the CPU; does nothing when dynamic VRAM is on, which is the default on NVIDIA cards |
| `--novram` | for when `--lowvram` is not enough |
| `--disable-smart-memory` | move models back to system RAM after each use |
| `--cache-none` | less RAM and VRAM; every node runs again on each job |
| `--fp32-vae`, `--cpu-vae` | VAE in full precision, or on the CPU (black images, out of memory at VAE Decode) |
| `--cpu` | everything on the CPU (very slow) |
| `--disable-all-custom-nodes` | start without custom nodes, to find a pack that breaks things |
| `--preview-method auto` | show previews while sampling |
| `--use-sage-attention` | faster attention; needs the `sageattention` package installed |
| `--enable-manager` | turn on ComfyUI-Manager in a portable or manual install |

The full list: `python main.py --help`, or https://docs.comfy.org/development/comfyui-server/startup-flags.
