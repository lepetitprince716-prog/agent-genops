# hub

Operations, the three doors, sheets, jobs, tasks, questions to the person, troubles and texts. How the pieces fit is in [ARCHITECTURE.md](../ARCHITECTURE.md).

## Add an operation

Write a function with `@operation` in your own part, import its module from the part's `__init__.py`, and add the words for its next step to your `texts/`. It is then on the page, in the terminal and in the chat, where it is a step of `do_more` or `read_more`. A name of its own in the list of tools needs a place in `_ALONE` in `toolbox.py`, and the list is full: another one has to leave. Try it with `python cli.py <operation> --help`.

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
