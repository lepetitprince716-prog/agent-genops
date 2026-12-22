# Writing for Anima

A small model that has seen anime illustration and little else. It draws figures, creatures and places in that manner; photographs and long lettering are beyond it.

Language: English only. A Chinese prompt is not understood at all: the picture that comes back has nothing to do with it, and is often an underdressed girl.

Form: tags, sentences, or both together. Tags suit what a figure is and wears; a sentence suits what happens, who touches what, and where things stand.
Order: `safe`, how many people (`1girl`, `2boys`, `no humans`), the character and series if there is one, appearance, clothes, action, place, light, view.
Length: 30 to 120 words. With fewer, the model fills the rest from habit, differently every time.

- Begin with `safe`. It is one of the model's own four ratings (`safe`, `sensitive`, `nsfw`, `explicit`). Without a rating and with little else to go on, it leans towards undressed.
- Name hair colour and eye colour of every person. What is not named changes from picture to picture.
- Say what the hands and the props do: "holding the umbrella over her head", not "umbrella".
- A medium works as the opening phrase ("watercolour on rough paper, visible pigment edges"), hardly at all in the middle.
- An artist's name takes an `@` in front. Names are written with spaces, not underscores.
- Two people: one sentence for each, left and right named.

Ignored here:
- a negative prompt. The fast version draws without one, so write what should be there;
- weights such as `(red scarf:1.4)`. Write "a large, vivid red scarf";
- `masterpiece`, `best quality`, `score_9`. Same seed, with and without: another arrangement, no better drawing.

What cost us pictures:
- "no hat" brings a hat. Name the bare hair instead.
- Signs come out as invented letters. Leave lettering to another model.
- Strong warm light from behind turns black hair brown.
