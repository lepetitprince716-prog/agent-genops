# words: a sentence in the person's own language

Anima and its relatives read only English. Somebody who writes in another language gets a picture from the first press all the same: the text encoder that is loaded for the picture anyway, Qwen3 0.6B, puts the sentence into English on the way. For Chinese, Japanese and Korean it is helped by lists of words. In every other language it is on its own and often wrong, and the page says so under each such English. A model that reads the language itself, such as MOSS, goes first when it is on the computer.

| File | Does |
|---|---|
| `reading.py` | in which language somebody wrote, what is lettering, which words of it are known |
| `known/<language>.json` | everyday words for pictures with their English |
| `before.json` | signs that describe the known word right behind them, such as `胖` in `胖橘猫` |
| `one_sign.json` | what a single sign may stand for, so that a door in the English of `靠着门` is not taken for an invention |
| `places.py` | makes one of a thing and the word for where it is, `雪の上` on the snow, and sets the English right where it says under; `우산 없이` becomes no umbrella, which is never put back into an answer |
| `mending.py` | puts what an answer left out back: a describing word before its thing, a time or a deed at the end |
| `signs.py` | letters that shall stand in the picture itself; `WRITES` says which model writes which script right, a drawn and counted fact, one line for each model |
| `unsure.py` | the words of a sentence our lists do not know, for the page to name. Where there are none, it names things in the English that the sentence does not speak of |
| `others.py`, `others.json` | every language without a list of words: which one it is, examples in the language itself where we have some, and a list of words that the encoder writes for itself where we have none |
| `names.py`, `names.json` | names of people and how they are read: surnames and signs of Chinese names, common Japanese and Korean names, and whoever is called ちゃん or くん in kana |
| `shots.json` | the examples the encoder is shown, in the language of the sentence |
| `english.py` | asks, looks at the answer, asks in another way, or gives up with `NotUnderstood` |
| `clothes.py`, `clothes.json` | for a model that leaves out clothes nobody names: whether children or people bathing are spoken of, in any language we have words for, and the clothes a sentence does not name, by weather and place. Where surely nobody is in it, it says `no humans` |
| `node.py` | `UnderlightInEnglish`, the node in the drawing |
| `arriving.py` | puts the English in the place of the sentence, everywhere |

## How it goes

`cards/foreign.py` is the one place that decides: the model of a choice has `reads`, the words are foreign to it, and nobody wrote a prompt. Then the graph runs with this node where `UnderlightWords` stands otherwise. As soon as the English is there, the graph and the document in ComfyUI's hands are changed in place, so the finished picture holds plain English and `UnderlightWords`. The sheet gets the same as its `prompt`, `written_by` is `this computer`, and from then on it is a prompt like any other: another seed or another value translates nothing again.

What an AI writes is never translated. A model that reads the sentence itself gets the sentence. A sentence that is mostly English keeps its English, and only the rest is put into it.

An answer is used when it is not empty, endless, repeated or a copy of an example, has no foreign letters, and still has the numbers and the Latin names of the sentence. What stands in quotation marks is put back letter for letter, and so is what is said to be written somewhere without any marks, `牌子上写着营业中`. An answer with a thing in it that no word of the sentence stands for is asked for again. A name is read by `names.py` and has to come through whole. When only a describing word, a time or the weather is missing, it is put back without asking again. Of several answers the one that lost the fewest known words wins, and what it lost goes to its end. Where several people each do something, the sentence is asked for clause by clause, because one long answer mixes up who does what.

Five letters or more without one known word are no sentence: nothing is asked, and the page says that it could not read it. The page names the words that are not in our lists under the English, because there the encoder guesses.

## Adding words

The encoder is small and invents what it does not know: without the list, bubble tea becomes a baby elephant. With the word it writes a good sentence, so a mistake is nearly always mended by an entry in `known/`. Write the word as it stands inside a sentence and its English as it should stand in a picture's description. Chinese is written in simplified characters; `traditional.txt` holds both forms of every character the list uses.

## What bites

- A short word stands inside longer ones: `キス` in `テキスト`, `马` in `马上`. The longest entry that begins at a place wins, so add the longer word, or leave the short one out. Korean words count only at the beginning of a word, and one syllable only before a particle.
- An entry that comes through is searched by its first four letters, so `bookstore` counts for `bookshop`.
- ComfyUI hands the same objects to every node that saves. A copy in `as_drawn` would leave the sentence in the picture.
- The node never comes from ComfyUI's cache, or the sheet would never hear of the English.
- A guest from the examples, such as the penguin, is caught by `_GUESTS`, in `english.py` and in `others.py`. A new example that brings another thing along needs it there.
- Another language in Latin letters is only certain once the encoder has said so. Before that, `surely_foreign` wants two small words that English does not have; `kirby inhaling waddle dee` stays with the model that knows Kirby.
- On an RTX 5080 a sentence costs about a second, on a processor alone 5 to 30 seconds. One that is asked for again costs that much more.

This part alone turns words in another language into English for models that read only that.
Along come the page and the chat with Text to image.
`python cli.py take words --into <ComfyUI>`
