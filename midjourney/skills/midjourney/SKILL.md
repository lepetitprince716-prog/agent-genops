---
name: midjourney
description: Check Midjourney prompts offline, submit paced batches through ego-browser, preview numbered contact sheets without redundant CDN downloads, and retrieve selected 4K originals.
license: Apache-2.0
---

# Midjourney

Install the module's scripts on PATH using the [guide](../../MIDJOURNEY_LAZY_PACK.md). See [parameters](references/parameters.md) for model differences.

- MUST run `mj doctor --offline` and `mj lint '<prompt>'` before submitting. Fix FAIL, explain WARN and follow applicable NEXT commands.
- MUST NOT use Turbo, scraping APIs or concurrent submissions. Use Relax unless Fast is requested. Send at most three prompts per pack, 10 to 14 seconds apart.
- MUST hand login and Cloudflare/CAPTCHA challenges to the user. Stop on moderation, persistent 403 or ambiguous submission. Check `mj feed --log` before considering a retry.

## Standard workflow

1. Run `mj doctor`, then `mj status`. Report unexpected speed, attachments or pinned defaults.
2. Write a JSON array of named prompts as in the [example](../../examples/prompts.example.json). Run `mj batch outputs/prompts.json --out outputs/run --peek`.
3. Show the sheet. Map the user's pick to job_id and zero-based index in the index JSON.
4. For a requested enlargement run `mj upscale "$JOB" "$INDEX" 4k`. Set CHILD to the returned job_id. Run `mj wait "$CHILD"`, then `mj fetch "$CHILD" --idx 0 --size full`.
