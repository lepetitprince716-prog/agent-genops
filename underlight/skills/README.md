# Skills

What an AI reads before it helps somebody with pictures. Each folder is one skill and works when it is copied alone.

| Folder | Teaches | Needs |
|---|---|---|
| `underlight` | How the desk is used, from a wish to a saved picture | The tools of the desk |
| `picture-prompt` | How an idea becomes a prompt for one picture model | Nothing. The first page and one file of `models/` can be pasted into any chat |
| `lora-training` | How a style of one's own is trained in an evening, and how to tell that it was not learnt | A trainer. The desk's is optional |

`connect_ai` copies every folder that holds a `SKILL.md` into the person's AI program.

## Change something

- A skill says how to think and what only the person decides. It does not list commands, because the tools describe themselves.
- `picture-prompt/models/` holds copies. Change the card in `../cards/writing/`, then run `python underlight/skills/copy_cards.py`.
- A new model: add its card there, copy, and give it a line in `picture-prompt/SKILL.md`.
- Descriptions carry the words people really type in English, Chinese (both scripts), Japanese and Korean. 1024 characters are the limit.
- `python underlight/check.py skills` checks every tool, setting and link that a skill names.

## What bites

- An example becomes the picture. When a card showed "gouache on board", nearly every prompt for that model asked for gouache, whichever AI wrote it. State the fact and leave the example out.
- A sentence that forbids something names it, too.
- Try a changed skill on a small AI as well. A large one does well without it.
- In a chat, an AI answers in the language it saw last. The rule about the person's language stands next to the rule about the answer for this reason.

This part alone is the pages an AI reads before it helps with pictures.
Nothing else comes along, and there is no page.
`python cli.py take skills --into <ComfyUI>`
