# setup

Puts Underlight on a computer, starts it, and takes it out again.

- `windows/Install.bat` opens the window (`window.ps1`, `window.xaml`). The window starts `underlight.ps1` in a second process and reads its small report file. An AI runs the same `underlight.ps1` with `-Check`, `-New`, `-Into`, `-Remove` or `-RemoveAll`; `../INSTALL.md` tells it how, and `told.ps1` holds what it reads in the answers. `-New` with `-Background` (`background.ps1`) goes on in a process of its own and `-Progress` reads its report, because AI programs end a long call. A small window asks the person first: AI programs that were only told to ask went ahead, or made the answer up.
- `-RemoveAll` (`away.ps1`) puts everything `-New` made into the recycle bin. An AI that was only told to leave that to the person deleted ten gigabytes for good. `removing.py` says what is ours; anything else in the folder stays.
- `engine.json` names the one ComfyUI we install, with its hash, the length of its longest path, what lies in its two upper folders (`came`), and the two models a person is asked about. A newer one means new numbers there and one full run.
- `windows/fetch.ps1` loads by the rules and numbers of `hub/nearest.json`: github.com, gh-proxy.org or gh-proxy.com, whichever is fastest here. An archive somebody loaded with a browser is found beside Install, beside the unpacked folder and in Downloads, by its size and hash, under any name, and so is `7zr.exe`, which only Windows 10 needs.
- `placing.py` copies our folder into a ComfyUI and moves an older one aside. `starting.py` starts ComfyUI for `open_desk` in a window that can be closed (`run_comfyui.py`), on the next free port, and keeps its words in `user/underlight/comfyui.log`.
- `start_here.py` is behind `Underlight.bat` and the shortcut.
- `build_zip.py <folder>` makes the file people download, from the files git knows.

## What bites

- `.ps1` files stay ASCII. Windows PowerShell 5.1 reads them in the system's old code page. Every word for a person comes from `texts/`.
- PowerShell names do not care about capitals: `$state` and `$State` are one variable.
- `Install.bat` starts PowerShell minimised, and Windows hands that on to the first window. `window.ps1` undoes it.
- `window_door.py` may run in a Python that never ran ComfyUI, without numpy or psutil. It loads only `setup`, `connect` and `hub`.
- `.state/begun.txt` beside the scripts names the folder of a setup that has not ended. `_setup/unpacking` says that files of its ComfyUI are still missing: nobody takes it for one, and the next start unpacks over it.
- A folder that Windows Explorer or a virus scanner looks into cannot be moved for minutes. ComfyUI is unpacked where it stays.
- An open ComfyUI holds files in our folder. `placing.only_when_closed` says so before anything is moved.
- When our folder is moved while ComfyUI runs, nothing can be read from it any more. Read words before `placing.aside`.
- The recycle bin takes no folder that holds a path of more than about 260 letters. Windows then asks whether it may go for good, so that warning is never switched off.
- The `tar` of Windows 11 opens `.7z`; the one of Windows 10 does not, so 7-Zip's own `7zr.exe` is fetched there.
- `UNDERLIGHT_START_WITH="--lowvram"` adds words to ComfyUI's start line from the next start on.

`python underlight/check.py setup` tests all of it without a download.

This part alone puts the desk on a computer and starts it.
Along come the page and the chat with Text to image.
`python cli.py take setup --into <ComfyUI>`
