# Model files: which to download, checking them, LoRAs

Downloading, moving and deleting model files waits for the user's yes, as SKILL.md says. The
folder for each kind of file is the table in `install.md`.

## What the files are

- A checkpoint is one file with everything in it: SD 1.5, SDXL, Illustrious, NoobAI, Pony.
- Newer models come in parts: the diffusion model, a text encoder and a VAE. All of them are
  needed. `pick.py`, the model's template and its page list them.
- A LoRA is a small add-on, tens to a few hundred MB, that adds a style, a character or a
  concept. It works only on the model family it was trained for.

## Which file to download

- Take `.safetensors`. A `.ckpt` or `.pt` file can run code when it loads.
- One model often comes in several sizes. Full precision (fp16, bf16) is the largest; fp8 and int8
  are about half, with little loss; GGUF (Q8 down to Q4) is smaller still and needs the
  ComfyUI-GGUF custom node pack. The model-picker skill picks the size for the GPU.
- Take files from their official page, as `pick.py` and `doctor --workflow` print it, or from the
  model's own page on Civitai. On Civitai, check that "Base Model" names the family of the user's
  model before downloading a LoRA.
- A file that needs signing in to Civitai: the user downloads it in the browser. Never ask for an
  API key or a password in the chat.

## Checking files (you)

After every download the user presses R in the ComfyUI page, and you run
`comfy.py doctor --comfy-dir <ComfyUI folder>`. It reads each file and reports:

- files in the wrong folder, and the folder they belong in
- downloads that stopped half way, and Git LFS pointer files (a few hundred bytes instead of the
  model)
- for each LoRA, the model family it was trained for

To be sure a file is the one on its Civitai page, compare the first 10 characters of its SHA-256
with the AutoV2 value on the page.

ComfyUI on another computer: `doctor --comfy-dir` cannot read its folder from here; `remote.md`
says what to use instead.

## LoRAs

- They go in `models/loras/`. Subfolders are fine; the name then reads `folder/file.safetensors`.
- Load them with a LoRA node (LoraLoader, or LoraLoaderModelOnly), between the model loader and
  the sampler. `<lora:name:0.8>` written in a prompt is plain text in ComfyUI.
- Use the trigger word and strength from the LoRA's page. Without its trigger word, many a style
  LoRA does nothing.
- No visible effect: run `comfy.py explain "LoRA has no effect"`. The usual causes are a missing
  trigger word, strength 0, a LoRA node whose outputs do not reach the sampler, or a LoRA made for
  another family.
- `lora key not loaded` in the log: many such lines mean the LoRA most likely does not fit the
  model, and `doctor --comfy-dir` prints the family each LoRA was trained for; a few lines about
  text-encoder keys alone are harmless. Run `comfy.py explain "lora key not loaded"`.
- Two LoRAs together give stripes or smeared faces: take them out one at a time to find the pair,
  then lower both.
- Keep each LoRA's page link, trigger word and strength in a text file with the same name beside
  it. They are hard to find again later.

## Keeping the folders tidy

- Two copies of one model under different names waste disk: ask the user before removing one.
- Another program has its own models folder: share it through `extra_model_paths.yaml`, see
  `install.md`, instead of copying the files.
