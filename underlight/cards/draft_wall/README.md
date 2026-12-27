# draft_wall: many small pictures of one idea, then one of them large

| File | What it does |
|---|---|
| `lines.py` | which words, seed and starting picture each draft gets |
| `views.json` | the other views some of the drafts get when no AI wrote the lines: none, one, two or three of every four, as the dial for variety says |
| `rating.py` | what the person thinks of a wall, and the sentences an AI reads |
| `node.py` | `Many small drafts`: reads all words first, then draws one after the other and hands each to its place on the sheet |
| `wall.py` | what the card asks an AI for, `rate_wall`, a new wall between drafts somebody liked, and `large` |
| `request.md`, `request_between.md` | what an AI is asked to write |

The words of a wall are one version's prompt with one picture on each line. An AI writes the lines, each with five short words in front: moment, subject, view, light, manner. They are taken off before the model reads the line (`lines.py` also knows the other ways AIs write them, and what a chat says around its lines) and stand on the page in the person's language. Without an AI the person's sentence is drawn with as many seeds, and some drafts, every second one as it usually stands, get another view from `views.json`.

`rate_wall` keeps `{best, kept, passed, want, said}` on the wall's version. `rating` adds, `take_back` takes out, everything else stays, so an AI that hears of one more draft loses none of the others and two pages do not undo each other. The page sends only what a touch changed (`desk/page/wall/difference.js`). A rating that cannot be is refused. `settings.like: "rated"` begins the next wall from the best one and at most two more that were kept; up to three numbers do the same by hand. `request_between.md` gives an AI everything the person kept, wanted and said, draft by draft with its words, because a chat without tools sees no pictures. Whatever the person says with the next wall comes on top of that.

On the page `wall/rounds.js` decides which four drafts lie side by side and when it is over. It knows neither the page nor the server, `desk/test_wall.py` plays whole walls with it.

`pick_one` with a number draws a draft large. The large picture belongs to `text_to_picture`, so everything one can do with a picture works on it. It begins from the draft: `settings.begins` names it, `cards/beginning.py` puts it into the graph where the blank paper was. A small change of the words keeps that beginning, another idea drops it.

## What bites

- A draft and a large picture with the same seed and the same words are two different pictures: seen with Anima in four of four. Only the draft itself as a start keeps what was chosen. With Anima 0.4 and 0.5 kept everything in all four, 0.6 lost a small thing in two, from 0.7 people wear other clothes.
- Anima draws a draft in 6 steps. In 4 the colours are harsh and small things break, at every size from 416 x 608 to 640 x 928.
- The pictures arrive while the node still runs, through `jobs.arrived`. ComfyUI's own message comes once, at the end.
- An AI that is only asked for "sixteen prompts" writes one scene in sixteen ways. `request.md` asks for a choice of moment, subject, view, light and manner before each line. Change it only with several models at hand and look at the walls.
- `desk/page/wall/` shares its page with every other part, class names too. Look for a name in the other style sheets before using it: `.words`, `.likes`, `.above`, `.below`, `.lying`, `.strip` and `.noted` were taken, and took the text off the large one or moved it.
- Every news from the server replaces the sheet, so a version kept in a function is soon an old one. `ratingOf` looks it up again by its id.
- Each model has shapes of its own, and the size in its graph is its `tall`. Otherwise no shape is ringed on the page, and a draft drawn large is cut at its edges.
