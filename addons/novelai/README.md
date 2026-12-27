# NovelAI

Draws with the person's own account through the [official interface](https://image.novelai.net/docs/index.html).

What it goes by, read at the source on 2026-12-22: every single generation is to be started by a human action; scripts, loops, batches and scheduled runs are not allowed; a tool that writes the prompt while a person starts the picture is. So:

- **One press, one picture.** `novelai_draw` is the only thing that asks for one. It is offered to the page only, it needs a version that waits for the person, and it does nothing with one that is under way or finished. An AI lays everything out with `make`; a question with the price goes to the person, and their yes counts for exactly what they were asked about (`about` is its fingerprint).
- **No request without a click**, not even for the balance. What was said last is kept in `purse.json`. The press asks for the plan first, and when the picture would cost more than the button said, nothing is sent and the new price is shown.
- **The price** is not told to programs. `price.py` does the arithmetic of the service's own page from `prices.json`, where the sources and the day stand. After each picture the balance is read and the real cost written on the sheet; when it was dearer, the next price is told with that.
- **The key** is typed once on the page and locked with Windows' own protection for this person (`key.py`). Nothing returns it. Without Windows it stays in memory until ComfyUI closes. A program that runs as the same person could open the lock too; that is as far as this protection goes.

| File | Does |
|---|---|
| `service.py` | the requests, and what each refusal means |
| `card.py`, `card.json` | what is laid out, and the question to the person |
| `desk.py` | what the page can do |
| `price.py`, `prices.json`, `purse.py` | what a picture costs, what is left, what it really took |
| `tests/pretend_service.py` | a small service of our own for the tests. `UNDERLIGHT_NOVELAI_AT=http://127.0.0.1:<port>` leads a running desk to it; an address outside this computer is ignored |

## What bites

- Nothing here was tried with a real account. The form of the request follows the published description and what others report to work.
- The service turns away Python's own `User-Agent`. We say who we are.
- `v4_prompt` and `v4_negative_prompt` are needed for V5 too; without them it answers 500.
- When the line breaks after the wish was sent, nobody tries again by itself. The balance says whether it was paid.
