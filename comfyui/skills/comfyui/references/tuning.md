# What the settings do, and the order to tune them

Start from the model family's tested settings, `comfy.py preset --guess <model file name>`, and
change one thing at a time with the seed fixed. `comfy.py sweep` renders the variations with the
same seed and puts them on one contact sheet; the user picks by eye.

## The settings

| Setting | What it changes | Too low | Too high |
|---|---|---|---|
| seed | the starting noise; same seed and same settings give the same image on the same setup | | |
| steps | how many denoising steps run | unfinished, noisy or soft image | slower, little or no gain |
| cfg | how hard the prompt steers each step | prompt ignored, flat or washed-out image | harsh colors, burnt contrast, artifacts |
| sampler | the method that takes each step | | |
| scheduler | how the noise levels are spread over the steps | | |
| size | width and height of the image | less detail | repeated subjects, extra limbs, broken anatomy |
| denoise | how much of a start image gets replaced; 1.0 is plain text-to-image | result stays close to the start image | start image ignored |
| LoRA strength | how much a LoRA pulls the image | no visible effect | distortions, the LoRA's look takes over |

## Things that surprise people

- **cfg 1 turns the negative prompt off.** At cfg 1.0 ComfyUI does not compute the negative side at
  all. Distilled and turbo models are made for cfg 1, so a negative prompt does nothing there;
  `run --negative` warns when the negative cannot work (cfg 1, or a graph that zeroes it). To use
  a negative prompt, use the model's base version at the cfg its card gives.
- **Ancestral and SDE samplers add fresh noise at every step** (`euler_ancestral`,
  `dpmpp_2m_sde`, `dpmpp_sde` and other names with `ancestral` or `sde`). Changing their step
  count changes the picture, not only its finish. To compare step counts, use `euler` or `dpmpp_2m`.
- **WebUI names hold two settings.** "DPM++ 2M Karras" is sampler `dpmpp_2m` with scheduler
  `karras`. `run --sampler "DPM++ 2M Karras"` sets both.
- **Size follows the model.** Each model was trained around one image area. Use the sizes
  `preset` prints; for a bigger final image, render at the model's size first, then upscale.
  Width and height that are multiples of 64 work for every family in the presets.
- **The same seed can differ between computers.** GPU type, PyTorch version and attention
  settings change pixels slightly; compare settings on one setup.
- **A repeated job may not run at all.** ComfyUI skips nodes whose inputs did not change. `run`
  reports such a job as cached; change the seed or a setting.

`lessons.md` has the settings mistakes we made ourselves, each with the check that catches it.

## Order to tune

1. Model and size from `preset`. Render one image: `comfy.py run F --count 1`.
2. Prompt: wording fixes more than settings do (picture-prompt skill).
3. cfg: three values around the preset, `comfy.py sweep F --vary cfg=4,5,6`.
4. steps: `--vary steps=20,28,36` with the chosen cfg.
5. Sampler and scheduler: only when the image has a problem the steps above did not fix; try the
   pair the model card names.
6. LoRA strength: `--vary <lora node id>.strength_model=0.6,0.8,1.0` (node id from `comfy.py inspect F`).

Keep the seed fixed during steps 3 to 6, then render a few seeds with the chosen settings
(`run F --count 4`) before calling the settings good: one lucky seed proves little.

## Look, then change

| The image looks | Try first |
|---|---|
| burnt, oversaturated, hard edges | lower cfg |
| flat, washed out, prompt ignored | raise cfg (not on a cfg-1 model: there, fix the prompt) |
| grainy or unfinished | more steps; the sampler and scheduler pair from the preset |
| two heads, repeated people, stretched bodies at big sizes | back to the model's size; upscale afterwards |
| black | `comfy.py explain "black image"` |
| the LoRA changes nothing | the LoRA was trained for another model family: `comfy.py doctor --comfy-dir <folder>` shows each LoRA's base |
| hands, faces or text broken | expected now and then; check each image (image-qa skill) and re-render or fix those parts |
