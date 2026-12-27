---
name: train-a-style
description: "Teaches a picture model a style or a character of the person's own (a LoRA) from their pictures, on their own computer, in one evening: choosing pictures, describing them, training, comparing, and saying honestly whether it was learnt. Use it for LoRA, fine-tuning, 'my own style', 'draw like my pictures', a character that should stay the same, or a trained style that does nothing or looks wrong. Triggers: LoRA, train a style; 练 LoRA, 训练画风, 自己的风格, 固定角色; 練 LoRA, 訓練畫風, 自己的風格; LoRA 学習, 自分の絵柄, 画風を覚えさせる; LoRA 학습, 내 그림체, 화풍 학습."
license: Apache-2.0
---

# A style of one's own

A person has pictures that belong together and wants new ones in the same manner. Training writes that manner into a small file, a LoRA, which is loaded beside the picture model. It takes one evening, most of it waiting, and it does not always work. You lead them through it. They bring the pictures and they judge the result.

## Is it the right thing?

- They want one picture in a certain manner: describe the manner in the prompt first. That costs a minute.
- They have a handful of pictures: too few to train. Say so. If the desk has a card that takes a picture as a reference, use that.
- They have 55 or more in one manner: good. From 30 it can work and may not. Fewer than 30 usually fail for a style. A character needs 20 or more, seen from several sides.
- The pictures have to be theirs, or they have permission for this. Ask once. Do not help to collect somebody else's work from websites.

Tell them before you begin what it costs: a trainer of a few gigabytes that is fetched once, the graphics card for half an hour to several hours depending on the card, and two moments in which they are needed. Give no exact time before this computer has measured its own first steps.

Do not ask them which base model they want, unless they use one already. Propose one and say why in a sentence: Anima for drawn figures, from 8 GB of graphics memory; MOSS-Image for paintings of anything, from 16 GB.

## With the desk, or without

If you have the desk's tools, `read_more` with `training` says how a training stands and which steps there are, `do_more` takes a step, and each answer names the next one. A training stays on the disk, so this finds it again after a restart, days later, in another chat. This page tells you what to watch for on the way.

Without the desk the way is the same with any trainer. Starting values are in [practice.md](practice.md#configure-training), what each base model wants in [backbones.md](backbones.md).

## Six steps

**Choose the pictures.** One manner, many subjects. If all of them show the same person in the same room, the model learns the person and the room. Mixed manners become an average that resembles none of them; propose the largest group that belongs together. Their own files are copied, never changed.

**Look them over.** Copies, tiny pictures, borders, watermarks and lettering would be learnt too. Show the person the doubtful ones with a reason each. They decide what stays. This is the first moment in which they are needed.

**Describe them.** Every picture gets its own description, in the form its base model reads: short tags for Anima and Illustrious, plain sentences for MOSS-Image and Krea 2.

- Write what is in the picture: who, wearing what, doing what, where, seen from where.
- Never write how it is drawn. No medium, no line, no mood, no praise. What all pictures share and nobody mentions is what becomes the style.
- Write down everything they may later want to leave away. A lamp that stands in half the pictures and in no description will stand in every new one.
- For a character it is the other way round: leave out what always belongs to them, name what changes.
- Look at each picture before you describe it. If you cannot see pictures, say so and let a describer on their computer do it, then have them read the result.
- Before the first picture is shown to you, say that it goes to the company whose AI you are. If they do not want that, use the describer.
- Read ten of them to the person, chosen at random. If more than one is wrong, write all of them again.

**Train.** Take the recipe that fits the base model and the card, and change nothing in it the first time. How many looks at each picture it takes differs with the base model; the recipe says so and keeps several versions on the way. The person can use the computer meanwhile, and they can have the card back at any time without losing much. A falling number in the log says that it runs, not that it is good.

**Compare.** See the next section.

**Keep it.** The person gives it a name and picks the version. Note the base model, the word that calls it if there is one, and the strength they liked. It works only with the family of models it was trained on.

## Has it learnt?

Draw six new ideas that are not among the pictures: a person close up, a person moving, two people, an animal, a plain object, a place in bright light. Same words and same seed in every row; the first column without the style, then one column for each of the last four kept versions. Put no word about the manner into these prompts, or the words do the work of the style.

You trained it, so you do not judge it. You hope that it worked, and that is enough to see it. Say what you notice, broken hands or a lamp in every picture, and then ask the person for each row: does this look like your pictures? This is the second moment in which they are needed.

| Rows with a yes, of six | What you tell them |
|---|---|
| 4 to 6 | It is learnt. Then try the strengths 0.6, 0.8, 1.0 and 1.2 and keep the one they like |
| 3 | It is half learnt. Name the subjects where it fails |
| 0 to 2 | "This one did not learn your style." In these words, first, before any reason |

Say it unasked, too, if the columns cannot be told from the one without, or if new ideas come back as one of their old pictures. Do not call it "subtle", do not raise the strength until something shows, do not pick the one good picture. A failed training is common and costs an evening; a false success costs their trust.

## The next attempt

Change one thing, and take the first of these that fits:

1. The pictures are too few or of several manners.
2. The descriptions are wrong, or they name the manner.
3. Another kept version is better: an earlier one if everything looks burnt or copied, a later one if hardly anything shows.
4. Only then another recipe, or a lower learning rate.

If two attempts fail for the same reason, stop and say what is missing. More hours do not replace pictures.

## If it seems to do nothing

Before you blame the training: is it loaded with a model of the family it was trained on? Does ComfyUI's log say that keys were not loaded? Is the calling word in the prompt, spelled exactly the same? Is the strength near 1?

## If they want to give it away

A trained file can carry folder names and every description inside it. The desk writes a clean one. Without the desk, look into the file's metadata before it leaves the computer. The terms of the base model travel with it: read them out in one sentence.

One person liking six pictures is enough for their own use. For a public release there is a stricter way, with pictures held back for testing, blind judges and counted answers: [for-publishing.md](for-publishing.md).
