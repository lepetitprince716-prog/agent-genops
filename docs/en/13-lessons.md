English | [中文](../zh/13-lessons.md)

# Lessons

Which mistakes have already cost GPU hours, money or a day of work, and what rule each one
left behind? This page lists incidents, grouped by area, one line each.
Every other page cites its reasons from here.

> **TL;DR**
> - Each line reads: what happened (cost) → rule.
> - Most costs come from three habits: batching before a smoke test, trusting a report instead of the artifact, and routing around a gate.
> - New incidents become rules through [templates/incident-rule.md](../../templates/incident-rule.md).

## Rules for keeping this page

1. **An incident enters the list only after someone checked what happened.** Give the
   cost where it was measured.
   Why: unchecked stories drift with each retelling.
2. **Each incident names the rule it produced and where that rule now lives.**
   Why: a lesson that lives only in chat is lost when the transcript is cleaned.
3. **A rule's reason stays in the file that owns the rule; the changelog keeps one line.**
   Why: policy files get shorter over time, and reasons are the first thing to go.
4. **Two failures of the same task send the agent back to inventory, not to a third attempt.**
   Why: the usual cause is a missing tool or an unread doc, not a coding error.

Machine names: Controller (runs the agents), Box A (finals and training), Box B (drafts and tests),
UMA Box (128 GB of unified memory). See [02-environment.md](02-environment.md).

## Real cases

### Rendering and GPU time

- A txt2img graph was submitted with denoise 0.5 and produced false findings about VAE wash-out (one investigation on a wrong premise) → read the graph that was actually submitted before drawing conclusions.
- One hard-to-render garment was tried 72 times → stop fighting a model's prior; drop the concept or change tool.
- Scheduled tasks re-fired, nine at once; VRAM ran out and a training run froze at step 3 → delete the task definition right after launch is confirmed; query tasks by prefix at wrap-up.
- A full memory free through ComfyUI's `/free` wedged Box A while tearing down its RAM cache → free unloads models only, from one function, and the box is read back after release.
- Gradient checkpointing was turned off because "only 40% VRAM is used"; training hit 15,899 of 16,380 MiB and slowed 9x → peak memory with checkpointing on does not predict peak with it off.
- A style probe ran on the quality stack (3.5 min per image), a queue stop killed only leaf processes so a subshell rendered 5 more, and same-seed overwrites destroyed 30 of 48 images (about 40 min GPU, 15 min re-run, about 1 h schedule slip) → smoke one image first, choose the engine by what the step verifies, isolate each render on landing, stop the whole process group.
- Throwaway test renders kept filling both disks (one black-image debug alone left 20+ images on two machines) → clean up test renders after each round; delete by default and keep the lesson, not the images.
- Unremapped 28-block LoRAs on a 52-block Anima base produced scribbles with no error → remap block indices before attaching.
- A LoRA on a partially loaded INT8 ConvRot checkpoint crashed 6 of 6 runs on ComfyUI 0.33.1 and leaked about 11 GB VRAM that `/free` could not recover → only a service restart freed it on 0.33.1; ComfyUI 0.46.0 fixed INT8 ConvRot LoRA attachment (`+0.50 s` GPU requant, zero leak).
- "release VRAM after every render" reloaded checkpoint and LoRAs on every image of a burst; each free cost a 1.9 s round trip → leases plus an idle reaper replace per-render release.
- Reusing a locally cached output path returned another image's pixels with the new metadata → look up history by prompt; drop local cached-path reuse.
- An identical rerun on ComfyUI 0.27.1 polled until the 1,800 s timeout and looked like a hang → look up the same prompt in history and fetch the existing file; fail fast on 404.
- Img2img returned black images after a long multi-agent session; a restart fixed it and the cause was not captured → on black images, restart the box before debugging precision.
- More pictures were wanted for a style set whose first version was already in training → a set handed to training is frozen and its build refuses to run; additions go under a new version name.
- Bare `--cache-ram` on ComfyUI 0.46.0 defaulted inactive headroom to 100% of RAM (`47.2 GiB` on Box A) and evicted resident models on every workflow switch (`14.13 s` reload vs `0.15 to 0.61 s`) → pass explicit bounds `--cache-ram 4.0 8.0` alongside `--reserve-vram 2.5`.
- A custom KV-reuse wrapper changed per-step tensor shapes inside `comfy-aimdo`'s malloc graph and crashed on step 2 (`aimdo memory compile error`) → call `cleanup_malloc_graph()` on mode or shape transitions.
- ComfyUI 0.46.0's built-in `LoraLoaderBypassModelOnly` silently dropped 126 tuple-keyed fused `qkv` slices on MOSS-Image INT8 and left FP32 adapters uncast → verify applied slice counts and unpack offset tuples in BF16, or use stock `LoraLoaderModelOnly` (`+0.50 s` GPU requant).
- Installing CPU `onnxruntime` alongside `onnxruntime-gpu` hid `CUDAExecutionProvider`, and a `512 MiB` arena cap OOMed at `Conv_83` on `isnet-anime.onnx` (`6.27 s` cold cuDNN init vs `0.314 s` CPU) → isolate `onnxruntime-gpu`, set a `1,536 MiB` arena cap with CPU fallback, and keep one-shot CLI calls on CPU.
- `MAP_PRIVATE` checkpoint mmaps on UMA Box added `+4.0 GiB RssAnon` per `4 GiB` CUDA copy while writable `MAP_SHARED` risked silent on-disk `.safetensors` corruption → map checkpoints with `MAP_SHARED | PROT_READ` (`r--s`) and guard tensors against in-place writes.

### Remote Windows boxes

- A crashed training run on Box B left a zombie Python holding 16 GB+ of memory → between retries, list Python processes, confirm the command line is the trainer (not ComfyUI), kill those PIDs.
- A ComfyUI "restart" did not restart anything → kill the process that owns the listening port, then start.
- A failed window discovery over SSH was read as "the desktop is unusable"; SSH sessions cannot see the console desktop → drive desktop apps through a devtools protocol, not screenshots over SSH.
- 13 orphan multiprocessing Pythons holding 33 GB blocked a verified setup with a misleading storage error → kill by listening port or command line, and check listener identity, not just "port alive".
- A PCIe link reading Gen3 with a 256 MiB BAR was diagnosed as a BIOS fault; one reboot restored Gen5 x16 → reboot and re-measure before blaming hardware.
- Remote PowerShell payloads of 60 KB and more stalled intermittently on one box (1–46 KB never did) → copy large files first, then send a small runner script.
- A CIM module load hung on one box, left orphans and finally blocked the SSH banner (14 timeouts in three weeks) → only plain cmd commands or one process-create call on that box; do not lengthen timeouts.
- A second SSH hop lost its quotes and broke a docker command template → quote once per hop; past three layers, ship a script file.
- Tasks created through SSH only ran while someone was logged on → import task XML as UTF-16 with BOM and S4U logon.
- "send to recycle bin" over a non-interactive SSH session deleted permanently → move files to a same-disk dated quarantine folder with a restore map.
- The agent's Bash tool rewrites `>nul` into `>/dev/null`, a path that does not exist on Windows → write cmd files with the file tool and CRLF; use `>NUL:` in one-liners.
- One box's proxy pointed at a local port with no listener, so dependency installs failed → tell the owner; never edit proxy variables in a job environment.
- Box A's service Scheduled Task launched `powershell.exe` without `-WindowStyle Hidden`, exposing the server to `0xC000013A` console-close exits (`29 s` cold reload) → prepend `-WindowStyle Hidden` in place with `Set-ScheduledTask` instead of unregistering.

### Agents and dispatch

- A headless coding agent asked for an image wrote code that drew polygons → require the native image tool and an explicit escape token when it is missing.
- Two same-family reviewers passed a tests-only PR; a second tool found 6 loose assertions (and 3 more on the next PR) → every test PR gets a mutation-minded review from a different tool.
- An isolation check only printed the resolved root, while a copied config made an isolated subtree write into the main output tree; two same-family agents missed it → isolation tests assert the path resolves inside its own subtree; use a second tool family for review.
- Orphaned worker processes of an agent CLI ran at about 700% CPU for days and overheated the Controller → orphans with parent PID 1 and days-long spin are safe to kill.
- Starting a worker CLI from the sandboxed session shell failed with a nested-sandbox exit 71 → start external workers only through the multiplexer service.
- One advisor call by a worker took 7.7 min and 102k tokens to find redundancy in two text sections → workers never call the advisor and never delegate further.
- Corrections queued to a running worker never arrived; about 4 GB downloaded for nothing → after changing instructions, check the worker's real file activity.
- Three of four Haiku research lanes went off task → research lanes go to Sonnet.
- A literature re-check Workflow ran every agent on the strongest model and burned quota → every Workflow agent call names a cheaper model.
- A Haiku subagent copied 1,643 of about 20,000 base64 characters, three times in a row → the root pushes data in chunks with hash checks.
- Bounded cross-model Gate-1 spec review falsified three speculative CUDA items (step-split `nvfp4`-to-`INT8` swap, `CUDA Graphs` on dynamic-VRAM DiTs, sub-4MP two-node sequence parallelism) pre-code → run bounded `Subtract-Before-Add` and statechart falsification before writing kernel or multi-file code.

### Sessions and context

- The sandbox's git view drifted (one commit under two hashes, deletes written through, commits not) → step 0 runs status, worktree list and HEAD twice and compares; on mismatch stop and write a handoff.
- A relapse into long replies was traced to instruction dilution in long sessions, not a model change → a re-injection hook that fires only after 12 assistant turns.
- A 55-file dirty main checkout was taken for orphaned work, WIP-committed and switched; it belonged to a live session → list live sessions and transcript times before touching a shared checkout.
- A cloud-written handoff misdiagnosed the box link and proposed overwriting the launch definition that auto-picks the route → read the real service definition before acting on a handoff's diagnosis.
- A successor session could not find its files because the handoff omitted working directory and branch → both fields are mandatory in handoffs and tracker notes.
- The successor-session trigger never fired: 70% was computed on a 1M window while compaction ran at 500k (it hit at about 467k) → thresholds use the compaction window in force.
- A task left "in progress, waiting for the owner" produced an empty to-do list at wrap-up → a task waiting on a person is set to blocked.

### Network and gates

- Tightening the policy to managed hooks silently disabled four user hooks → hooks live only in the managed directory.
- Heredoc text that merely contained a wrapper's name matched the gate → write files with the file tool; never mention wrapper names in other commands.
- A box alias passed instead of a resolved URL produced a fake hostname and a 403; a network specialist was dispatched for nothing → the HTTP helper takes the resolved full URL.
- A gate-rejected GitHub sub-command was tried 244 times in 63 sessions over 30 days, copied from doc examples → the sub-command is always rejected and the examples were rewritten.
- An agent declared a public API uncallable after seeing the guard and handed a working command to the owner → send one minimal request and read the real error first.
- The direct link to a box silently fell back to a slow remote path → diagnose from the route cache first, not from proxy rules.
- A 1.5 MB upload through the managed proxy hung until timeout → clear `Expect: 100-continue`.
- About 250 gate rejections in three weeks came from chained, piped or prefixed wrapper calls → one wrapper command per shell call, nothing before or after.
- An SSH session environment holding API keys nearly went into a job queue's state file → job environments come from a variable allow-list.
- A post-tool hook rewrote remote output and the script looked unrun → treat it as a hook output defect; change shape once, then hand the command to the owner.

### Git and CI

- Three review comments left unresolved before merge cost an extra PR → every review comment is dispositioned before merge.
- The production gallery server started from a worktree; its index fell from hundreds of images to single digits → production servers start only from the main checkout, guarded in the script.
- A "pre-existing" gap changed severity under new code and broke 7 of 22 direction cards → judge defects by behaviour at the current tip.
- 8 red CI runs fell into four classes (guard killed an install, unregistered script, state-file size cap, TLS reset) → classify the first error before rerunning; never raise a cap to get green.
- The hosted CI monthly quota ran out → cost-aware lanes: a short job on PRs, heavy lanes weekly and on manual dispatch, a local runner that mirrors the hosted selection.
- One worktree held a whole uncommitted feature (16 tracked files, 10 tests) that no branch had, and another held 255 MB of outputs with no copy in the main checkout → scan and rsync untracked work back before deleting any worktree.
- A reviewer's recursive grep at repo root ran 11+ min and ate its timeout → `git grep` or scoped searches only.
- A review verdict note committed inside the reviewed diff blocked the next review as injection → verdicts live only in PR comments.
- A third review round on one PR wasted time → at most two review rounds; later suggestions go to follow-up PRs.
- A 28-commit branch never had a PR, was believed merged, and an endpoint returned 404 in production → check `git log origin/main` for the file before assuming a merge.
- A large push reported success after a sideband disconnect → verify every push with fetch plus `rev-parse`.

### Web app on the Controller

- New rows in the web studio app's live feed stayed at opacity 0 until a reload on 2 of 3 own submissions; suspected cause, not reproduced: a JS animation library's `initial`/`animate` entrance lost its flag mid-run → run mount-only entrances as a CSS animation keyed on a data attribute, moved with `translate` rather than `transform`.
- A server restart stalled at uvicorn's `Waiting for connections to close` because an open browser tab held an event stream, and the wait has no limit by default → find the client with `lsof`, navigate the tab away or force the exit with a follow-up SIGINT, and let the service manager start the new process.

### Cloud spend

- Civitai's public image endpoint stopped returning generation metadata (10 of 10 empty) → do not assume REST returns metadata; use an import route that parses the page.
- NovelAI's edge returned 403/1010 for the default Python user agent → always send a custom User-Agent.
- Two paid probe commands were pasted in a reply and also approved from an inbox; 19 images were rendered and charged twice → check the ledger and output folder first, default to resume, reconcile counts after.
- The NovelAI cost estimator ran low and the ledger counted free images as paid → use the site's own formula and pixel rule.
- A Midjourney prompt over 1,031 characters was silently rewritten and lost words → keep the prompt body under about 1,000 characters.

### Evaluation and review

- A hand-paraphrased direction intent dropped a slot and the reviewer ranked the wrong winner → build the review intent mechanically from the card.
- Structurally melted images passed the QC gate with zero flags → never skip visual pre-screen and final review because a gate passed.
- An external reviewer and the mechanical layer both failed digit-count calibration → their findings stay auxiliary and never enter scores.
- Reading thumbnails gave a false "detail difference" conclusion → diff pixels before reading contact sheets.
- Stacking two style LoRAs collapsed faces and the automatic gates missed it 10 of 10 times → single-variable ablation, then remove the culprit and add a regression test.
- A crop cut off a toe row and reported a fake success; a human caught it → four-edge enclosure checks plus human final review.
- Artist candidates were filtered by a 500-post threshold that excluded every wanted illustrator (164 to 490 posts) → judge by commercial record, not post counts.
- One evening of per-image verdicts judged the same scene 58 times → the agent judges objective defects; only taste goes to a person, in small batches.
- A 24-cell bare-model matrix wasted human attention → one image per new model, then ask about the LoRA stack.
- A recorded warm timing of 3.8 s re-measured at 2.1 s → re-measure on the production server, drop cold runs, delete stale numbers.
- Artifacts blamed on a new base model came from two strong style LoRAs stacking (found by same-seed dose and leave-one-out tests) → isolate the style stack before judging a model.
- The second control bracket `ctl_2` in an `A-B-A` benchmark repeated `ctl_1`'s graph and seed and returned in `0.07 s` from ComfyUI's sampler cache while `ctl_1` paid `1.4 s` uncached text encoding → fail closed on sampler or asymmetric encoder cache hits (`--strict-cache`) and offset `A_2` seeds.

## Tried and dropped

- **Release VRAM after every render.** Dropped for leases and an idle reaper.
- **Longer timeouts on a hanging remote box.** Dropped for a narrower command shape.
- **Same-family review only.** Dropped after two misses; a second tool family reviews.
- **Polling scripts that wait for CI.** Dropped: check once, wait, check once.

## See also

- [06-render-discipline.md](06-render-discipline.md)
- [05-debugging.md](05-debugging.md)
- [03-dispatch.md](03-dispatch.md)
- [11-safety-and-privacy.md](11-safety-and-privacy.md)
- [12-continuity.md](12-continuity.md)
- [../../templates/incident-rule.md](../../templates/incident-rule.md)
