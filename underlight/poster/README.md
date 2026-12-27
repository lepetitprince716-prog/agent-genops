# poster: words set on a picture

Reads a picture, proposes three posters, and draws the letters. A model never draws a letter: every one comes from the outlines of a free font, so it is sharp at any size.

| File | What it does |
|---|---|
| `scene.py` | what is in the picture: the figure, calm places, its own colours, its mood |
| `../desk/page/lettering/` | the typesetter. `words.js` reads what a person wrote, `compose.js` finds the places, `ground.js` judges them, `draw.js` lays out the letters. The page and the chat use the same files |
| `desk.py`, `nodes.py`, `door.py`, `getting.py` | the card `lettering`: what a chat asks for, the nodes that set and save the letters, the fonts and how they come |
| `../desk/page/lettering/lettering.js`, `mount.js` | the slip on the page: write, take one of three, change and drag a line |
| `setting.py` | runs the typesetter in the installed Edge or Chrome without a window, and cuts the letters out |
| `browser.py` | finds and drives that browser, a single one for all pages of a press: `windows_job.py` on Windows, `posix_group.py` elsewhere. `UNDERLIGHT_BROWSER` names another one |
| `faces.json` | the voices and the font files behind them, with size, SHA-256 and sources. `make_fonts.py` writes it |
| `files/`, `licences/` | the voices for Latin letters, cut by `make_fonts.py`, and their licences |

A **composition** is plain data: every line with its size and the place of its baseline, in thousandths of the picture's width. What the person sees, what is saved and what is printed are drawn from the same composition.

## A new voice

Add it to `VOICES` in `make_fonts.py`: how heavy it is, what kind of picture it suits, one font per script, and `figures` when its own digits hang below the line. In a voice named in `WHOLE` the fonts for Han, kana and Hangul bring their own Latin letters; in the others the Latin neighbour is set to their height. Run the script, then look at posters in all five languages. Its Latin face is cut and lies in the pack: the letters from À to ž, signs, digits, kerning, the outlines unchanged, a neutral name inside. Only fonts under the SIL Open Font License. What is installed on a computer is used there and never copied.

## A new look

Add a function to `BUILDERS` in `compose.js`. It returns many options, each with its own cost for size and place; `ground.js` adds what the picture says: the figure, unrest, contrast. Say in `LOOKS` which voices suit it. Look at it on photographs and drawings, upright, square and wide, calm and crowded: an arrangement that needs luck with the picture stays out. Print it as A3 too, `../export/cut.py` says how its paper grows.

A title stands over the picture where that is calm, as a clear sky is (`unrest` in `ground.js`), and is large there. Everywhere else it stands on paper: `gallery` frames the picture in paper that is nearly white, `spine` lets the title climb beside it, `sheet` puts it on a colour of the picture. That colour is a strong one of its own or a quiet one that covers much of it (`tones` in `scene.py`). An orange or a yellow is made lighter for it and never darker, because a dark orange is a brown. The three that are shown differ in look, voice and paper (`chosen`).

Chinese and Japanese stand in columns as naturally as across, and the same looks use that. In `spine` the title hangs from the top of a strip at the right (`pillar`). In `gallery` it hangs beside an upright picture and under a wide one, as on a scroll (`scroll`). `tower` is a column on a calm part of the picture. Date and place always run across at the foot. Korean hangs in a strip only as one column of up to eight letters, because with two nobody can tell which comes first; elsewhere it runs across. A small warm light in a cool picture, such as a lit window at night, gives these posters its colour (`glow` in `scene.py`). In Chinese, Japanese and Korean a short title beside a picture on a long banner is as high as the paper, with date and place at its right (`flanked`); a place that is a little too long gets smaller and stays whole; and a changed title that no longer fills its coloured paper is set anew in the same look (`spread`). With a title and nothing else, `sheet` begins title and picture at one edge (`even`), and two or three letters fill the paper. Some voices are heavy in all scripts but one (`FINE`). A slip of paper laid on the picture was tried and left out: it needs an empty corner.

`tower` and `apart` take a title in Latin or Korean letters apart and come only when somebody asks. Where `gallery` or `spine` cannot stand, another look comes. When a poster is printed in another shape, the paper beside the picture carries a climbing title (`climbs`) or a hanging one (`hangs`), and a low strip below it carries date and place to the right of the title (`abreast`).

## How a line is set

`type.js` holds it for the page, the chat and the print: digits of one height, a little air between Han and Latin, less white behind a comma, one or two digits upright in a column. The ink of a line stands on the edge, and a small line hangs its quotation marks outside. A date stays in one line as long as that leaves it larger than the text beside it. A title needs 4.5 : 1 on what lies under it, a small line 7 : 1; a colour of the picture is made lighter or darker for that. Over a picture Latin letters are large, date and place too, and there they need 3.4 and 4. Letters with many strokes are thinner at the same size and need 4.5.

A title is one sentence in one size, in every script. In one across, a single small word between large ones, such as の or 的, is smaller, as sign painters do. Faces that leave much white in their squares are set closer (`closer` in `type.js`). A comma that stands in the middle of its square moves up to the word it ends. In a column a comma or a full stop is half as high as a letter and stands at its upper right, in Traditional Chinese in the middle (`stop`), because many typefaces only know its place in a line. A Korean word is never broken, and no character stands alone in a line or a column. The first letters of a hanging title begin with their ink at the edge (`before` in `measure`), so they stand level with the picture beside them. Digits stand as far from 月 and 日 as ink stands from ink (`apart` in `type.js`). A date that is nearly as wide as its title is made just as wide, and one that stands alone under a title is as wide as that (`flush`, `across` in `compose.js`). A date like 12月24日 19:00 breaks between day and hour and nowhere else (`halves` in `words.js`). In Latin letters an article or a preposition goes with the word after it (`words.js`). A date breaks only after its comma, and its clock keeps a narrow space. Straight quotation marks and hyphens between dates become the right ones. What stands under the title begins at one edge, the date larger than the rest, nothing under 16 points on an A3 sheet. T, V, W, Y and their like stand a little over the edge, so that it looks straight.

## New words on a poster that is there

`reworded` in `compose.js` keeps every line where it is while that is good. If a line would lie on another, on the figure or over the edge, or if the script changes, the same look is made anew. Lines the person has put somewhere themselves only get smaller. A chat that sends other words alone gets this too: look, voice, paper and colours stay, and `anew` asks for three fresh ones. When the words come in another script, all three ways stay.

## What bites

- A title in Latin letters needs nothing fetched. A voice that lacks a letter of the words (`lacks`, or one outside what was cut, such as Greek, Cyrillic or Vietnamese) is not proposed for them; when none has them all, the poster stands in the voice `here`, a typeface the system brings along (`SYSTEM` in `type.js`).
- The fonts for Han, kana and Hangul do not lie in the pack. They are 0.8 to 18 MB each; one that its makers give only in an archive is taken out of it by asking for its own bytes (`packed`). They come through `hub/nearest.py` from raw.githubusercontent.com, cdn.jsdelivr.net and the other places `hub/nearest.json` names for them. On the page they are fetched only when somebody asks for them; until then these posters stand in `here`. Such a poster may look a little different on another computer. An AI is told their size with its answer and gets them with `get_fonts`, which asks the person first. `propose` uses the voices that are there, and `here` when there are none for the script.
- Letters are cut out one text at a time at the final size. One screenshot of a whole A3 sheet at 600 dpi would need several GB.
- The browser gets nothing from the network and nothing from the disk but the files handed to it.

This part alone puts words on a picture, with letters that stay sharp.
Along come the page and the chat with Text to image, and what it leans on: `circle`.
`python cli.py take poster --into <ComfyUI>`
