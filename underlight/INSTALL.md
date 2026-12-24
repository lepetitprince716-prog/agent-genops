# Setting up Underlight Sketchiii, for an AI that does it for somebody

Underlight is a drawing desk in the browser. ComfyUI does the drawing. You put both on the person's Windows computer, or only Underlight into a ComfyUI that is there already. No administrator rights are needed. Talk to the person in their language.

It was tried on Windows 11 with an RTX 5080. Windows 10, other cards, the ComfyUI desktop app and Stability Matrix have not been tried; say so if the person has one of them.

The commands are for PowerShell and cmd. In Git Bash put paths with a backslash into single quotes.

## 1. Fetch it

Skip this when the files are here already. Otherwise go to a folder of the person's where it may stay, such as Downloads, and run these two lines (about 30 MB). They work in every shell:

```
curl.exe -L -o underlight.zip https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip
C:/Windows/System32/tar.exe -xf underlight.zip
```

If your commands may not reach the network or write outside your own folder, ask the person to allow it.

From here on `INSTALLER` stands for the full path of `agent-genops-main\underlight\setup\windows\underlight.ps1` in that folder. If the files came another way, it is the `underlight.ps1` in the folder `setup\windows`.

Every command ends with 0 when it worked. Otherwise the last lines say what is wrong and what helps; read them to the person.

## 2. Look, and ask

`-Language` is what the person speaks with you: `en`, `zh-Hans`, `zh-Hant`, `ja` or `ko`. The desk speaks it too, whatever Windows is set to.

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -Check -Language en
```

This changes nothing. The answer holds what to ask the person and the line to run for each answer. Ask it all and wait. Leave a ComfyUI that is found there alone until the person has decided: it may belong to somebody else.

In ComfyUI 0.46 and 0.47 the nodes in the editor have no rulers.

## 3. Install it there

A ComfyUI of its own in a new folder. `D:\Underlight` is an example; on a computer that several people use, choose a folder below the person's own:

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -New "D:\Underlight" -Start -Background -Language en
```

It comes back at once. A small window asks the person for a yes: that is the left button, and its word is in the language of Windows. Then it goes on by itself for 10 to 25 minutes. Tell them both and end your turn, because they hear nothing while you wait or look again in a loop. When they write again, this line says how far it is, and at the end the address of the desk or what is wrong and what helps:

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -Progress "D:\Underlight" -Language en
```

The archive comes from the fastest of several places. Did the person load it already, or is another way faster? Then add `-From "<path of the file>"` to the `-New` line, or put the file beside `Install.bat` or into Downloads. Its name does not matter; its address is `archive.url` in `setup\engine.json`. `-NoShortcut` in that line leaves the desktop alone.

Into a ComfyUI that is there already:

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -Into "E:\ComfyUI_windows_portable" -Language en
```

The person says yes in a small window here too, and this command waits for it: tell them about the left button before you run it. It adds the folder `custom_nodes\underlight-sketchiii`, notes the language in `user\underlight`, and changes no file that was there. Then ask the person to close ComfyUI and start it the way they always do. If Underlight is in it already, that one is exchanged for this one: have them close ComfyUI before you run it.

Only one piece, for somebody who wants no more than titles on pictures (`poster`) or the doctor (`doctor`), needs no installer. Run this in the folder `underlight`, with the Python of that ComfyUI, then start ComfyUI again:

```
E:\ComfyUI_windows_portable\python_embeded\python.exe cli.py take poster --into "E:\ComfyUI_windows_portable"
```

## 4. See that it worked

The end says whether the page opened in the browser. If not, give the person the address. After `-Into`, ask for it with the Python of that ComfyUI:

```
E:\ComfyUI_windows_portable\python_embeded\python.exe -s E:\ComfyUI_windows_portable\ComfyUI\custom_nodes\underlight-sketchiii\cli.py open_desk
```

A path with spaces needs quotation marks, and in PowerShell an `&` before them.

If it reports a trouble, run the same line with `check_computer` instead of `open_desk`.

From here on `CLI` stands for that Python, `-s` and that `cli.py`. Every tool of the desk is a command: `CLI --help` lists them, `CLI help make` explains one.

## 5. The first picture

`anima-turbo` draws, `krea2-turbo` makes photographs. The person says yes on the desk:

```
CLI get_ready --model anima-turbo
CLI wait
```

`wait` answers after 45 seconds at the latest and says about how many minutes are left. Tell the person and end your turn; look again when they write. Once the model is there, ask them what they want to see:

```
CLI make --idea "a hen in a barn at night, its shadow is a dinosaur"
```

With an idea alone nothing is drawn yet. The answer tells you how this model wants to be written to. Write the words that way and send them:

```
CLI make --idea "a hen in a barn at night, its shadow is a dinosaur" --prompt "<your words>"
CLI wait
```

The picture stands on the desk. `CLI look` lets you see it too. The first one takes longer, because the model is being loaded.

## 6. Connect yourself

```
CLI list_ai
CLI connect_ai --program claude_code
```

`list_ai` names the programs it found, with the word that goes after `--program`, and the lines to add for any other.

The person says yes on the desk, because this adds one entry to your program's settings and copies the guides of the desk into its folder for skills, where it has one. Tell them both. A dated copy of the settings file is kept beside it. Then the person restarts your program once, and you have the tools `list_cards`, `make`, `look` and the rest. Until then the commands do the same.

## Take it out again

All of it, where this installer made the ComfyUI:

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -RemoveAll "D:\Underlight" -Language en
```

A small window asks the person, with the yes on the left again. Tell them, and end your turn. After their yes it saves the pictures, closes ComfyUI and puts the folder into the recycle bin. Never delete it with a command, not even after they said yes to you: that would be gone for good.

Only Underlight, out of a ComfyUI that stays. Ask first. This moves the one folder aside with a date in its name, takes our entries out of the AI programs, and leaves pictures and models where they are. Have them close ComfyUI before you run it:

```
powershell -NoProfile -ExecutionPolicy Bypass -File "INSTALLER" -Remove "E:\ComfyUI_windows_portable" -Language en
```

`CLI how_to_remove` says what lies where and how large it is.

## When it will not go

- Never switch off a protection of Windows, and never ask the person to. If Windows refuses `Install.bat`, use the commands above.
- No NVIDIA card, or one older than the GTX 16 and RTX 20 series: this ComfyUI does not run there. An older card can use another package from ComfyUI's release page; then use `-Into`.
- By hand: copy the folder `underlight` to `ComfyUI\custom_nodes\underlight-sketchiii` and start ComfyUI again. The desk is at `http://127.0.0.1:8188/underlight/`.
