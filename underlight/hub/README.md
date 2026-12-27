# hub

Operations, the three doors, sheets, jobs, tasks, questions to the person, troubles and texts. How the pieces fit is in [ARCHITECTURE.md](../ARCHITECTURE.md).

## Add an operation

Write a function with `@operation` in your own part, import its module from the part's `__init__.py`, and add the words for its next step to your `texts/`. `far=True` lets another device in the network do it: without a word it may only look and draw (`operation` in `operations.py`), never answer a question or give a path. The connection tells who is far (`http_door.from_afar`); a reverse proxy on the same computer looks like this computer. A path to another computer is refused from an AI (`paths.py`). It is then on the page, in the terminal and in the chat, where it is a step of `do_more` or `read_more`. A name of its own in the list of tools needs a place in `_ALONE` in `toolbox.py`, and the list is full: another one has to leave. Try it with `python cli.py <operation> --help`. An operation of which a picture comes says `draws=True`: when it is refused, `wait` tells that instead of showing the older picture (`orders.py`). What begins a sheet of its own when no sheet is named stands in `anew`. An order that ComfyUI was too busy to take is refused in the chat program itself and travels with the next call (`Missed`). When a part has a page of its own, its text `page.<part>` names it, and a question of that part sends the person there.

## Load a file

`nearest.fetch(addresses, target, size, proof, report, note)` loads one public file, and every download of the pack goes through it. `nearest.also(address)` adds the places that keep copies. Never write a second loader: a new place is one line in `nearest.json`, and a line in the table of [PRIVACY.md](../../PRIVACY.md#what-underlight-sketchiii-asks-the-network-for). `setup/windows/fetch.ps1` follows the same rules with the same numbers, because the installer has no Python yet.

It begins at the first place. If that one is not `decent` after `listen` seconds, all others are heard for `trial` seconds while the first goes on writing, and the one that would be done first gives the rest. The numbers in `nearest.json`, and what they come from:

| Number | Why |
|---|---|
| `decent` 2 MB/s | good places gave 8 to 17 MB/s, bad ones 0 to 1 MB/s, hardly any lay between |
| `listen` 5 s, `trial` 8 s | the slowest good place needed 4 s to its first bytes and to reach its speed |
| `enough` 8 MB | a place that gave this much in a trial has shown what it can do; also how far a line reads ahead, and how much the file has to grow before the `tries` of a place begin anew |
| `worth` 10 s | what would be done by then is not compared |
| `better` 1.5 | changing for less costs more than it brings |
| `hush` 10 s | one place fell silent for 25 s in the middle and kept its line open |
| `again` 60 s, then twice as long each time | a line that is slow everywhere is compared about 10 times in 10 hours |
| `remember` 30 min | long enough for the 73 files of a trainer, short enough for a place that has a bad evening |
| `silence` 30 s, `crawl` 2 KB/s for `crawl_for` 60 s, `longest` 2 days | when a place is given up |
| `tries` 4 with `pauses` 1, 3, 8 s | before a place that breaks off is left alone |
| `large` 200 MB rests while `small` 64 MB comes, for `give_way` 60 s | a small file is what somebody waits for |

At 60 KB/s everywhere and three seconds to every first byte, a file arrives, also when the loader was ended in the middle. Listening to three other places costs about 1 MB a time there.

- No list by country or language. What is fast is measured where the person sits.
- A mirror may list a file and still refuse it. Load one large file from it before you add it, and fifty small ones: one place answered with a web page after that many.
- Wrong bytes from one place alone: that host is left out for `remember`, unless nobody else has the file. Wrong bytes from several: nobody can be blamed, so the file begins again and each place gives all of it or nothing. The fastest is still looked for.
- An answer that does not say its length is held back until there are 16 KB of it. A few words about a quota once became the beginning of a file.
- An archive that was packed anew has another length and the right contents. It is taken up to twice the length we know.
- Two programs may want the same file. Whoever waits keeps the part closed, because Windows does not rename a file that somebody has open.
- The request names nobody. Keep it that way: a test compares its headers.

## Try it

```
python check.py hub                                  no ComfyUI needed
UNDERLIGHT_COMFY=<ComfyUI folder> python check.py hub    kills and restarts a ComfyUI of its own
python hub/walk.py                                   every door of the desk that runs now
```

The last one needs ComfyUI started with `UNDERLIGHT_DEV=1`.

## What bites

- Some chat programs (Codex 0.146) do not show an AI any tool of ours until it searches for one. The words in the skill `underlight` are what makes it search.
- A text that a person can read names a sheet by its title. The facts of a trouble carry `sheet=paper.title`, the repairs carry the id.
- ComfyUI says `execution_success` before it writes the history. Read what a job made after the message that follows.
- ComfyUI sends progress and errors only to the websocket named by the job's `client_id`. When two connections use one name, the later one gets them, and closing the older one can silence both. That is why `reconcile` asks the queue.
- `POST /interrupt` leaves waiting jobs in the queue. `POST /api/jobs/<id>/cancel` handles both.
- A step that never asks whether it should stop runs to its end. `stop` then answers that it will stop soon.
- ComfyUI returns an unchanged graph from its cache without running it. `draw_again` therefore changes a value that nodes ignore.
- Windows refuses to replace a file that somebody is reading. `places.write` waits and tries again.
- The chat door owns its input and output. A program that is started without a `stdin` of its own would share them, so both point elsewhere while the door is open.

This part alone is the ground everything stands on; what one sees is the desk with Text to image.
Along come the page and the chat with Text to image.
`python cli.py take hub --into <ComfyUI>`
