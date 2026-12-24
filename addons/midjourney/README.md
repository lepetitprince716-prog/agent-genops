# Midjourney

Midjourney has no interface for programs, and its [terms](https://docs.midjourney.com/hc/en-us/articles/32083055291277-Terms-of-Service) do not allow automated tools. So the person sends the prompt. This add-on does what comes before and after: the prompt is written, checked and copied, and the picture they chose lands on the same sheet and goes on from there. A test makes sure that nothing in here speaks to Midjourney.

| File | Does |
|---|---|
| `rules.py` | takes a prompt apart, puts it together and checks it |
| `card.py`, `card.json` | the prompt and the rulers are the same thing: a value stands in the prompt as its parameter, and one written there moves its ruler |
| `desk.py` | reading while somebody writes, remembering when the prompt was taken along, taking the picture in |
| `writing/` | how V9 and Niji 8 read |

The first part of `rules.py` is the check of [midjourney/scripts/mj.ts](../../midjourney/scripts/mj.ts) once more. `tests/mj_lint.json` holds what that script answers to 204 prompts, and where Bun is installed the test asks it every ninth again. Two of its rules are for people who send many and are left out on the desk: that the speed is always named, and that Turbo is never used.

For an AI that drives the page there is [the workshop](../../midjourney/). Midjourney forbids it and may close an account for it.

## What bites

- A parameter that takes one value ends there. What is written behind it is never read by Midjourney, and the check says so.
- Which parameters exist is a list in `rules.py` with the day it was read. When a version comes, look at the list, the two writing cards and `card.json`.
