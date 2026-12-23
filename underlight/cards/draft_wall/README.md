# draft_wall: many small pictures of one idea, then one of them large

| File | What it does |
|---|---|
| `lines.py` | which words, seed and starting picture each draft gets |
| `node.py` | `Many small drafts`: reads all words first, then draws one after the other and hands each to its place on the sheet |
| `wall.py` | what the card asks an AI for, a new wall between drafts somebody liked, and `large` |
| `request.md`, `request_between.md` | what an AI is asked to write |

The words of a wall are one version's prompt with one picture on each line. An AI writes the lines. Without one the person's sentence is drawn with as many seeds. `settings.like` with up to three numbers begins a new wall from those drafts: every line meets every one of them.

`pick_one` with a number draws a draft large. The large picture belongs to `text_to_picture`, so everything one can do with a picture works on it. It begins from the draft: `settings.begins` names it, `cards/beginning.py` puts it into the graph where the blank paper was. A small change of the words keeps that beginning, another idea drops it.

## What bites

- A draft and a large picture with the same seed and the same words are two different pictures: seen with Anima in four of four. Only the draft itself as a start keeps what was chosen. With Anima 0.4 and 0.5 kept everything in all four, 0.6 lost a small thing in two, from 0.7 people wear other clothes.
- Anima draws a draft in 6 steps. In 4 the colours are harsh and small things break, at every size from 416 x 608 to 640 x 928.
- The pictures arrive while the node still runs, through `jobs.arrived`. ComfyUI's own message comes once, at the end.
- An AI that is only asked for "sixteen prompts" writes one scene in sixteen ways. `request.md` asks for a choice of moment, subject, view, light and manner before each line. Change it only with several models at hand and look at the walls.
- `desk/page/wall/` shares its page with every other part, class names too. Look for a name in the other style sheets before using it: `.words`, `.likes`, `.above` and `.below` were taken, and took the text off the large one or moved it.
- Each model has shapes of its own, and the size in its graph is its `tall`. Otherwise no shape is ringed on the page, and a draft drawn large is cut at its edges.
