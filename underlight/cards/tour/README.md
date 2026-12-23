# tour: every card once

```
python -m underlight.cards.tour                 all cards, each with the choice that is offered first
python -m underlight.cards.tour enlarge light   only these
python -m underlight.cards.tour --all           every choice whose models are here
```

Beside an installed pack the same is `python custom_nodes/<this pack>/cards/tour`. ComfyUI has to run. It leaves `output/underlight/tour/index.html`, with the picture each card was given beside what came of it, and `tour.jsonl`, a line for each visit. At the end of the page stand `seconds` and `smallest_card` the way `card.json` takes them.

Do it after you changed a card, updated ComfyUI or put in another graphics card.

- Nothing is fetched. What has no models here is named with its size.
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

`{sheet}`, `{second}` and `{folder}` stand for what is only known on the way.

## Without a graphics card

`stand_in.py`, copied to `custom_nodes/zz_stand_in/__init__.py` of a ComfyUI for tests, lets ComfyUI check every graph and then lays a plain picture where a model would draw. Such lines carry `stood_in` and give no seconds.
