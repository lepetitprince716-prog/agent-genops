# Setting up Underlight Sketchiii, for an AI that does it for somebody

Underlight is a drawing desk in the browser. ComfyUI does the drawing. You put both on the person's Windows computer, or only Underlight into a ComfyUI that is there already. No administrator rights are needed. Talk to the person in their language.

The commands are for PowerShell and cmd. In Git Bash put paths with a backslash into single quotes.

## 1. Fetch it

Skip this when the files are here already. Otherwise go to a folder of the person's where it may stay, such as Downloads, and run these two lines (6 MB). They work in every shell:

```
curl.exe -L -o underlight.zip https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip
C:/Windows/System32/tar.exe -xf underlight.zip
```

If your commands may not reach the network or write outside your own folder, ask the person to allow it.

From here on `INSTALLER` stands for the full path of `agent-genops-main\underlight\setup\windows\underlight.ps1` in that folder.

Every command ends with 0 when it worked. Otherwise the last lines say what is wrong and what helps; read them to the person.

## 2. Look

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -Check -Language en
```

This changes nothing. The answer holds `card`, `trouble` (empty, or the reason why a new ComfyUI cannot run here, for example an old driver), `folder` (a good place for a new one), `free`, `fetch`, `disk`, and `comfyui` (every ComfyUI found that is new enough).

## 3. Ask two things

1. Into which ComfyUI, if `comfyui` lists any, or into a new folder? Name the folder, 2.1 GB to download and 4.6 GB on the disk. Models come later, from 2 GB up, and the person is asked again before each.
2. Open the desk right away?

## 4. Install it there

A ComfyUI of its own in a new folder. With 2 MB/s it takes about 25 minutes, on a slow line hours, so run it in the background and tell the person how long it will be:

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -New "D:\Underlight" -Start -Language en
```

Progress is in `D:\Underlight\_setup\install.log`. If it stops, run the same line again: it goes on where it was.

The archive comes from the fastest of several places. Did the person load it already, or is another way faster? Then add `-From "<path of the file>"`, or put the file beside `Install.bat` or into Downloads. Its name does not matter; its address is `archive.url` in `setup\engine.json`.

Into a ComfyUI that is there already:

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -Into "E:\ComfyUI_windows_portable" -Language en
```

This adds one folder, `custom_nodes\underlight-sketchiii`, and changes no other file. Then ask the person to close ComfyUI and start it the way they always do.

Only one piece, for somebody who wants no more than titles on pictures or the doctor: [One piece alone](README.md#one-piece-alone). It needs no installer.

`-Language` takes `en`, `zh-Hans`, `zh-Hant`, `ja` or `ko`. `-NoShortcut` leaves the desktop alone.

## 5. See that it worked

With `-Start` the last line is the address of the desk, and the page is open in the browser. Without it, ask for the address with the Python that runs that ComfyUI:

```
"D:\Underlight\ComfyUI_windows_portable\python_embeded\python.exe" -s "D:\Underlight\ComfyUI_windows_portable\ComfyUI\custom_nodes\underlight-sketchiii\cli.py" open_desk
```

If it reports a trouble, run the same line with `check_computer` instead of `open_desk`.

The desk asks which pictures the person likes, and offers a model with its size. They press the download there. You can also start it with `cli.py get_ready --model anima-turbo` (5.6 GB); they say yes on the desk.

## 6. Connect yourself

With the same Python and `cli.py`:

```
... cli.py list_ai
... cli.py connect_ai --program claude_code
```

The person says yes on the desk, because this adds one entry to your program's settings. A dated copy of the settings file is kept beside it. Then the person restarts your program once, and you have the tools `list_cards`, `make`, `look` and the rest. Until then every tool also works as a command: `... cli.py --help`.

## Take it out again

Ask the person first. This moves the one folder aside with a date in its name, takes our entries out of the AI programs, and leaves pictures and models where they are:

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -Remove "D:\Underlight\ComfyUI_windows_portable" -Language en
```

## When it will not go

- Never switch off a protection of Windows, and never ask the person to. If Windows refuses `Install.bat`, use the commands above.
- No NVIDIA card, or one older than the GTX 16 and RTX 20 series: this ComfyUI does not run there. An older card can use another package from ComfyUI's release page; then use `-Into`.
- By hand: put the folder `underlight-sketchiii` into `ComfyUI\custom_nodes` and start ComfyUI again. The desk is at `http://127.0.0.1:8188/underlight/`.
