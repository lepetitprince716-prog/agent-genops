# ComfyUI on another computer

An extra step, only for when ComfyUI runs on one computer (the one with the GPU) and you run on
another, such as a laptop on the same home network. Everything else in this skill stays the same.

## Connect (user, then you)

1. ComfyUI on the GPU computer must accept other computers. The user adds `--listen` to its
   launch flags (where they go: `install.md`, Launch flags) and restarts ComfyUI. If Windows asks
   whether to allow it on networks, allow private networks only.
2. The user reads that computer's local address in its network settings. On a home network it
   usually begins with `192.168.` or `10.`.
3. Put it before every command, in place of HOST: `comfy.py --url http://HOST:8188 doctor`. Go on
   once doctor prints OK for ComfyUI. Setting `COMFY_URL=http://HOST:8188` in the terminal does the
   same for every command after it; write it into the user's shell settings only if they ask.

With `--listen`, every device on the network can use this ComfyUI, and ComfyUI asks for no
password. Keep it to the home network and never forward its port to the internet. Away from home,
connect through a VPN that both computers join, such as Tailscale.

## What changes

| Step | With ComfyUI on another computer |
|---|---|
| choosing a model | `pick.py --url http://HOST:8188` reads that computer's GPU memory and RAM; before ComfyUI is installed there, ask the user for both and pass `--vram` and `--ram` |
| downloading model files | the user downloads them on the GPU computer, into its `ComfyUI/models/` folders; nothing passes through your computer |
| checking the files | `doctor --comfy-dir` cannot read that folder from here. `models --find TEXT` shows what the server can load, and `doctor --workflow F` names what a workflow is missing |
| custom nodes | the user installs them on the GPU computer as `install.md` says, or with ComfyUI-Manager in the ComfyUI page where its security settings allow it |
| errors | `explain --prompt-id ID` reads a failed job from the server; for anything else, ask the user to copy the lines from that computer's console window |
| exporting a workflow | open the ComfyUI page in your computer's browser (`http://HOST:8188`); Comfy menu, File, Export (API) then saves the file on your computer |
| a model or LoRA that seems wrong | `models --find TEXT` from here; the family a LoRA was made for is on its download page (Base Model): ask the user for that page instead of reading the file |
| pictures | `run` fetches them to your computer as usual |
| starting, stopping, launch flags | only on the GPU computer: tell the user that one step and wait |

Never write shell commands for the user to run on the GPU computer to read its files, folders or
logs. Use the commands here with `--url`, the ComfyUI page in your browser, or ask the user for
the one line or page you need.

## More than one GPU computer

Several render computers, choosing one per job, a shared queue and handing work between agents go
beyond this skill. agent-genops' chapter on machine roles is a place to start:
https://github.com/lepetitprince716-prog/agent-genops/blob/main/docs/en/02-environment.md
