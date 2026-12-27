# How Underlight is built

Underlight is one ComfyUI custom node pack. Everything a person or their AI can do is an operation: a Python function in the part it belongs to. Three doors call the same operations, and what they make lands on the same sheets.

| Door | How it is reached |
|---|---|
| chat | `python cli.py mcp`, started by the person's own AI program |
| page | `http://127.0.0.1:8188/underlight/` |
| terminal | `python cli.py <operation> --name value` |

While ComfyUI runs, the chat and the terminal pass every call but `open_desk` to it. While it is closed, operations marked `offline` still work.

`import underlight` happens at the start of every terminal call and every chat. It loads neither Pillow, numpy, torch nor aiohttp: the functions that use them do.

## Parts

| Folder | Holds |
|---|---|
| `hub` | operations, doors, sheets, jobs, tasks, questions to the person, troubles, texts |
| `cards` | what the desk can do, one folder per card, and the operations that draw |
| `words` | puts a sentence into English for a model that reads nothing else |
| `circle` | changes one marked place of a picture and keeps every other pixel |
| `change` | changes a whole picture by one sentence |
| `beyond` | lays larger paper around a picture and draws on into it, ring after ring |
| `finish` | makes a picture larger, and draws its faces and hands once more, more clearly. A wrong hand stays wrong |
| `apart` | takes a picture apart into layers |
| `cast` | the same person again in another picture |
| `moving` | short clips: from words, from a picture, between two pictures |
| `light` | one or two lamps over a picture: only light and shade change |
| `grade` | other colours for a picture or a clip: exposure, contrast, warmth, a pull for each tone, looks, `.cube` files |
| `solid` | a drawn thing as a 3D model: turned on the page, saved for Blender or a printer, with bones, on the stage |
| `stage` | grey shapes, people in poses, a camera and a lamp, set up before a picture is drawn; also in Blender |
| `workshop` | cards a person made: of a workflow they found, or of what they just did |
| `drawings` | takes a drawing off its paper, lines from a picture, flat colours under lines |
| `ink` | a line drawing from words, in one of five hands, and lines made thicker or thinner afterwards |
| `canvas` | turns a card into a laid-out graph for ComfyUI's editor |
| `editor` | what loads inside ComfyUI's own page. ComfyUI imports every `.js` file in it |
| `locales` | the pack's nodes in other languages |
| `desk` | the page |
| `fonts` | every typeface, size, line height and space of page and editor, and whose language a line is in |
| `models` | the model list, downloads, and which model suits a computer |
| `drawers` | the drawers of the desk: styles, models, earlier pictures |
| `packs` | node packs made by others: tried in a second ComfyUI, added and taken back as a set |
| `machine` | reads the computer |
| `doctor` | checks and repairs |
| `setup`, `connect` | installing, starting, and telling the person's AI about the desk |
| `training` | making a style of one's own |
| `addons` | switching add-ons on and off. They lie in `addons/` beside the pack, or in `extras/` inside it once installed, and nothing of one runs while it is off |
| `skills` | the pages an AI reads before it works the desk, words an idea or trains a style |
| `moss` | the fast MOSS-Image nodes |
| `poster` | words set on a picture with real type, and the browser that draws them |
| `trace`, `flats`, `keep`, `layers`, `export` | picture work without a model |
| `dev` | a card that needs no model, offered when `UNDERLIGHT_DEV` is set |

## Layers

Every part can be taken alone, so a part imports only what stands in a row below its own, also inside functions, and only names in the `__all__` of that part. `setup/test_layers.py` reads this table and all imports. A part below that needs one above it says `packs = Handed("packs")` (`hub/handed.py`), and `packs` hands itself in when it loads.

| Parts |
|---|
| `grade`, `solid` |
| `apart`, `export`, `ink` |
| `drawings` |
| `beyond`, `change` |
| `cast`, `finish`, `training`, `workshop` |
| `addons`, `editor`, `light`, `packs`, `poster`, `stage` |
| `circle`, `desk`, `doctor`, `drawers`, `moving` |
| `cards`, `setup` |
| `connect`, `models` |
| `canvas`, `machine`, `trace`, `words` |
| `dev`, `flats`, `fonts`, `hub`, `keep`, `layers`, `moss`, `skills` |

Imports are relative. Nothing beyond ComfyUI's own Python packages is needed.

## Operations

```python
from typing import Annotated, Literal
from ..hub import Answer, Call, Next, Repair, Trouble, operation

@operation(writes=True)
def save_as(call: Call, sheet: Annotated[str, "Which sheet."] = "", place: Annotated[Literal["mine", "web", "layers"], "Where it is going."] = "mine") -> Answer:
    """Save one file where the person finds it, cut and prepared for its place."""
    ...
    return Answer({"file": str(path)}, Next("open_desk", {"sheet": sheet}, call.say("hub.next.show_person")))
```

The docstring and the annotations are what an AI reads, so they say when to use the operation and what each value means. The answer carries at most one next step.

- An argument that takes a list of words takes one word too, and `setting` for `settings` or the other way round: an AI remembers them as the same.
- `doors=("page",)` keeps an operation away from the chat and the terminal.
- `offline=True`: it works while ComfyUI is closed. Otherwise the hub answers `comfy_not_running`.
- `asks=function`: called with the same arguments, returns the facts for the text `ask.<operation>` when only the person may allow this. The page shows the question, a chat program that has a question window shows it there, and the terminal asks y/n when a person is typing. While ComfyUI is closed only these two can ask; the others hear `ask_on_the_desk`. A yes runs the operation. What came of it is kept in `answers.json`, because a yes may close ComfyUI: `wait` of the chat and the terminal goes on until ComfyUI is back (`setup/coming_back.py`). On the page the person's own click is the yes, unless `asks_page=True`. No operation offered to the chat or the terminal takes a yes as an argument.
- No operation runs longer than 45 seconds, and one that waits asks `call.patience` how long this caller can. Longer work is a task: `tasks.start(call, "download", work, total=bytes)`. `work` gets a `Progress` and calls `at(done)`, which also stops it when the person says so. A `next` in its result, a `Next`, is told by `wait` once the task is done.

## Troubles

```python
raise Trouble("model_missing", Repair("get_ready", {"model": name}), model=name, size=told_size(bytes), terms=terms(name))
```

A trouble names what happened, carries the facts, and lists operations that repair it. Its words are `trouble.<code>` and `trouble.<code>.<repair>`. An exception that is not a `Trouble` is told as `our_fault` and logged.

What ComfyUI itself reports, when it refuses a graph and when a node fails, arrives as a `jobs.Failure` with the exception, the node, the trace and the graph. A function marked `@jobs.explains` may turn one it knows into a `Trouble` with a repair.

A fact that is itself a text travels as `{"text": key, ...its facts}`. A trouble kept on a sheet carries its `code` and `facts`, so whoever shows it words it in the reader's language. `sheet` messages on the websocket carry the words of the moment it happened.

## Texts

A part keeps its texts in `texts/en.json`, `zh-Hans.json`, `zh-Hant.json`, `ja.json` and `ko.json`. Keys start with the name of a part or of a tool on the page, `card.<id>`, `page`, `trouble` or `ask`. A test fails when a language lacks a key or a fact. `zh-Hant` is written for readers in Taiwan and is not converted from `zh-Hans`. The page speaks the person's language. The chat and the terminal speak English and the person's AI translates.

## Sheets

A sheet is one idea and all its versions, kept as `user/underlight/sheets/<id>.json`. The fields are in `hub/sheets.py`. `idea` is what the person said, `prompt` is what the model read, `written_by` wrote it (`this computer` when it put the sentence into English itself), `touched` lists what the person holds, set by hand or named in a chat. `given_back` holds values the next version starts with instead of its own. Only `sheets.new`, `add`, `turn`, `change` and `update` write them, and every write reaches the open pages.

An empty sheet id means the last one. For the page and the terminal that is the newest on the desk. A conversation has its own, which its own process remembers (`Call.talk`), until the person changes another on the page or in the editor (`sheets.in_hand`). `read_sheet` prefers the one open on the page.

A version holds everything a card made as `pieces`, in the order they are counted: `Piece(file, kind, facts)`. `kind` is `picture`, `clip`, `model`, `sound` or `other`, and `file` lies in ComfyUI's output folder. `picture` is the cover, the one that stands for the version in small. A wall of drafts is one version with many pictures. `jobs.start(..., facts=[{"seed": 1}, {"seed": 2}])` says what is special about each. `look`, `save_as` and the picture address take a `number` that starts at 1. When the drawing of several ends early, each that arrived keeps its number, the places of the others stay empty, and the first that is there is the cover. A sheet written before pieces existed opens with its picture as its only piece, and fields from a later version of this pack are left out when it opens.

## Two hands on the same values

A person and an AI turn the values of one sheet, in the editor, on the page and in chats, before anything is drawn. What was turned lies on the version it goes on from, as `turned`: `{"cfg": {"to": 6, "was": 4.5, "by": "person", "why": "", "held": true, "over": null}}`. It is no version. The next picture takes it in, `give_back` or turning back takes it away, and what is turned while a picture is being begun goes on with that one (`hub/turned.py`). `idea`, `prompt` and `model` are turned like values. `Sheet.outside` names what lies on the sheet to be turned, `null` for what the card brings; every new version keeps it.

Each door has the same four functions, in `editor/live.js` and `desk/page/live.js`:

| | |
|---|---|
| `values()` | `{ cfg: { value, was, by, why, held, turned, outside }, ... }` for the sheet in front. `held`: the person's, yellow. `turned`: not drawn yet. `by`: `person`, the name of an AI, or empty |
| `turn({ cfg: 6 }, { still })` | the person's hand. It shows at once and is sent ten times a second at most, always with the last value. `still: true` while the finger is down |
| `heed(act)` | `act(values)` now and whenever a value changed, whoever changed it. Returns a function that ends it |
| `layOut(['cfg', 'steps'])` | exactly these lie on the sheet to be turned. Without names those of the card come back |

`knobs_of(sheet, card, model)`, for the page and the editor, says what can be turned on the sheet in front, in the order it is shown. Both ask it when a sheet, a version, a model or a style comes, and after letting go:

```json
{"knobs": [{"id": "cfg", "kind": "number", "name": "CFG", "low": 1, "high": 3, "step": 0.1, "tested": 1, "ends": ["softer", "harder"], "usual": true}],
 "writes": [{"id": "negative", "name": "Leave out", "above": {"cfg": 1}}],
 "takes": {"seconds": 1.7, "five": 8, "quick": true, "at_once": true}}
```

`kind` is `number`, `choice` (`tried`, `all`, and `words` where a value has a name for people), `size` (`width`, `height`, `shapes`), `switch` or `seed`. A worn style is `{"id": "strength", "style": <file>, "title": <its name>}`; it is turned as `styles`, and a `size` as `width` and `height`. `usual` lie outside while `Sheet.outside` is `null`: five at most, and the seed, which always lies there. What a card takes as a list, such as its lamps, brings knobs with `of` (the setting that holds the list) and `at` (the place in it), and `places` beside `knobs` names those places: `{"lamps": [{"name": "Lamp 1"}, {"name": "Lamp 2", "begins": {...}, "away": "Remove lamp"}]}`. They always lie outside, count for none of the five, and are turned as the whole list. `tested` and `ends` are missing where nobody knows them. `brought` is there when the sheet holds a value that cannot be drawn with here: `{"was": {"steps": 0}, "now": {"steps": 6}, "say": "..."}`. `step` is for the ruler; a typed number stays as typed, within the range, unless `step` is whole. `takes.seconds` is missing where nobody drew this here or on such a card; `at_once` says that letting go draws.

Each door also has `knobs()`, `giveBack(names)`, `tryFive(id, style, values)`, `pickOne(number, version)` and `putBefore()`. `values` are given only by somebody who wants five of their own. `desk/page/knobs/README.md` has the whole list.

An AI uses `turn_values(settings, why, rulers, prompt)`; `read_sheet`, `look` and `wait` tell it `turned_and_not_drawn_yet` in one line. `wait` with nothing being drawn ends when the person has turned something and let go for 0.7 s.

On the server: `turn_by_hand` and the websocket message `turned` (`sheet`, `version`, `turned`, `outside`, `turns`, `still`, `hand`). `turns` only grows, so news with a smaller number is old. A page takes no news for a value its own hand is on.

Letting go draws by itself where this computer has drawn the card in 5 s or less, until the person chooses with `draw_at_once`. The next turn stops that drawing, and a picture stopped like this leaves nothing in the stack.

## Drawing

`jobs.start(call, graph, sheet, version)` queues a graph and follows it by the messages on ComfyUI's websocket. The queue and the history decide: they are read at every reconnection and whenever the messages stop, so an end nobody heard is still found. The graph is kept, and `draw_again` runs it once more into the same version, brought up to date by the functions marked `@jobs.renews`. After ComfyUI was closed in the middle, the version fails with `drawing_lost` and that repair. `stop` takes only our own jobs out, waiting or running.

## Cards

```
cards/<id>/card.json      envelope and place in it, takes, gives, controls (five at most), choices
cards/<id>/graphs/*.json  the graph ComfyUI runs, with named nodes and a "_sheet" entry
cards/<id>/texts/         name, line, example, and a name for every control, option and model
cards/<id>/wishes.json    everyday words for what it does, in five languages
cards/<id>/from.webp      what it was given, and to.webp what it made of it
```

`takes` names what a card works on, by kind: `{"idea": "words", "mark": "mark"}`. Each kind other than words has one function, marked `@cards.kind("mark")` in the part that knows it. It turns what the sheet keeps into values for the graph and says which version they come from. `fits=` checks such a value when it is turned before anything is drawn, and a `Card` registered with `@shelf.kind(takes="mark")` can bring rulers for it (`knobs`). A card with such a kind needs a sheet, unless the kind says `anywhere=True`.

A node a card needs that ComfyUI lacks is a V3 node in its part, returned by that part's `nodes()`; `nodes.py` lists the parts.

A choice is one model's way to do the card's work: a graph, a bundle of `models/models.json`, the writing card for its prompt, and seconds by the name of the graphics card that was measured. A computer with another card is told no time until its own first picture. The model files are named in `models.json` only. `_sheet.bind` says where each value goes: `{"prompt": ["pos.text"], "steps": ["draw.steps"]}`. A choice also lists its `dials`, the real parameters of its graph that can be turned: size, steps, CFG, sampler. A model starts from its own tested values; only the size and what is held or turned go from one to another. Who may turn a dial and what is kept with a version stands in `cards/README.md`, with every key.

`/?underlight=<sheet>` opens a sheet in ComfyUI's editor. The page, a chat and the editor send the same graph for the same sheet, byte for byte but for the seed. A run from the editor becomes the next version of its sheet.

## A version that waits for the person

`state: "yours"` says that everything is laid out and nothing goes on by itself, today or next week. A card whose picture comes from outside makes such versions: it has a `page` of its own and answers `make` in `lay_out` instead of giving a graph, so nothing that draws by itself can draw with it. `wait` tells an AI whose turn it is and returns when the person did their part. `jobs.elsewhere(call, sheet, version, fetch)` follows a picture that another computer draws; when it fails, the version is the person's again with its trouble and everything on it. How such a card is made: `addons/README.md`. `bring_picture(file, sheet)` lays one there too, through `take_in` of its card.

## The page and the web interface

| Request | Answer |
|---|---|
| `POST /underlight/do/<operation>` with JSON and the header `X-Underlight: 1` | `{"ok": true, "result", "next"}` or `{"ok": false, "trouble"}` |
| `GET /underlight/listen?chat=&who=` with the header `X-Underlight: 1` | held open until the person asks their AI for something |
| `GET /underlight/operations` | the operations this door offers |
| `GET /underlight/picture/<sheet>/<version>?width=&part=&number=` | the picture, reduced or in part |
| the same with `?for=ai&beside=<version>` | what an AI is given: one JPEG of at most 700 000 bytes |
| `GET /underlight/card/<id>/from`, `/to`, `/good`, `/moves`, `/samples` | what a card shows of itself, in the reader's language where it has letters in it |
| `GET /underlight/figure/<key>` | somebody as a small cut-out; `who_is_this` and `list_cast` name the key |
| `GET /underlight/preview/<sheet>` | the picture as it grows, or 204 when nothing is growing |
| `GET /underlight/addon/<id>/<file>` | what an add-on brings for the page, while it is on |
| `GET /underlight/texts/<language>` | all texts of one language |
| `GET /underlight/`, `/underlight/page/<file>` | the page |
| `GET /underlight/fonts/<file>` | its typefaces and sizes |
| `GET /underlight/theme.css` | the colours of the look that was chosen. `?try=<look>` gives one nobody has chosen yet |
| `GET /underlight/wallpaper/<name>`, `POST /underlight/wallpaper` | the person's own picture behind the desk |
| `/underlight/#<sheet>` | the page with this sheet, its version on top |
| `/underlight/?card=<card>#<sheet>` | the same with this card in hand, for example `circle_it` with its slip on the picture. The page takes the card out of the address when it has it |

`?language=` overrides the browser's language. ComfyUI's websocket carries messages of type `underlight`: `{"kind": "sheet" | "progress" | "task" | "request" | "settings" | "preview" | "at_work" | "ask" | "turned", ...}`; other parts add kinds of their own. `preview` says that `/underlight/preview/<sheet>` has a new frame. While one of several pictures is drawn, `progress` and `preview` carry `place`, its number from 1, because ComfyUI takes them in an order of its own, and `progress` says with `of_place` how far that one is.

`at_work` says which AI is at the table: `{"who": "Claude", "doing": {"text": "card.light.doing"}, "listens": "Claude"}`, and `doing: null` once that is over or it was quiet for a minute (`hub/guests.py`). A new operation or card gets its word by the text `hub.doing.<operation>` or `card.<id>.doing`. `open_page` tells the same as `guest`, with the name of the AI that called last.

A question of an AI (`ask_person`) is a request with `choices`: `[{"words", "sheet", "version"}]`. The page answers with `answer_request(id, choice=2)` or with `words`.

### A press that asks the person's AI

The page never talks to an AI. `ask_ai(kind, idea, sheet, ...)` lays an errand on the desk (`hub/errands.py`), one a sheet: `waiting`, `taken`, `done` or `withdrawn`, each change an `ask` message. A new idea gets its empty sheet at once. An AI takes it with `listen`, or with any call that names the sheet, and answers with the tools it has: the errand is done when its version or its values arrive on that sheet. `desk/asking.py` words it, and brings the writing advice of a model once a chat.

`GET /underlight/listen` is one held connection, and while it is there the desk counts the chat as listening (`hub/guests.py`). `python cli.py listen` holds it without a word, through a restart of ComfyUI, and ends with the first errand, which wakes a program that waits for its background commands (`hub/whose.py`). Exactly one listener gets an errand: the program whose window shows the page, then the chat that worked on the sheet last, then the newest. Any other AI hears of a waiting errand in its next answer.

When nobody listens, `open_ai` goes by `connect/reaching.py`: a command that puts one line into a known conversation, then a link that opens the program with the line written, then the page copies the line. The templates stand in `connect/programs.json`. An AI without a connection gets the letter (`desk/letter.py`); one that can run commands on this computer sends its answer to `POST /underlight/do/take_answer?ask=<id>` as a plain text file.

Every address answers only when it is asked for by a number, a `.local` name or this computer's own, and only to our own page: any other `Host` or `Origin` gets 403. A program that already runs as the person can do what the person can.

## The chat door

It speaks the protocol versions with a handshake (`2024-11-05` to `2025-11-25`) and the one without (`2026-07-28`), where every request carries the client's abilities. Every tool call has a thread of its own, so `stop` works beside a `wait`. The answer is lines of text for the AI and, after `look`, one picture. Any answer with a picture says that one is attached and what to do when the AI cannot see it.

Every client pays for the list of tools in every conversation, so it holds twelve at most and 2000 tokens at most (`hub/toolbox.py`, and a test). The ten that making a picture takes stand in it by name. Every other operation offered to the chat is a step of `do_more(what, with)`, or of `read_more(what, with)` when it changes nothing. This happens by itself: write the operation, and it is there. `read_more` with the name of a job, such as `training` or `node_packs`, says how the job stands and which steps it has. `NEXT` and `REPAIR` spell the call in full, and the answer brings what the next step takes, so an AI never has to guess and a client may read the list once. An operation the chat may not do is told as something for the person.

## State on disk

`user/underlight/` holds the person's sheets, folders of single parts such as `training/`, and `settings.json`, where each part keeps its choices under its own name (`hub.settings`). `.state/` inside the pack holds how ComfyUI was last started, so the chat and the terminal can find it or start it again.

| In `user/underlight/` | |
|---|---|
| `sheets/<id>.json`, `settings.json` | written whole or not at all. `.before` is the state before the last change |
| `*.damaged` | a file that could not be read. `.before` took its place |
| `graphs/<sheet>/<version>.json` | what `draw_again` runs |
| `addons/<id>/` | what an add-on keeps for itself, such as a locked key. `forget_addon` empties it, also while the add-on is off |
| `wallpaper/` | a smaller copy of the picture behind the desk, without its notes. It goes into no sheet and no workflow |
| `cards/<id>/` | a card of the person's own, in the form of ours. It survives an update and a removal of the pack |
| `cast.json`, `figures/` | who has a name and may be drawn again; their small cut-outs, which are made anew when they are gone |
| `answers.json` | what came of the last 20 questions to the person |
| `errands.json` | what the person asked their AI for: everything open, and the last 20 that are over |
| `threads.json` | the conversations of an AI program that a line can be sent to, by sheet |
| `drawing.json` | what was being drawn, to find it again after a restart |

`hub.places.write` and `read` do this for any part.

## Checking a change

`python check.py` runs every part's tests side by side, `python check.py hub cards` only those. Use the Python that runs ComfyUI. A part that needs its own runner has a `tests` folder with a `__main__.py`. What takes minutes is named in `APART` and runs beside its part. A part in which no test is found has failed. `--computer small` and `--computer large` pretend a graphics card, `--slower 4` a computer that is four times slower.

`python -m underlight.cards.tour.sweep`, from the folder above, opens the desk on a made-up ComfyUI, presses everything it finds and looks at each view in five widths, five languages and four looks. The tests beside it press and type at random, stop every task at each of its steps, cut the power at every change of a file and count what each operation costs.

`python hub/walk.py` goes through all three doors of a desk started with `UNDERLIGHT_DEV=1` and prints one line per promise. `UNDERLIGHT_COMFY=<ComfyUI folder> python check.py hub` starts a ComfyUI of its own on the processor, kills it in the middle of drawing, and looks at what is left.

`python poster/quick` opens every page and every view of the desk in Chrome, with an empty memory and the processor held four times slower, against a desk without ComfyUI, and holds each below a second. It needs ComfyUI's Python, or `aiohttp`, `scipy` and `torch`. `--only gallery` opens one of them. `desk/test_start.py` holds what stands before the first view without a browser: one round of questions, every script named in the head, and how many there may be.
