# doctor

Says what is wrong with this computer, ComfyUI, its packs, its model files and the last picture, and repairs one thing at a time. It also works while ComfyUI is closed: `python cli.py check_computer`.

    python cli.py check_computer                  what is wrong, worst first
    python cli.py check_computer --report true    with a report for a forum or another AI
    python cli.py repair --id <id>                repair one of them
    python cli.py repair --id <id> --undo true    put it back

## Add a check

    @check("disk")
    def disk(around: Around) -> Iterator[Wrong]:
        if ...:
            yield Wrong(Trouble("disk_full", drive="D:"), "stops")

`@check("start", "closed")` runs only while ComfyUI is closed; `"running"` and `"free_card"` work the same way. `Around` holds what the checks look at, read once. All checks run side by side and have 6.5 seconds; a late or broken one is told as not looked at, never as fine. The check needs `doctor.check.<id>` in the texts, the trouble `trouble.<code>`.

Weights: `shut` (ComfyUI does not start), `stops` (nothing can be drawn), `spoils` (what is drawn is wrong), `slows`, `watch`.

## Add a repair

    @mends("pack_twice", asks=True)
    def put_aside(around: Around, wrong: Wrong) -> Done:
        with aside.changing(around.call, wrong.id) as hand:
            hand.off(around.packs[wrong.about], ".disabled")
        return Done("pack_aside", {"pack": wrong.about})

The check then yields `mendable("pack_twice", ...)`, which offers the repair. Everything goes through `Hand`: it renames, never deletes, writes down where things were, and goes back by itself when the repair fails halfway. Afterwards all checks run again; `repaired` is said only when the trouble is gone. What shows later says so with `later`.

With `asks=True` the person is asked first, with `doctor.ask.<code>`.

## Add an explanation

    @says(r"No space left on device|WinError 112")
    def disk_full(around, failure, found) -> Trouble | None: ...

In `explaining.py`. The pattern is searched in ComfyUI's own words. Take them from a real run and add them to `samples/`. Return None when the words turn out to mean something else; what nobody explains reaches the person as ComfyUI said it.

Messages without a rule here are looked up in `known_messages.json`. It is copied from the toolbox's `comfyui/skills/comfyui/data/errors.json` by `python underlight/doctor/copy_known.py`. To add one, name its id and a sentence in `known_messages.py`, write the sentence in the five languages, and run the script.

A new exception can hide the one it came from, and ComfyUI passes on only the last. `around.window` holds what ComfyUI wrote; `after_a_full_card` looks there for the first one.

## How ComfyUI ended

`last_end.py` tells how a ComfyUI that was up ended by itself. It needs one of three proofs: the error that `at_work.py` caught on its way out, Python's last cry in our window, or an exit code that no closing hand leaves behind. Without a proof nothing is said. A pack is named only when ComfyUI's own cry shows that the pack's code ran last, or when the node's answer ended ComfyUI, and never when the card was full. An exit code proves nothing against anybody: the node at work is told as the place, and the cause as not certain.

A node that ran well afterwards is no longer named. `at_work.py` keeps that in `.state/doubts.json`; one whose answer ended ComfyUI has to run while a page listens, because without a page ComfyUI writes no answer down.

`at_work.py` runs inside ComfyUI and writes down the node before it begins, in `.state/at_work.json`. `diary.py` keeps the run before this one under `before`, so the reason is still told after ComfyUI has been started again, once.

A ComfyUI that broke down can stay as a process and keep the card. `setup/starting.py` recognises it with `broken_down` and ends it with `end_broken`. Slow is not broken. All of this has to come together: a cry with the frames of ComfyUI's own `main.py`, not one word after it, no answer, and a process that does nothing for about five seconds.

A ComfyUI that only does not answer is busy. The chat and the terminal hear `comfy_is_busy` before three seconds are over (`hub/client.py`), and the page asks a tiny question beside every long one (`desk/page/server.js`).

`trouble.<code>` is read by somebody who has never seen a terminal: no path, no exit code, and always the next step. Exact words belong into `trouble.<code>.details`, which the page folds away and an AI gets in the next line.

## Add a silent fault

A rule in `silent.py` reads a graph and gives the graph without the fault. Which text encoder, VAE and sizes belong to a model stands in `families.json`.

## Try it

`break_it.py` breaks a bench on purpose and puts it right again:

    python underlight/doctor/break_it.py                    what can be broken
    python underlight/doctor/break_it.py pack_stops_start

It refuses anything but a ComfyUI started with `--base-directory` on a port other than 8188. A new fault is a generator in `faults.py`: break, `yield`, put right. `test_faults.py` runs them all.

## What bites

- ComfyUI writes no log file, only our own window keeps one. `prestartup_script.py` starts a diary that follows which pack is being loaded; that is how a pack that ends the process is known by name. The name is written before the pack's first line runs: somebody who only looks now and then blames the pack before it. A pack that comes earlier in the alphabet and ends the process in its own prestartup script leaves no trace there. The doctor then only knows which packs are new since the last good start, and finds the culprit by trying.
- A pack that raises an error does not stop the start, ComfyUI catches it. Only `sys.exit`, a crash or waiting for ever does.
- Trying the start uses `--quick-test-for-ci`: ComfyUI loads every pack and ends before it opens its port. Our own pack is left out, so that the note of the last real start stays.
- `sys.modules` gets a pack's path with every `.` written as `_x_`.
- ComfyUI keeps the files of loaded models open, and Windows does not move an open file. `/free` comes first.
- Connecting to a closed port takes two seconds on Windows. To see whether a port is taken, take it.
- A model put aside as `.damaged` keeps its space on the drive until the person throws it away.
- The page asks for the person's yes. While ComfyUI is closed a terminal and a chat with a window for questions ask by themselves (`Call.can_ask`); any other is told to open the desk, or what to type in a terminal.
- A slow computer is not a broken one. `try_start` calls a start hanging only when it wrote, calculated and read nothing for 15 seconds, and a pack is put aside only after a start with that pack alone stopped or hung. Without `psutil` only the output is seen.
- "Windows fatal exception" is often survived. Only "Fatal Python error" with nothing said after it, or an exit code, is an end.
- A program that ComfyUI starts writes into the same window, its crash too. The frames of `main.py` tell them apart. A copy that Linux makes of the process has these frames as well, so its cry gets another heading.
- A progress bar leaves its line open, and a cry then begins in the middle of a line.
- Once a node left something that ComfyUI cannot write down, `/history` answers 500 until the next start.
- A ComfyUI started without our window leaves no words and no exit code. Then only an error that Python itself raised is known. The exit codes 0 and 1 are also what closing it leaves.
- `repair` says `fine` and `repaired` only when every check it depends on was in time.

This part alone checks the computer and ComfyUI, and repairs what it can.
Along come the page and the chat with New picture.
`python cli.py take doctor --into <ComfyUI>`
