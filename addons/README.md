# Add-ons for paid services

For people who already pay for one of these. The pack needs none of them, and none does anything until somebody switches it on in the drawer Node packs, below the packs.

| Add-on | What it does | Who starts a picture |
|---|---|---|
| [midjourney](midjourney/) | writes the prompt with the person's AI, checks it, copies it, takes the picture in | the person, on Midjourney's own page |
| [novelai](novelai/) | draws with the person's own account through the official interface | the person, with the button that says what it costs |

## Writing one

```
<id>/addon.json      {"for": "underlight-sketchiii", "home": ..., "terms": ...}
<id>/__init__.py     cards(): a list of its cards. Importing it registers its operations
<id>/card.json       like a card of the pack, and for each choice `tested` (the values it starts from) and `offers` (all values of a dial that is a choice); `graph` is the service's own name for the model
<id>/writing/        one writing card for each kind of model
<id>/words/          every text in five languages, also `addon.<id>.name`, `.line` and `card.<id>.asks`, what `make` answers. Not `texts/`: the pack reads those by itself
                     `card.<id>.ends.<dial>.low` and `.high` say what turning a ruler does, `addon.<id>.more` words the link `more` in addon.json
<id>/page/page.js    what the page needs, see underlight/desk/README.md
<id>/tests/          run with `python underlight/check.py addons`
```

It is loaded as a module inside `underlight/addons`, so `from ...hub import operation` means the pack.

- `lay_out` in `OutsideCard` puts everything on the sheet and stops there. What starts a picture is an operation for the page only.
- A card whose picture is made elsewhere has `take_in`: the page and `bring_picture(file, sheet)` both hand the picture to it.
- What an add-on must keep goes into `outside.place(call, id)` and nowhere else. The drawer empties that folder with one click, if there is an `addon.<id>.keeps`.
- Prices, limits and terms change. Read them from the service, or link to them; no text says a number.
- No picture of a service goes into this repository, test files included.
