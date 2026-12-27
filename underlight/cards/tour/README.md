# tour: every card once

```
python -m underlight.cards.tour                 all cards, each with the choice that is offered first
python -m underlight.cards.tour enlarge light   only these
python -m underlight.cards.tour --all           every choice whose models are here
python -m underlight.cards.tour --doors chat    without a browser
python -m underlight.cards.tour --each          the page and the editor draw too
```

Beside an installed pack the same is `python custom_nodes/<this pack>/cards/tour`. ComfyUI has to run. It leaves `output/underlight/tour/index.html`, with the picture each card was given beside what came of it, and `tour.jsonl`, a line for each visit. At the end of the page stand `seconds` and `smallest_card` the way `card.json` takes them.

Each card is tried three ways. The chat orders it as an AI does, and draws. The page is opened in a browser, 980 x 1163: envelope, card, the tool of the card, its button. The editor opens the drawn sheet and queues it. What the page and the editor send stops before ComfyUI and is held against the job of the chat, field by field. Only the seed may differ, the name of the sheet, and the words the desk puts around what a person writes.

Before the button is pressed the page is held against `hand.js`: one lit sheet with the card's name, one way out and one button at the bottom right, both on the screen without rolling, one ring for what is chosen, no yellow before a hand touched it, the whole sentence on its slip, nothing under the envelopes. A tool that has a reason of its own to do otherwise stands there with it.

Do it after you changed a card, updated ComfyUI or put in another graphics card.

- Nothing is fetched. What has no models here is named with its size.
- The browser is the one that draws posters. Name another with `--browser` or `UNDERLIGHT_BROWSER`. It has a profile of its own for the visit and leaves ComfyUI's settings alone.
- Broken off, the same call goes on behind the last visit that went well. `--anew` begins again.
- It stops when somebody else draws, and never ends ComfyUI or frees its memory.
- Its sheets, pictures and graphs leave the desk after each card and lie in `put away` beside the page.

## A card's place on it

`tour.json` in the folder of the card, one plain wish that shows whether it was understood:

| Key | Meaning |
|---|---|
| `brings` | pictures below `cards/`. The first lies on the sheet, a second on a sheet of its own |
| `bring` | the step that lays the first one down, `bring_picture` when left out |
| `first` | steps before the order, each `[step, {...}]`. What the last one names as `NEXT` goes into the order, a mark for example |
| `make` | the order as an AI sends it |
| `do` | instead of `make`, for a card that draws nothing |
| `page` | what a hand does once it holds the card, with a CSS selector each: `press`, `type` (the words of the order), `circle` and `drag` with shares of the picture. The last step is the button. Left out: write below the picture and press |

`{sheet}`, `{second}` and `{folder}` stand for what is only known on the way.

## Without a graphics card

`stand_in.py`, copied to `custom_nodes/zz_stand_in/__init__.py` of a ComfyUI for tests, lets ComfyUI check every graph and then lays a plain picture where a model would draw. Such lines carry `stood_in` and give no seconds.

`test_doors.py` compares the same without a graphics card, models or a browser, for every card with every model: the job of the chat, of the page and of the editor. What a door sends otherwise on purpose stands there under `OTHERWISE` with its reason.
