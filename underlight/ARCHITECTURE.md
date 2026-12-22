# How Underlight is built

Underlight is one ComfyUI custom node pack. Everything a person or their AI can do is an operation: a Python function in the part it belongs to. Three doors call the same operations, and what they make lands on the same sheets.

| Door | How it is reached |
|---|---|
| chat | `python cli.py mcp`, started by the person's own AI program |
| page | `http://127.0.0.1:8188/underlight/` |
| terminal | `python cli.py <operation> --name value` |

While ComfyUI runs, the chat and the terminal pass every call to it. While it is closed, operations marked `offline` still work.

## Parts

| Folder | Holds |
|---|---|
| `hub` | operations, doors, sheets, jobs, tasks, questions to the person, troubles, texts |
| `cards` | what the desk can do, one folder per card, and the operations that draw |
| `canvas` | turns a card into a laid-out graph for ComfyUI's editor |
| `editor` | what loads inside ComfyUI's own page. ComfyUI imports every `.js` file in it |
| `desk` | the page |
| `models` | the model list, downloads, and which model suits a computer |
| `machine` | reads the computer |
| `doctor` | checks and repairs |
| `setup`, `connect` | installing, starting, and telling the person's AI about the desk |
| `training` | making a style of one's own |
| `moss` | the fast MOSS-Image nodes |
| `trace`, `flats`, `keep`, `layers`, `export`, `poster` | picture work without a model |
| `dev` | a card that needs no model, offered when `UNDERLIGHT_DEV` is set |

A part imports another only through that part's `__init__.py`. Imports are relative. Nothing beyond ComfyUI's own Python packages is needed.

## Operations

```python
from typing import Annotated, Literal
from ..hub import Answer, Call, Next, Repair, Trouble, operation

@operation(writes=True)
def save_as(call: Call, sheet: Annotated[str, "Which sheet."] = "", kind: Literal["png", "psd"] = "png") -> Answer:
    """Save a picture to the person's folder."""
    ...
    return Answer({"file": str(path)}, Next("open_desk", {"sheet": sheet}, call.say("export.next.show")))
```

The docstring and the annotations are what an AI reads, so they say when to use the operation and what each value means. The answer carries at most one next step.

- `doors=("page",)` keeps an operation away from the chat and the terminal.
- `offline=True`: it works while ComfyUI is closed. Otherwise the hub answers `comfy_not_running`.
- `asks=function`: called with the same arguments, returns the facts for the text `ask.<operation>` when only the person may allow this. The page shows the question, and a yes runs the operation. On the page the person's own click is the yes.
- No operation runs longer than 45 seconds. Longer work is a task: `tasks.start(call, "download", work, total=bytes)`. `work` gets a `Progress` and calls `at(done)`, which also stops it when the person says so.

## Troubles

```python
raise Trouble("model_missing", Repair("get_ready", {"card": card.id}), model=name)
```

A trouble names what happened, carries the facts, and lists operations that repair it. Its words are `trouble.<code>` and `trouble.<code>.<repair>`. An exception that is not a `Trouble` is told as `our_fault` and logged.

What ComfyUI itself reports arrives as a `jobs.Failure`. A function marked `@jobs.explains` may turn one it knows into a `Trouble` with a repair.

## Texts

Each part keeps `texts/en.json`, `zh-Hans.json`, `zh-Hant.json`, `ja.json` and `ko.json`. Keys start with the part's name, `card.<id>`, `trouble` or `ask`. A test fails when a language lacks a key or a fact. `zh-Hant` is written for readers in Taiwan and is not converted from `zh-Hans`. The page speaks the person's language. The chat and the terminal speak English and the person's AI translates.

## Sheets

A sheet is one idea and all its versions, kept as `user/underlight/sheets/<id>.json`. The fields are in `hub/sheets.py`. `idea` is what the person said, `prompt` is what the model read, `written_by` wrote it, `touched` lists what the person set by hand. Only `sheets.new`, `add`, `change` and `update` write them, and every write reaches the open pages.

## Cards

```
cards/<id>/card.json      envelope, takes, gives, controls (five at most), choices
cards/<id>/graphs/*.json  the graph ComfyUI runs, with named nodes and a "_sheet" entry
cards/<id>/texts/         name, promise, and a name for every control, option and model
```

A node a card needs that ComfyUI lacks is a V3 node in its part, returned by that part's `nodes()` and listed in `nodes.py`.

A choice is one model's way to do the card's work: a graph, a bundle of `models/models.json`, the writing card for its prompt, and measured seconds by card size. The model files are named in `models.json` only. `_sheet.bind` says where each value goes: `{"prompt": ["pos.text"], "width": ["size.width"]}`.

## The page and the web interface

| Request | Answer |
|---|---|
| `POST /underlight/do/<operation>` with JSON and the header `X-Underlight: 1` | `{"ok": true, "result", "next"}` or `{"ok": false, "trouble"}` |
| `GET /underlight/operations` | the operations this door offers |
| `GET /underlight/picture/<sheet>/<version>?width=&part=` | the picture, reduced or in part |
| `GET /underlight/texts/<language>` | all texts of one language |
| `GET /underlight/`, `/underlight/page/<file>` | the page |

`?language=` overrides the browser's language. ComfyUI's websocket carries messages of type `underlight`: `{"kind": "sheet" | "progress" | "task" | "request" | "settings", ...}`.

## State on disk

`user/underlight/` holds the person's sheets and `settings.json`, where each part keeps its choices under its own name (`hub.settings`). `.state/` inside the pack holds how ComfyUI was last started, so the chat and the terminal can find it or start it again.

## Checking a change

`python check.py` runs every part's tests side by side, `python check.py hub cards` only those. Use the Python that runs ComfyUI.
