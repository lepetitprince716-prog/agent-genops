English | [中文](../zh/09-providers.md)

# Providers: local boxes, NovelAI, Midjourney, Civitai, GPT Image

Which backend gets which job, what each one costs, and the operating rules that keep paid
accounts safe. Local render boxes, two web apps driven through a browser pane, one paid cloud API
and one image model reached through a coding agent all sit behind the same root session.

> **TL;DR**
> - Route by the job, not by habit: Midjourney for artistic work, NovelAI V5 for
>   tag-precise anime, GPT Image for typesetting and hard control, the local boxes for everything
>   repeatable, Civitai only under a standing budget.
> - A free local box beats paid cloud for datasets, repeats and stability checks. Cloud is for
>   branching between directions, one image per direction.
> - Every paid call is quoted first, booked in a ledger, resumable, and fails closed.
> - Web apps are driven by a small subagent with exact prompts: submit once, report, never touch
>   the account. Logins stay the owner's. Downloads need consent.

On this page: [Routing table](#routing-table) · [Rules for every provider](#rules-for-every-provider) · [Local boxes](#local-boxes) · [NovelAI](#novelai) · [Midjourney](#midjourney) · [Civitai](#civitai) · [GPT Image](#gpt-image) · [Procedure: browser-pane operator packet](#procedure-browser-pane-operator-packet) · [Procedure: paid Civitai render](#procedure-paid-civitai-render) · [Checklist before any paid call](#checklist-before-any-paid-call) · [Real cases](#real-cases) · [Tried and dropped](#tried-and-dropped)

## Routing table

| Job | Backend | Reached through | Why this one |
|---|---|---|---|
| Artistic image, no template look | Midjourney (V9 default, Niji 8 for anime) | The [midjourney module](../../midjourney/README.md), or a subagent in the browser pane | Highest style ceiling; the account is the risk, so pacing rules apply |
| Tag-precise anime, named artist style | NovelAI V5 Full | API client with a ledger; web app for price probes | On V5 the artist string is the only style lever; free tier covers screening |
| Typesetting, outfit swaps, hard layout control | GPT Image | Codex's native image tool, dispatched through the terminal multiplexer; the web app in the pane is also allowed | Follows precise instructions; beat Flux Kontext on complex outfit swaps |
| Editing, natural-language scenes, realistic characters | Qwen-Image 2.1 | Local, a sidecar ComfyUI instance on Box A | Natural sentences, strong edit mode, 1024x1024 in about 4 s (0.37.0 sidecar) |
| Fast anime exploration, character LoRAs | Anima | Local, both boxes, through the intent router | 5 to 6 s warm on Box B in the fast lane (before the 0.42.1 upgrade) |
| Finished quality images, pose lock, upscale and detailer | Illustrious / NoobAI | Local, Box A quality line | Full detailer stack; style LoRA is the lever |
| Instruction edits (try-on, "change only X") | Flux Kontext, Qwen-Image-Edit-2511 | Local, own workflow | Made for editing; keep it apart from the generic planner |
| Datasets, repeats, stability checks | Box B | Local | Free |
| Cloud fallback for a known local recipe, cloud video | Civitai | REST API through a quote-first client | Paid in Buzz; budget enforced on our side only |

## Rules for every provider

1. **Plan a cloud round by how many images the verdict needs, never by the budget ceiling.**
   Why: local renders are sunk cost and screening rounds saturate fast. A cap is not a target.
2. **Prefer the free local box over paid cloud for datasets.**
   Why: a local box renders them for free.
3. **Quote, then spend, then book.** Every paid call gets a price before it runs, a ledger row
   after it, and a reconciliation at the end. Why: see the double run below.
4. **A paid request that times out or ends unconfirmed is `outcome_unknown`; never retry it
   automatically.** A human checks the provider side first. Why: a retry after a lost reply can
   charge twice.
5. **Credentials are read only when the request is built, go only into the request header, and
   never appear in argv, logs, error text or database rows.** Why: an older Civitai client put
   its token in argv, where any process list could read it. It was replaced.
6. **New tools that gain a cloud path default to plan, preset or dry run.** Auto-render is
   opt-in.
7. **Logins are the owner's.** A login page, Cloudflare check or CAPTCHA stops the agent; the
   owner passes it in the pane. Nobody types credentials for the owner.
8. **Downloads to disk need consent, per batch or within a scope the owner gave.** Report count,
   size and location.

## Local boxes

1. **Box A first, Box B when Box A is busy.** The router computes which boxes can serve the
   request (base model, LoRA, route), then scans Box A. Busy means a non-empty queue, less than
   40 percent of VRAM free, or no answer. Why: a person may be using Box A, and agents yield to them.
2. **Test renders go to Box B without asking; Box A asks first.**
3. **Probe first, then render through one entry point.** With a plain ComfyUI: `GET /queue` to probe,
   `POST /prompt` to render, `GET /history/<id>` to fetch. `comfy.py` in the
   [comfyui skill](../../comfyui/README.md) does all three. Why: a side route skips the idle check and
   the result recording.
4. **Qwen-Image runs as a sidecar, never inside the production instance.** It has its own model
   root, custom-node whitelist and loopback-only port. Why: isolation; the sidecar venv inherits
   the production venv, so upgrading production in place also changes the sidecar.

## NovelAI

1. **Default to V5 Full with `high complexity` when no model is named.** Carry only a light set of
   quality tags and negatives. Why: the V5 quality switch pulls images
   toward sameness.
2. **Screening rounds use the free tier, judged by pixel count.** Only NovelAI's Opus plan has one,
   and on V5 it has [a usage limit](https://docs.novelai.net/en/subscription). Free means one image, at most
   1,048,576 pixels in any shape, at most 28 steps, no base image. Why: measured on the live
   Generate button: 512x768 and 960x1088 cost 0, 1088x1024 is charged. The older
   "three size presets" rule no longer holds. img2img and Enhance are never free.
3. **Quote paid combinations in Anlas before calling them.** Set a daily cap in the local ledger.
4. **Send a custom User-Agent.** Why: the CDN rejected the default Python
   signature with 403/1010.
5. **Keep a local manifest; the API keeps no history.** Why: without it a render cannot be traced.
6. **One caller, no retry on HTTP 429.** All calls go through one client with a shared queue lock
   and ledger. Why: a second ad hoc caller races the ledger and the rate limit.
7. **V5 has no image reference.** No Vibe Transfer, no Precise Reference as of September 2026
   (the V5 encode call returned HTTP 500, uncharged). A job that needs image-locked
   identity targets V4.5. Later status not re-checked.
8. **To keep a chosen composition, upscale the draft and img2img it.** A free 832x1216 draft,
   LANCZOS to 1280x1856, 28 steps, strength 0.4, noise 0, about 11 s. Why: the same seed at
   another size is a different image. This step is paid; quote first.

## Midjourney

1. **Submit at human pace with the [midjourney module](../../midjourney/README.md).** At most 3
   prompts per pack, 10 to 14 seconds apart, no Turbo. It drives your signed-in web session, which
   Midjourney does not support, so you use it at your own risk. No scraping, no third-party API, no
   account, plan or payment changes. Why: the account is the asset.
2. **Moderation reads each word, including words inside `--no`.** If blocked, rephrase; never
   resubmit the same text. Why: repeated blocks risk a warning or a ban.
3. **End every prompt with `--relax`.** Use Fast only when someone is waiting for the image.
4. **Verify speed from the submit response, not the settings panel.** Why: the response states the
   speed each job got.
5. **Never open a job URL directly.** Stay on the create page and read job ids from page data.
   The one exception is `mj-page.mjs`, which opens the job once to press a button that only that page has
   (upscale, vary, rerun, animate).
   Why: loading a job page triggered two Cloudflare checks; the second needed the
   owner.
6. **A rising rate of Cloudflare challenges in one day means slow down.** Fewer full page loads,
   longer gaps, fewer packs. Why: the browser's suspicion score climbs.
7. **A 403 on submit is a block, not a server error.** Wait 10 minutes. A failure after a 200 may
   be resubmitted once. Why: one pack burned 51 calls retrying against 403s.
8. **Keep prompt bodies under about 1,000 characters on V8.2.** Why: bodies of 908 and 1,018
   characters passed unchanged; 1,031 and 1,043 were silently rewritten and lost words.
   Niji 7 kept 1,043. V9 and Niji 8 were not measured.

## Civitai

1. **Free what-if quote before every paid submit.** Why: the price depends on engine, size and
   LoRA count, and the quote costs nothing.
2. **Standing budget: one cap per request and one per local calendar day.** Inside it, no
   per-image confirmation. Over a cap, batch probes and video still ask first. Why: per-image confirmation was the main reason cloud rendering was slow.
3. **Enforce the budget client-side and fail closed.** Why: Civitai has no server-side spending cap
   for an API key. A breach must stop before the network call.
4. **One ledger row per saved image; daily totals count that channel's rows by local calendar
   day.** Why: the ledger is the only spend record we control.
5. **Check the ledger and output directory before any paid run, run with `--resume` by default,
   and reconcile afterwards: ledger rows = rendered files = spec entries.** Extras mean a double
   run. Why: the double run below.
6. **A paid command pasted into a chat reply may already have been run.** Either do not paste it,
   or paste it with `--resume` and assume it ran. Why: the chat app adds a Run button to code
   blocks.
7. **Know the silent field traps.** The Anima checkpoint goes in `diffuserModel`; a `model` field
   is dropped without error. At most 5 LoRAs per call, ecosystem matching the checkpoint. The
   cloud channel does not expose the sampler (it runs euler/simple). Why: each was found by
   reading back the workflow after a paid run.

Prices seen (re-check with a quote): an 832x1216 smoke quoted and charged 15 Buzz in 33.7 s;
a five-LoRA stack 18 Buzz; SDXL text-to-image 4 Buzz through the workflow
endpoint; video from 133 Buzz per 5 s (ltx2) to 1,500 (wan).

## GPT Image

1. **Reach it through a Codex worker in the multiplexer, never from inside the agent sandbox.**
   The root decides the change and reviews the image; Codex generates. Cost seen: about 30k to 70k Codex tokens and 2 to 4
   minutes per image.
2. **Demand the native image tool and give an escape token.** Why: a Codex worker wrote code
   that drew polygon blobs instead of calling the image tool.
3. **Send the delta, not the identity.** The worker reads the spec files; the packet carries only
   scene, pose, view and corrections. Ask it to print its final prompt before generating. Why:
   identity has one source of truth, and the hair line was the line most often dropped.
4. **For local fixes use edit mode with a "change only X, keep everything else" contract.** Why:
   it drifted less than a re-roll; one edit changed only the shoes.

## Procedure: browser-pane operator packet

This is the manual way, for a site with no script or when the midjourney module is not installed.
The root writes prompts and judges images. A small subagent (Haiku 5.5 by default, Sonnet 5.5
for editor masks or odd pages) only submits and reads results. One operator at a time, because
the pane is shared. Dispatch it in the background.

1. Write the packet: action (imagine, vary, upscale, edit), speed suffix on every prompt, the job
   to act on if any, then at most 3 prompts marked "submit verbatim, in order".
2. The operator resizes the pane at the start of its turn (the viewport resets between turns; under
   about 630 px the site shows a phone layout).
3. Per prompt, four calls: find the input, click and type, a separate read-only script call that
   confirms the text landed, then Return and wait 10 seconds. Script calls never go inside a
   batched action.
4. Read results every 45 to 60 seconds. Whole packet: about 25 tool calls at most.
5. On a login, CAPTCHA or Cloudflare page: stop and report. On a lost submission: report, do not
   resend.
6. Report in under 150 words: status per prompt, job URL, settings confirmed, any moderation text
   verbatim.

## Procedure: paid Civitai render

1. Search the ledger for the batch id and count files in the output directory.
2. Take the free quote. Compare it with the cap per request, and today's ledger total plus the
   quote with the cap per day.
3. Inside both caps: render with `--resume`, append the ledger row. Outside, or a batch probe, or
   video: restate parameters and total, and ask.
4. Reconcile ledger rows, files and spec entries. Report any mismatch as a possible double run.

## Checklist before any paid call

- [ ] Could a local box answer the same question for free?
- [ ] How many images does the verdict need? Is the plan that number?
- [ ] Quote taken, both caps checked, ledger and output directory searched?
- [ ] Resume flag on?
- [ ] No credential in argv, logs or the reply?
- [ ] If a download follows: consent given for this batch?

## Real cases

- **A paid batch that ran twice.** Two paid probe commands were pasted into a reply. The owner
  clicked the Run button on the block and then approved in the inbox, and the agent ran them
  again. Every image was rendered and charged twice. Rule: ledger check first, `--resume`
  by default, reconcile counts, treat pasted commands as already run.
- **Job page.** Loading a Midjourney job URL raised two Cloudflare checks. Rule: stay
  on the create page.
- **Runaway packs.** A Haiku pack of 3 prompts used 49 calls and flipped pages into a
  Cloudflare check; another pack used 51 calls against 403s that looked like server errors. Rule:
  25-call cap, no job pages, read the submit status code.
- **Truncated upload.** A Haiku subagent copied 1,643 of about 20,000 base64 characters
  of a reference image, three times in a row. Rule: the root pushes 6,000-character chunks, each
  checked by a SHA-256 prefix; the subagent only clicks and runs the given snippet.
- **NovelAI cost estimator.** The old formula priced 1536x1024 at 23 steps at 8 Anlas;
  the site charged 39. Rule: use the site's formula and the pixel rule.
- **Civitai metadata gone.** The public image endpoint returned empty generation
  metadata for 10 of 10 images, with and without a token. Rule: do not assume the REST API returns
  recipes.

## Tried and dropped

- Per-image confirmation for Civitai: replaced by the standing budget.
- NovelAI free-tier rule by size presets: replaced by the pixel rule.
- Judging an artist's reach by Danbooru post count: commercial illustrators sit low there. A
  500-post threshold excluded every wanted candidate (they had 164 to 490 posts).
- Harvesting niche artists (8 to 99 posts) for NovelAI: 49 images, 6 hits, and V5 cannot learn
  them.
- The Civitai "recipe" endpoint: 12 Buzz for an image that costs 4 through the workflow endpoint,
  and it silently drops unknown fields.
- The Civitai MCP `submit_workflow` tool: it dropped steps across three transports. Direct REST
  with the same token works.
- Changing Midjourney speed in the settings panel, and its Download button: replaced by the
  `--relax` suffix and `mj fetch`.

## See also

- [06-render-discipline.md](06-render-discipline.md): smoke before batch, GPU etiquette
- [08-inventory.md](08-inventory.md): ledgers, archive, quotas
- [10-prompting-and-review.md](10-prompting-and-review.md): prompt rules per family and the
  review loop
- [11-safety-and-privacy.md](11-safety-and-privacy.md): managed egress and secrets
- [03-dispatch.md](03-dispatch.md): subagent tiers and external workers
