# Mistakes we made, and the check that catches each

Each entry cost us time on our own renders. Most were a setting that did nothing and said
nothing, or a comparison that was not fair. Find the heading that matches what you see.

## A comparison that was not fair

**A repeat ran ten times faster.** The second run of the same graph and seed finished in under a
second: ComfyUI had reused its cached result, so the speed test compared nothing. Change the seed
in every arm of a speed test, or restart ComfyUI between arms. `run` reports a cached job.

**A setting seemed to change the details, and did nothing.** We read a softer look into
`ModelSamplingAuraFlow` shift 3 on a model whose built-in shift is already 3. Rendered in one run
with one seed, the two pictures were identical pixel for pixel; the difference we had seen came
from comparing two separate runs. Compare inside one `comfy.py sweep` (one seed, one machine),
and diff the files before judging thumbnails.

**The same seed gave another picture on another computer.** Two machines, the same graph and
seed, two different pictures. A1111 and Forge also draw different noise from a seed than
ComfyUI does. Compare settings on one machine, and do not expect a WebUI picture to come back
exactly in ComfyUI.

**The settings we wrote down were not the ones that ran.** A notes file said 35 steps and cfg 4.5;
the graph saved inside the PNG said 30 and 4.0. Read the settings from the image itself:
`comfy.py inspect IMAGE.png`.

**A replay of a shared picture came out with another composition.** One LoRA was a different
version under the same name, and a `<lora:name:0.8>` left in the prompt was read as plain text.
Match every file by its hash first (Civitai shows the first 10 characters of the SHA-256 as
AutoV2), load LoRAs with LoRA nodes, then map the sampler names (`--sampler "DPM++ 2M Karras"`).

## A setting that did nothing, with no error

**The negative prompt did nothing.** A long list of anatomy words had no effect because the model
ran at cfg 1, where ComfyUI skips the negative side. `run --negative` warns about it.

**Skip Layer Guidance did not skip on MOSS-Image.** We put layer 22 in `double_layers`. MOSS-Image
has only single blocks, so that layer was never skipped and nothing said so. Put the layer numbers
in `single_layers`.

**A LoRA loaded with no warning and scribbled over the picture.** It was made for a community
version of the same model with a different number of blocks, so its weights landed on the wrong
layers. A LoRA for another family prints `lora key not loaded` (`comfy.py explain "lora key not
loaded"`); one for another version of the same family may print nothing. Use the exact base model
the LoRA's page names.

**A style LoRA did nothing until its trigger word was in the prompt.** Without the trigger the
picture stayed a photo; with it the drawn style appeared. Copy the trigger word exactly as the
LoRA's page gives it, underscores included.

**A fixed negative prompt weakened the LoRA.** Our test negative (`signature, watermark, text`)
named things that were in the LoRA's training captions, and in a small test the LoRA looked weaker
with it. Before judging a LoRA, take out negative words that overlap with its training tags.

**Turbo applied twice.** Some community checkpoints already have a turbo or style LoRA merged in;
adding that LoRA again applies it twice. Read whether the checkpoint's page says turbo or a style
is baked in before adding one.

## Repairs and LoRA stacks

**A repaint drew the extra toe more clearly.** At denoise 0.35 to 0.45 a repaint keeps the shape
and the count and only cleans up the drawing. A wrong number of fingers or toes needed 0.6 to 0.75
and a few seeds: `comfy.py fix IMAGE.png --at X,Y --denoise 0.65`. On MOSS-Image, hand repaints at
0.6 and above came out worse in our tests.

**A repaint grew a new hand.** We repainted a large tile that was mostly background; the prompt
still said "waving", so a hand grew out of the trees. Repaint only around the broken part
(`fix --at`). For a broken pose or an extra limb, render a new seed instead of repainting.

**Two LoRAs together gave stripes.** Two style LoRAs at high strength striped the stockings; each
one alone was clean. Take LoRAs out one at a time to find the pair, then lower those two to about
0.5 to 0.6.

## The server

**Black images after hours of running.** An image-to-image graph that worked in the morning gave
black pictures in the afternoon, with `invalid value encountered in cast` in the console. A
restart fixed it; replaying the day's steps one by one did not bring it back. Restart before
looking for a deeper cause (`comfy.py explain "black image"`).

**The same graph and seed changed after an IP-Adapter run.** The node patched the model held in
memory, and unloading models did not undo it. `comfy.py free` also clears the node cache: run it
after any node that patches the model.

**The GPU stayed full after the job was stopped.** On Windows, stopping the service left the
`main.py` process alive and holding the memory. Look for leftover python processes in
`nvidia-smi`, and run `comfy.py free` when a batch ends.

**A ComfyUI on another computer refused the script but worked in the browser.** The script
inherited the system proxy, and the proxy dropped requests to the machine's bare name. Use the
machine's IP address: `comfy.py` skips the proxy for localhost and private addresses, not for
names.

**A quantized model striped the picture or ended without a traceback.** A 4-bit file gave
stripes; an fp8 weight setting on a model with parts that do not support fp8 ended the process
silently. Get the picture right with the bf16 file first, then try a smaller one.
