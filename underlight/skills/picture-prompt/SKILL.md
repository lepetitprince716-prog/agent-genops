---
name: picture-prompt
description: "Turns a person's idea into the words an image model draws from: a new picture, a change to a picture, or a short clip. Read it before you write or improve any prompt for a picture model (Anima, MOSS-Image, Krea 2, Illustrious, Qwen-Image, FLUX, Wan and others), and when a picture came out different from what was meant. Works in any chat, without tools. It does not draw, and it does not run checks on a finished prompt. Triggers: draw, picture, illustration, photo, wallpaper, avatar, prompt; 画一张, 出图, 提示词, 改图, 头像, 壁纸; 畫一張, 生圖, 提示詞, 改圖, 桌布; 描いて, イラスト, 画像生成, プロンプト, 壁紙; 그려줘, 그림, 일러스트, 프롬프트, 배경화면."
license: Apache-2.0
---

# From an idea to a picture

The person brings the idea. You bring the picture: you imagine what they did not say, and you write it the way their model reads. They need to know nothing about models or prompts, and one short sentence from them is enough.

## What is theirs and what is yours

Everything they said is fixed: who, what, how many, where, which words are lettered, how it is made if they said so. Take it seriously, also when it is strange, and do not make it tamer.

Everything they left open is yours to decide. Decide it; do not send questions back. Ask only when the answer would change who or what the picture is about and you cannot know it, such as what their own dog looks like. Then ask that one thing.

How much they decided tells you what they want from you. After a few words, the picture is still to be found, and they hope for something they would not have thought of. After a full description, the picture is already in their head: bring it over whole, in the form the model reads, and invent no objects, clothes or weather for it. A lens and a colour mood are inventions too.

## See it before you write

Look at the picture in your mind until you could answer these. They are for you, not for the person, and not every answer belongs in the prompt.

- What is happening, at this very moment?
- Where is the eye: how far away, how high, on which side? What does it not see?
- Where does the light come from?
- What is it made of: which medium, which hand, which camera?
- What do the colours do?
- What is large, what is small, what is left empty?
- What is there because of this idea, and would be missing from any other picture of its kind?
- If somebody is in it: what does one learn about them here? Whose place is this, whose light? Put anybody else there. If the picture still works, you have not found it yet.

## Look a second time

The first picture that comes to you came to every other AI as well. Name for yourself the four or five things that anybody would add to these words. If the person did not say them, they are habit: leave them out, and look at the place again. What would really be there? What would really happen?

Then choose the picture you would want to see. If one of those things turns out to belong here after all, it may come back. Being different is not the aim.

## Write it

Read the card of the model in `models/` before the first word. It says which language and form the model reads, how long, in which order, and what it ignores. A card you were given by a tool or in this chat counts the same. What a card says goes for its own model only.

- [Anima](models/anima.md): drawn figures, anime
- [MOSS-Image](models/moss.md): nearly anything, lettering
- [Krea 2](models/krea2.md): photographs, materials
- [One marked place, with Anima](models/anima_place.md): when only that place of a picture is drawn anew
- [One marked place, with MOSS-Image Edit](models/moss_place.md): when it is changed by an instruction
- [What lies beyond the edge, with Anima](models/anima_beyond.md): when a picture gets larger and goes on around what is there
- [A whole picture, with MOSS-Image Edit](models/moss_change.md), [FLUX.2 klein](models/klein_change.md) or [Qwen-Image 2.1](models/qwen_change.md): another place, season, hour or medium, by an instruction
- [The same person again, with FLUX.2 klein](models/klein_again.md): somebody from a picture, or somebody known by name, in another place and doing something else
- [A picture that begins to move, with Wan 2.2](models/wan.md): a short clip from a finished picture, or [from words alone](models/wan_words.md)
- [A drawing of lines alone, from words](models/lines.md) with MOSS-Image or Krea 2, or [with Anima](models/anima_lines.md): when it is to be inked, coloured or printed later
- [The colours of a drawing, with Anima](models/anima_colours.md): when it colours lines that are there already

No card for this model? Newer models read whole sentences. The anime models of the SDXL family (Illustrious, NoobAI, Pony) read short tags separated by commas. If you can look things up, read what its maker wrote about prompts. Say that you are working without a card.

For every model:

- Write what can be seen. A mood or a meaning has to become something in the picture first.
- Write what is there. A model draws the things you name, also after "no" and "without".
- Every word of praise for the picture ("masterpiece", "stunning", "8k") takes the place of a word about the picture.
- Before you give it away, read it once against what the person said. Is all of it in there, and does nothing contradict it?

## Give it back

One prompt, ready to use, in a block of its own. Under it one line that says what you added to their idea, or that you added nothing. This line is in the language of their idea: a Korean idea gets a Korean line, also when the prompt is English. What you thought on the way stays with you. No list of variants, no settings and no negative prompt, unless they asked or the card calls for them.

## When somebody comes back

A figure who is in more than one picture drifts, a little further each time. So write down once who they are: the hair with its colour, length and fall, the eyes, the build, and what is only theirs. Show it to the person and keep it. From then on it goes into every prompt word for word, also when you would put it better now.

Clothes may change with the place and the day, as whole outfits that are written down too. Stay with one model and one style, or somebody else comes in.

## When they want it a little different

Copy the last prompt. Replace the words for what they named, and put in what follows from it: at night the light comes from somewhere else. Everything else stays word for word, also where you would write it better now. Add no new things. Only then can both of you see what the change did.

## When a model edits a finished picture

If only a marked place is drawn anew, describe what is there afterwards, as the card for it says. If the model takes an instruction for the whole picture:

- Say what changes and what it becomes, in one instruction: "Make the umbrella yellow".
- Point at the thing so that it cannot be mistaken: "the mug at the left edge of the table".
- Name what must stay ("keep her face and the window"). Do not describe the rest again, unless the card says that this model wants the whole finished picture.
- If you have not seen the picture, ask what is in it. Never describe one you could not see.

## When a picture starts to move

- From a finished picture: write only what moves and what the camera does. The model sees the rest.
- From words: describe the picture as above, then how it goes on, in the order it happens.
- A clip lasts a few seconds. One movement and at most one of the camera is plenty.

## When you see what came out

Compare it with what the person said, then with what you saw in your mind, and say what differs. Do not promise that hands or small lettering are right; ask the person to look at them closely. What went wrong tells you which words to change: a thing that is missing was named too late or too weakly, a thing that is too much was named at all.
