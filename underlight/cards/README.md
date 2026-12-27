# cards: what the desk can do

A card does one thing. "Text to image" is the first. The page, a chat and ComfyUI's editor all run the same graph for the same sheet, byte for byte; only the seed changes from try to try.

| File | What it does |
|---|---|
| `shelf.py` | reads the cards and their choices |
| `drawing.py` | `list_cards` and `make` |
| `dials.py` | what a real parameter may be turned to |
| `holding.py` | what a new version takes over from the one before, and what the person holds |
| `trying.py` | several values side by side, going on with one |
| `turning.py` | turning values without drawing, giving them back, drawing when the hand lets go |
| `bringing.py` | what is used where a value cannot be drawn with here, and the sentence for it, for all doors |
| `knobs.py` | what can be turned on a sheet, in one description for the page and the editor |
| `lighter.py` | a smaller size, a smaller model or nothing, for a picture that did not fit into the graphics card |
| `laying.py`, `on_the_canvas.py` | the graph as ComfyUI runs it and as its editor shows it |
| `from_editor.py` | a run from the editor becomes the next version of its sheet |
| `foreign.py` | a sentence in a language the model does not read |
| `takes.py`, `wearing.py` | what a card works on besides words, and what a picture wears |
| `test_wishes.py` | what people say finds the right card or none |
| `timing.py` | how long it takes on this graphics card |
| `beginning.py` | a picture that begins from others instead of from blank paper |
| `batch.py` | how many pictures one press draws, how far apart they lie and how good they are |
| `text_to_picture/recipes.json` | per model: size and steps of a draft, how strong the variety is and how far the dial counts for people whose clothes were only added (`with_people`: at 100 three of 45 disturbed pictures were not fully dressed, at 50 none of 108), how far a variation goes, the way to 4K |
| `sets.py` | whole sets of settings a person keeps; `settings: {"set": name}` lays one down |
| `picking.py` | one of several pictures goes on by its number, with its own seed, noise and words |
| `varying.py` | the noise in the words that sets pictures 2 to 4 apart |
| `high_definition.py` | the way from a picture to 4K |
| `first_part.py` | the first nodes of a card's graph, for what the page needs to see before anything is drawn |
| `giving.py` | a card as a workflow for any ComfyUI, with what it needs named beside it |
| `selling.py` | what may be done with a picture, by the terms of everything it was made with |
| `sizes.py` | the shapes `small_nodes.py` offers |
| `draft_wall/` | many small pictures in one go, with its own README |
| `small_nodes.py` | the nodes ComfyUI lacks |
| `pretend.py` | a made-up ComfyUI for tests |
| `tour/` | walks every card once on the desk that runs and leaves a page to look at |
| `writing/<id>.md` | how to write for one model. An AI gets it from `list_cards(card=...)`, or from `make` without a `prompt` |

## Add a card

| In its folder | |
|---|---|
| `card.json` | `id` is its folder, `part` its part of the pack, `envelope` one of `draw line colour change move solid use`, `place` its order there. Also `takes`, `gives`, `controls`, `choices` |
| `texts/` | `card.<id>.name`: what one gets, at most 16 characters, the same on the page, in the chat and the editor. `card.<id>.line`: one true sentence, at most 70. `card.<id>.example`: what somebody would say to it |
| `from.webp`, `to.webp` | 720 x 540, one subject, really made by this card. Without `from`, the example stands in its place. `good.webp`, if there is one, shows several things the card does well once somebody holds it over a picture. `moves.webp`, 480 x 360, is `to` in motion for a card that makes clips; `to` stays the still one, for the envelope and for people who want no movement. `samples.webp`, a strip of squares 240 pixels wide, shows one sample for each option of the card's first choice, and the page offers them as pictures. On a card without such a choice there is one for each of its models, in the order of `card.json`, and the list of models shows them. With letters in the picture also `to.en.webp`, `to.ja.webp` and so on |
| `wishes.json` | 8 to 20 everyday words for each language |
| `tour.json` | what it is given when all cards are tried, see `tour/README.md` |
| `test_wishes.json` | ten or more things somebody would say, for each language, none of them in `wishes.json` |

The page compares what is written with the wishes of all cards in all languages. The parts of a wish between spaces stand in this order, at most 24 characters apart; a part in Latin letters is a whole word, any other may stand inside one. The card whose wishes cover most of the letters is offered, and none when two cover the same. So a longer wish wins over a shorter one: `换成` belongs to one card, and `背景 换` takes it away for another. Leave out words that people also use to describe a picture, such as a lamp or a photo.

## A card that opens another one

Some wishes lead to a room that is there already, only with another beginning: a pose is a stage with one person near. Such a card has an `entry.json` with `id`, `envelope` and `place` in place of `card.json`, no graph and no model. In the envelope, among the wishes and in `list_cards` it is a card like any other; what comes out is a version of the card it opens.

| Key | Meaning |
|---|---|
| `opens` | the card, or the operation, that does the work |
| `begins` | what the page lays there first. `desk.entry` holds the id of the card while its tool is open |
| `first` | `do` and `with`: how an AI begins |
| `takes` | only when `opens` is an operation: what has to lie on the table |

`pose_first` opens `set_the_stage`, `colours_from` opens `flat_colours` with its model `picture`, `to_print` opens `save_as`.

## Add a model to a card

1. Put the graph into `<card>/graphs/`, with a `_sheet` as in `canvas/README.md`. Write out every setting of every node, defaults too: the editor sends them all, and a test compares.
2. Add the bundle to `models/models.json` and a writing card of 12 to 30 lines: method and facts, no taste.
3. Add a choice to `card.json`:

| Key | Meaning |
|---|---|
| `graph`, `model`, `writing` | the three from above |
| `seconds` | measured time by the name of the graphics card, from a second run with the models already loaded. Never worked out from something else. No other card is ever told this number |
| `reads` | the languages it reads. Left out: any. A sentence it cannot read is put into English first, see `words/`. The graph then needs its `UnderlightWords` and its text encoder |
| `lead` | put before plain words of a person. The words of an AI go as they are. A card for Anima needs one that begins with `safe, `, unless its `UnderlightHand` says `safe` itself, and `test_giving.py` holds every card to it |
| `example` | a whole prompt with everybody's clothes named, or nobody in it. A model whose `lead` is `safe, ` needs one or a `gone`: it goes into every file that goes to somebody else |
| `gone` | for a card with a mark: the words that only take away what is marked. For new paper: the words that stand in when the field stays empty |
| `dials` | the real parameters of this graph, see below |
| `pixels` | the least and the most width times height it draws well |
| `without` | files of the model, by their id in `models/models.json`, that only other cards load, such as those that find hands. The card draws when they are missing |
| `smallest_card` | gigabytes of graphics memory of the smallest card it was run on, or was held to. Left out: nobody ran it, and nothing is said of a size |
| `took_gb` | what it needed there at most. Of a card above 12 GB the desk says both, and that nobody tried a smaller one |
| `measured_with` | the settings behind `seconds` where they were not the tested ones, such as `{"places": 2}` |
| `when_here` | true for the better but larger one: it draws first for whoever has its files, and everybody else keeps the first choice |

4. Add `model.<id>`, `part.<name>` for every node, `<control>` and `<control>.<option>` to the five files in `texts/`.
5. If the graph uses a new node, add its entry from `/object_info` to `captured/object_info.json`. Where an older ComfyUI, down to 0.46.0, says something else of it, that goes to `captured/older.json`.

The first card in the envelopes that takes `"picture": "picture"` and gives a picture is the one ComfyUI's editor opens for a picture that was only brought in. A clip or a solid that was only brought in has no nodes to open: the page does not offer it, and an AI is told so.

## A card of the person's own

`workshop/` puts cards beside these with `shelf.bring`. They lie in `user/underlight/cards/<id>/` in the same form. What such a card does in its own way are methods of `shelf.Card`: `ready`, `in_comfy`, `described`, `painter`, `timed` and `draw`. Its names are texts of the person and come through `texts.bring`.

## Dials

A dial is a real parameter of one graph, such as `width`, `steps`, `cfg`, `sampler` or `denoise`, under the name every ComfyUI user knows. `seed` is there where the card lists it, and `strength` belongs to a style.

```json
"dials": [
  {"id": "steps", "low": 4, "high": 16, "step": 1},
  {"id": "sampler", "tried": ["euler", "er_sde"]}
]
```

- The first ones stand outside, so put first what changes the picture most.
- The tested value is the one that stands in the graph. It is written nowhere else. Where a value goes says `_sheet.bind`.
- `tried` are the values somebody has looked at. Any other word ComfyUI knows for this input works too.
- What a graph does not follow has no dial. A model made for CFG 1 has a `cfg` only where somebody saw what it does above 1. ComfyUI leaves the second reading out at 1, so it costs nothing until it is turned, and `timing.py` counts a step twice above it. A sampler with its own fixed steps gets a node that turns one number into them, as `moss/steps.py` does.
- `"inside": true` keeps a dial off the outside of a card until an AI or the person asks for it by name.
- `five`: the values somebody looked at side by side. Without them five at even distances are drawn. The tested value is always one of the five.
- The words at the ends of its ruler are the texts `card.<id>.ends.<model>.<dial>.low` and `.high`, because CFG does something else to each model. Where all models agree, `card.<id>.ends.<dial>` is enough. Leave them out where nobody looked.
- A choice may say how far a style goes on it: `"strength": {"low": 0, "high": 1.2, "step": 0.05, "five": [0, 0.3, 0.6, 0.9, 1.2]}`, which is also what counts without it. The recommended strength is the one its maker names.
- `step` is what a ruler snaps to. A number somebody types or an AI names goes to the nearest step only where the steps are whole.
- A number outside is brought to the nearest this model draws well, a size in its proportion, and the answer says so (`brought_to`, `brought_because`), whoever set it. A sheet with a value this ComfyUI does not know opens in the editor with the tested one, and says so there; the button of the page asks first. One that stands in ComfyUI's own field and was drawn stays as it is until somebody turns it.

A control whose `options` hold dials, such as `shape`, is only a name for them: `"wide": {"width": 1216, "height": 832}`. `only_for` names the models that have it; two controls of one name give two models their own values for the same word. What is kept with a version are always the values. A word that was taken away stays in the choice under `once`, so that older sheets keep what they were drawn with.

`"above": ["cfg", 1]` shows a control only while that dial stands above that value. `negative` of MOSS-Image Turbo is one: at CFG 1 nobody reads it. An AI that sends it anyway is told so (`without_effect`).

Who turns a dial: the AI for each picture, until the person does. From then on the person holds it (`touched`), and an AI that sends another value gets the trouble `person_holds` instead of a picture, unless it names the setting in `asked_for`. `give_back` lets go of it, on every card the sheet went through: what was drawn stays as it is and may be turned again, and the answer names the tested value beside it. The page and the editor also take back what was turned and never drawn. There, back to the tested value is a wish of its own: the dot on the ruler.

A version says who set what (`by`): whoever drew it, and by name what somebody else had turned before. `read_sheet` and `look` tell an AI what changed since the picture before, and by whom.

A new version keeps the values of the one before it as long as the model is the same. With another model, from every door, the size goes along, as the same shape in the new model's own size when nobody set it, and what the person holds if that model has it; everything else starts from its tested value. The seed stays while anything else changes; when nothing does, it is another try with a new one.

`try_values` draws up to five values of one setting as one job and one version. What is the same in all of them is in the graph once. Each piece of the version carries its value in `facts`, arrives when it is ready, and keeps its number when the drawing ends early.

`pick_one` goes on with one of them. The person holds its value, and what they set while the pictures lay there stays theirs: the picked picture was drawn without it, so it waits in `given_back` for the next one. A picked seed is not held, or another try would draw the same picture again. What was turned and is not drawn yet counts for the five too. `once_more` is the picture on top with another seed, whatever was turned since.

## What bites

- Anima ignores Chinese, Japanese and Korean and draws something else instead of failing. That is why `reads` exists. Letters to be drawn on a sign, in quotation marks, go through as they are.
- With plain words Anima likes to undress people. `safe, ` in front helps, and turns "my cat" back into a cat.
- With no words at all Anima undresses them too. `safe` alone does not help, and with few words neither does a sentence. So a person's sentence gets the clothes it does not name (`Card.dressed`), one with children or people bathing never goes there without a prompt that names them (`foreign.leaves_undressed`), a sheet that goes to somebody else carries the `example` of its choice (`Card.example`), and `UnderlightWords` refuses to run on nothing. Let the words of a new graph go through that node.
- `seconds` were measured on an RTX 5080. Holding its memory down to 8 GB says that a model fits, not how fast a real 8 GB card is. That one is slower. MOSS for changing a picture took 13.1 s with 12 or 16 GB and 19.6 s held to 8 GB.
- The first picture here may hold the loading of the model. So a single one is told as such, or gives way to `seconds` of the same graphics card, and from the second on this computer's own time counts.

This part alone draws a new picture from words, and a wall of 32 small ones to choose from.
Along come the page and the chat with Text to image.
`python cli.py take cards --into <ComfyUI>`
