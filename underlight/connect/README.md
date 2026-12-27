# connect

Tells an AI program about the desk: one entry in its settings, a dated copy of the file first, and the same entry out again.

- `programs.json` holds what differs between programs: format, section, extra fields, and `one_list` where the command and its arguments stand in one list. Where a program and its settings lie is in `../machine/clients.json`. A new program needs a line in both, a sample in `samples/`, and a sentence `connect.then.<id>` in every language.
- `jsonc.py` and `toml.py` change one entry in the text and leave comments, order and spacing alone.
- `skills.py` copies the folders of `../skills/` that hold a `SKILL.md` into the program's skills folder and takes the same ones back. A connection without them is told as half done: a program that loads its tools late finds the desk only through the description of a skill.

## What bites

- Claude Desktop writes its settings from memory while it runs and drops what was added meanwhile. `keeping.py` waits until it has closed and puts our entry back.
- Undoing restores the dated copy only when nobody else changed the file since. Otherwise only our entry leaves.
- A settings file with a mistake in it is never written. The person is told where the mistake is.
- opencode writes `$schema` into a settings file that lacks it. After that, taking our entry out leaves the file with that line instead of putting it aside.
- Kimi's older command line is called `kimi` too and reads other files, so the name on the search path does not count as found.
- Tests and tries never use the real home folder: Windows tells it regardless of the environment, so hand a `Host` with other `folders` to `all_programs` and `one`.

This part alone lets an AI program that is on the computer draw Text to image with you.
Along come the page and the chat with Text to image.
`python cli.py take connect --into <ComfyUI>`
