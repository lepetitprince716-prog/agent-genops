# desk

The page at `/underlight/`: sheets of paper on a table with one lamp, and seven envelopes with cards at its edge. Plain modules, no build step, nothing from the internet.

| File | Does |
|---|---|
| `opening.py` | one answer with everything the page needs, and what the person chose for it |
| `page/index.html`, `page/soon.js` | the first questions are sent from the head of the page, before any script is there, and taken once with `sentAhead`. The server names every script and typeface of the start there too (`front_of` in `hub/http_door.py`) |
| `drawing.py` | draws what the page shows; an AI's words stay until the person changes the idea |
| `waiting.py` | keeps an idea until its model has arrived, also across a restart |
| `themes.py`, `themes.json`, `palette.py`, `colour.py` | how the desk looks. `themes.json` holds the presets, `palette.py` the one rule that makes every colour of the page out of four |
| `looks.py`, `wallpaper.py`, `door.py` | changing it, by hand or by an AI; the picture behind the desk; `/underlight/theme.css`, which every page waits for |
| `letter.py`, `letter.md` | what is copied for an AI that cannot reach the desk, and how its answer is read |
| `drawn.py` | every press on every sheet, newest first, in portions; the hearts |
| `page/feed/`, `at_feed.js` | the page at rest, whenever no sheet lies on the table: the slip, its settings, and all presses below. `grid.js` finds how large 4, 8 or 16 pictures can lie in the window |
| `page/batch/`, `brothers.js` | several pictures of one press: the rows of settings, one of them large with what goes on from it |
| `page/menus/`, `loved.py`, `sets.py` | the three menus of glass on the slip: base models, LoRAs, settings; the hearts and the sets a person keeps. The glass lies beside the slip, since a layer of its own around it would keep the pictures from shining through |
| `page/asking/` | one press for the person's own AI, what stands there until its words come, and the letter for an AI that cannot reach the desk |
| `page/state.js` | what the server last said, and what the person has not sent yet |
| `page/actions.js` | everything a click does |
| `page/table.js` | the picture, its head, and the tool that lies on it |
| `page/work.js` | the sheet with the words: what was said, the prompt, the slip, the one button that says what happens |
| `page/wish.js` | which card somebody means by what they write |
| `page/beside.js` | what lies beside a tall picture: a question, an own picture's next cards, or the way |
| `page/wall/` | a wall of small drafts: the contact sheet, the large one beside it, the circles. `isWall` in `state.js` tells that nobody has picked one yet; a tool waits until then |
| `page/way.js` | every version by what was done to it, on one pencil line |
| `page/own.js`, `colours/drop.js` | a picture of one's own: on its way, lifted out of its photo, and what it can become |
| `page/guest.js` | the AI at the table: who it is, what it does, what it asks |
| `page/english.js` | whose the English words are, and once that an AI writes better |
| `page/lack.js`, `names.js` | a model that is not here yet; what a choice does for the person, and the name of the model small behind it |
| `page/envelopes.js` | the envelopes, their cards, and what an own picture can become |
| `page/hand.js`, `staying.js`, `begun.js` | which tool is in the hand; the version it lies on stays while others draw on the sheet or draw this very version again; `inUse()` keeps the table from what somebody else begins, which the bar tells; what was begun with it and is not made yet, also after a reload |
| `page/taking.js` | what happens when a card is taken: a new sheet, a tool on the picture, or the card in the hand |
| `page/sheets.js` | behind "Pictures": how this one came about, and all the others |
| `page/light.js`, `pens.js`, `icons.js`, `grain.js` | the one lamp, lines drawn by hand, signs, the grain of the paper |
| `page/live.js`, `hands.js` | what is turned on the sheet by a person or an AI before it is drawn; `hands.js` is used by ComfyUI's editor too |
| `page/dials.js`, `controls.js` | which value counts for a setting, turning it and giving it back; what one writes on a card, and what is turned and not drawn yet |
| `page/knobs/`, `rulers.js` | everything that can be turned, the same as in ComfyUI's editor, and the page's side of it. `knobs/README.md` says what it needs |
| `page/wearing.js` | opens the drawers with what is in hand, and says beside the values which model draws and which styles it wears |
| `page/pictures_for_ai.js` | after the words for an AI are copied, the pictures they speak of. A tool that has some names them in `desk.speaks.pictures()` |
| `page/outside.js` | the sheet of a card whose picture comes from outside; `page/services.js` switches such add-ons on and off below the node packs |
| `page/themes/` | where the look is chosen, in the menu at the top right, and the papers of the themes |
| `page/first.js`, `drawer.js`, `tasks.js` | first start; models, computer and AI programs; downloads |

## Adding something

- `open_page` gives every card with its envelope, words, pictures and what is still to download (`lacks`, in bytes, for each model). A picture of one's own is the last card in the first envelope: `own/`. Its photo shows a pencil sketch of the evening on the other cards, laid on a table by a script, and beside it stands what `bring_drawing` makes of that photo.
- A card is taken by what it needs (`takes` in `card.json`). Only words: an empty sheet with its title. A tool of its own: one line in `TOOLS` in `hand.js` and in `withTool` in `table.js`, and `begun(tool, picture)` for what is chosen in it: `had` is what lay there last, `keep(work)` at every change. A tool that finds something in the picture itself lies in the hand until its model is there (`waitsForModel`). Anything else that works on a picture lies in the hand with its slip, its kinds and one button; that needs no code.
- The sheet with `data-lamp` (0 to 1) lies on the lamp; there is one at a time. What is drawn by hand carries `data-pen`, and `data-facts` where a size is not enough.
- `best()` in `wish.js` looks at all cards. Whatever it finds is offered above the slip and taken only by a touch, or by a second Enter: the first goes to it. In the same way Enter goes to a button that begins with a download and does not press it. `accept()` in `taking.js` brings the words along where they are of use. On an empty table a card that works on a picture only lies there quietly, and Enter draws: people describe pictures in the same words.
- While `isUnread()` in `english.js` is true, the model has not read the words yet: the line above the picture says so, and the prompt stays closed. `safe, ` in front of a prompt is shown as a mark of its own and sent as it was.
- `kind` in `work.js` names what the words sheet shows now, and `press()` what its button does. A new state is one value of `kind`.
- The newest version and all it came from are the main line of the way; the rest lies at its side. `did()` in `way.js` finds the words for a step.
- A button appears only while the server offers its operation (`desk.offers`).
- A button that begins with a download says so itself, in a second line: `first` in `press()`, or the `way` given to `button()` in `page/finish/beside.js`. Then one press does both, with `sendOrKeep(name, given, true)`.
- The name of a model is `what it does for the person (Name, what else has to be known)`. The part in brackets stands small behind it.
- A tool that waits for its model has a second sentence, `card.<id>.waits`, for what will be there afterwards. The first sentence would tell people to use what does not lie there yet.
- `draw` with `anything` is for somebody without an idea, and with `gone` for a marked place that shall only be emptied. The words for both come from the card.
- A new view calls `view(draw)` and fills its place with `fill(place, key, make)`. `key` holds everything the place shows; nothing is rebuilt while it stays the same, so focus and scrolling survive.
- A card with a `page` brings a module. The desk keeps its sheet, its rulers and its one button, and asks the module: `press()` what the button says and does, `about()` and `paper()` as `{ key, make }` what stands below the prompt and in the place of the picture, and where it likes `written()` for the prompt as it will be sent, `ratio()`, `bring(file)` for a file it was waiting for, `answers(question)` for a question its button answers. It imports the desk's own modules by their address, such as `/underlight/page/state.js`, and gets the same ones.
- Words go into `texts/`, never into the code. A letter no text had before has to be cut into the typeface, and a size or a face is a role: `../fonts/README.md`.

## Themes

- `Underlight` by night is what `page/room.css` says, and `page/training/room.css` and `page/drawers/drawers.css` for those two. Everything else comes from `/underlight/theme.css`, which is empty for whoever chose nothing. There is no class for day or night: a rule that differs by the hour is a named colour, or `--bright`, 0 or 1.
- A new colour on the page gets a name in `room.css` and a line in `palette.py`, and one in `themes.json` for Underlight by day. What is read or pressed is added to `WORDS` or `SIGNS`, and `test_themes.py` measures it in every theme and in 300 random ones.
- A preset is four colours, a paper (`page/themes/<name>.svg`) and what it sets by hand for night and for day. Each has one colour for what the person touched, and nothing else has it.
- Next to the picture everything is nearly grey: `--glow` and `--mat` hardly take the colour of the room.
- With a wallpaper `page/themes/wallpaper.css` is sent along. How much of it shines through a sheet is worked out so that words can be read over its whitest and its blackest spot.
- The drawers also open in ComfyUI's editor, which has no theme of ours, so their own values stand in their style sheet.

## What bites

- The style sheets of the page and of tools without a root of their own share one space. `.thumb` is a picture of the way, and without its grid of 100% / 100% the pictures of the wall jump. `.lying` is a layer on the table, `.strip` the row of steps in one's own card, `noted` on the body says that a question or a trouble waits.
- `top()` is nothing while a picture of one's own is on its way (`desk.bringing`), and what lies on the table is the person's own file.
- A prompt that was changed by hand keeps the name of the AI that wrote it, and `wrote` holds its words. The editor does the same.
- `lacks` counts whole files of a bundle and says whether a model is here. `fetch` is what really has to be downloaded: files elsewhere on this computer cost nothing.
- An AI that does the same thing again is not told of twice within a minute, so an answer takes its line in the bar away.
- Troubles are stored in the language they happened in. `told()` in `server.js` words them again. A fact that is itself a text, such as the name of a style, has to travel as `{"text": key}`, or it stays behind in the old language.
- What is laid on a slip lives only in the page, so the slip keeps its language until it is taken off.
- `choose()` does not go through `act()`: a success there takes the trouble on the page away.
- A version that is drawn again keeps its name, so its file is part of the picture's address. Use `pictureAt`.
- A changed place belongs to the words of the picture it was changed on: `drawnFromWords`.
- Questions and troubles stand on the sheet with the words. Nothing lies over the picture except the tool on it. With a tool in the hand a question waits in the bar until it is pressed, and nothing changes its size while a finger is on it: the line one draws would go astray.
- An example in an empty field begins with "For example" and is paler than what somebody writes, or it is taken for words that are there already. A button is never live on an example alone.
- Envelopes may move their pictures under the pointer, never their words: people aim at them.
- Whoever measures does so before anything is written: a size that is read after a style was set has the whole page laid out anew. The start is held below a second by `poster/quick`.
- Up to 1100 wide everything stands in one column, or picture beside words when it is tall; from 1101 words left, picture right. In a low window (`low.js`, the one rule for it) the picture stands beside the words whatever its shape, a tool too, and the envelopes are a row of names; the page then carries `low`, in a pane also `flat`. An upright picture (`upright`) has the whole height there, and what one does with it stands over the words. On a sheet that rolls the button stays in view, and nothing written or asked is cut. `--ratio` is the shape of the picture and `--bags-now` the measured height of the envelopes; the picture takes what is left.
- `#stage` has a size container, so `cqh` inside a tool means the room for the picture. `--high-enough` tells the lamp and the colours how high it may be.
- Firefox has no `field-sizing`; `fit()` in `work.js` does it there.

This part alone is the page with its table, its sheets and Text to image.
Along come the page and the chat.
`python cli.py take desk --into <ComfyUI>`
