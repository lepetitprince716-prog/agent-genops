# From no ComfyUI to the first picture

For a user who has never installed ComfyUI. Go one step at a time. "User" marks a step that needs
their hands: tell them that one step and where to click, then wait until they say it is done.
"You" marks a step you run. Downloads and installs wait for the user's yes, as SKILL.md says.
If ComfyUI is to run on another computer than you, follow `remote.md` as well: the user installs
and downloads on that computer, and you connect with `--url`.

## 1. What this computer can run (you)

Run the model-picker skill's `pick.py` with no flags. It reads the GPU memory and system RAM
itself; when it cannot, ask the user for both numbers and pass them as it says. Show the user what
it printed and let them pick one build. Stop until they have picked.

ComfyUI going on another computer: `pick.py` with no flags reads your own computer, not that one.
Ask the user for that computer's GPU memory and RAM (on Windows: Task Manager, Performance) and run
`pick.py --vram GB --ram GB`.

Without the model-picker skill: ask for the GPU and its memory, and pick no model yourself.

## 2. Install ComfyUI (user)

| The computer | Install |
|---|---|
| Windows, or a Mac with Apple silicon | the desktop app from https://comfy.org/download |
| Windows, and the user wants no installer | the portable build, see `install.md` |
| Linux | the manual install in `install.md`; you may run its commands after the user's yes |

The desktop installer asks where to keep ComfyUI's files. Tell the user to keep the default and
to tell you that folder: the model files go in its `models` folder, and `doctor --comfy-dir` needs
it later.

When the user has opened ComfyUI, run `comfy.py doctor`. Go on once it prints OK for ComfyUI.

## 3. The model files (user)

The easy way is ComfyUI's own template for the build the user picked:

1. The user opens the Comfy menu (the Comfy logo at the top of the left sidebar), Browse
   Templates, searches for the build's name, for example `Anima` or `Z-Image Turbo`, and opens its
   text-to-image template. ComfyUI lists the files it is missing.
2. Before anything is downloaded, compare that list with the files `pick.py` printed.
   - The same file names: download them from the list. The desktop app saves each one in the
     right folder; in a portable or manual install each file has a download link, and the user
     moves the file into the folder the list names, under `ComfyUI/models/`.
   - A different file for the same part (another version or size of the model): download the
     one `pick.py` printed, from its page into the folder printed beside it, and skip the
     template's. After pressing R, the user clicks the file name in that loader node of the
     template and picks the downloaded file.
   - `pick.py` marked the build GGUF: it needs the ComfyUI-GGUF custom node pack (install it after
     the user's yes, see `install.md`) and that pack's Unet Loader (GGUF) node in place of the
     template's Load Diffusion Model node, wired the same way.

Then the user presses R in the ComfyUI page, and you run `comfy.py doctor --comfy-dir <the
ComfyUI folder>`: it finds files in the wrong folder and downloads that stopped half way.

## 4. One picture in ComfyUI (user)

The user types a few words into the template's prompt box and presses Run. If an error shows,
ask them to paste it and run `comfy.py explain "<the error text>"`.

## 5. Hand the workflow to the tool (user, then you)

1. The user opens the Comfy menu, File, Export (API). The browser saves a `.json` file to its
   download folder; ask the user to move it into the folder you work in, or to tell you its path.
2. Run `comfy.py doctor --workflow <that file>` and fix each FAIL with its NEXT line. A NEXT line
   that downloads or renders waits for the user's yes.
3. Ask what picture they want. Write the prompt with the image-prompt skill if it is installed,
   then run `comfy.py run <that file> --prompt "..." --count 1` and give the user the image path.

## After the first picture

| Next | Where |
|---|---|
| more pictures | `run ... --count N`, one image first |
| LoRAs and other model files | `models.md` |
| settings for this model | `comfy.py preset --guess <model file name>`, then `tuning.md` |
