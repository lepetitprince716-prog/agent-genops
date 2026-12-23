---
name: image-qa
description: Puts many finished ComfyUI pictures on one review sheet where the user clicks the parts that need a repaint (a broken hand or foot, a face, anything), then repaints those parts with each picture's own workflow through comfy.py. Flags broken renders (one flat color). Use it after a batch rendered through the API, when the user asks to check or fix hands, feet or other parts of PNG files, or before showing renders to anyone. Not in the Underlight desk, where the person marks the place on the sheet and the card circle_it changes it.
license: Apache-2.0
---

# Review sheet and repaint

`scripts/qa.py` puts PNG pictures on a review sheet. The user clicks the parts that need a repaint
and sends back the `comfy.py fix` commands the sheet lists. Run it by its full path:
`python3 /full/path/to/this/skill/scripts/qa.py prepare IMAGE.png --out qa`.
It needs Python 3.10+ and the comfyui skill: the plugin and this repository already provide it;
when copying skills by hand, copy the folder that holds the comfyui skill's `SKILL.md` and
`scripts/` (`comfyui/skills/comfyui` in this repository) beside this skill's folder, keeping the
name `comfyui`; the top-level `comfyui/` folder of the repository is not that folder. A NEXT line
that is a command is complete: run it as printed. On Windows the quoting is for PowerShell: do not
run these commands in cmd.exe, which does not read single quotes.

## Hard rules

1. Never judge a picture yourself: do not count fingers, and do not call anything broken, clean or
   fixed. In our tests a vision model's notes did not reliably tell broken hands from good ones;
   the user decides on the sheet.
2. A request to check or fix a picture always starts with the sheet. After you show it, stop and
   wait for the user.
3. Run only the commands the user sends, exactly as sent. Never pick a part to repaint yourself;
   if you see a problem, tell the user so they can mark it.
4. Use the server the user gave. Never switch to an address found in old sheets or files; if that
   server cannot repaint, tell the user and ask.
5. Write notes only when the user asks for them. Notes never start a repaint.

## Steps

1. **Prepare.** `qa.py prepare IMAGE.png [IMAGE.png ...] --out qa`. Add `--url` when the server is
   not at the default address, so the commands on the sheet reach it. A picture that is one flat
   color is a broken render: render it again.
2. **Show the sheet, then stop.** Run the `webbrowser` line it prints, or give the user the path
   of `qa/sheet.html`, and end your turn. The user clicks the parts to repaint and sends you the
   commands from the bottom of the sheet.
3. **Repaint.** Run each command the user sends exactly as sent. Each writes a new file next to the
   original.
4. **Check again.** Put the new files on a sheet with `qa.py prepare` and show it to the user.

## Optional notes

Only when the user asks for them. If your model can see images (an image you open is not shown
as `[Unsupported Image]`), `qa.py notes qa` lists, for each picture, the files to open and where
to save your notes. Follow `references/checklist.md`, then `qa.py sheet qa` puts the notes on the
sheet. Notes help the user look; they never start a repaint.

## Rules

1. Repaint one area at most twice. If it is still broken, render the picture again with a new seed.
2. Keep the originals; `fix` writes new files.
3. Only a PNG saved by ComfyUI carries its workflow. The sheet shows which pictures cannot be
   repainted.
