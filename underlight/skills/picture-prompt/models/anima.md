# Writing for Anima

A small model that has seen anime illustration and little else. It draws figures, creatures and places in that manner; photographs and long lettering are beyond it.

Language: English only. A Chinese prompt is not understood at all: the picture that comes back has nothing to do with it.

Form: tags, sentences, or both together. Tags suit what a figure is and wears; a sentence suits what happens, who touches what, and where things stand.
Order: `safe`, how many people (`1girl`, `2boys`, `no humans`), the character and series if there is one, appearance, clothes, action, place, light, view.
Length: 30 to 120 words. With fewer, the model fills the rest from habit, differently every time.

- Begin with `safe`, one of the model's own ratings. It does not decide what people wear, so name the clothes for the place and the weather, down to trousers and shoes. What is left out is left out in the picture too.
- Name hair colour and eye colour of every person. What is not named changes from picture to picture.
- Say what the hands and the props do. A thing that is only named turns up anywhere.
- A medium works as the opening phrase, with what one sees of it on the paper; in the middle it does hardly anything. General style words at the end ("clean outlines, flat colours") made stiff clip art in eight pictures out of eight; the same kind of scene without any was painted richly.
- An artist's name takes an `@` in front. Names are written with spaces, not underscores.
- Two people: one sentence for each, left and right named.

Ignored here:
- a negative prompt. The fast version draws without one, so write what should be there;
- weights such as `(word:1.4)`. Say in words how large or how strong;
- `masterpiece`, `best quality`, `score_9`. Same seed, with and without: another arrangement, no better drawing.

What to turn (two pictures, one seed each, every value looked at):
- `steps`: 4 is hazy and soft, 8 is even, 12 gives harder lines and drops of light, 16 and more turns shadows black. `sampler`: euler_ancestral or er_sde for another pose and view with the same words; dpmpp_2m and res_multistep look alike, with firmer lines.

What cost us pictures:
- "my cat" is a girl with cat ears. `no humans, a black and white cat asleep on the windowsill` is a cat.
- "no hat" brings a hat. Name the bare hair instead.
- Signs come out as invented letters. Leave lettering to another model.
- Strong warm light from behind turns black hair brown.
