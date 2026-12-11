# gpt-curator

Curate SFW image datasets with resumable Codex vision screening and a local SQLite ledger. The CLI reads source images in place and writes reports and exports to a separate directory.

## Quick start

Use Python 3.11+ and an authenticated Codex CLI with multimodal and structured-output support. Install Pillow for pixel checks and contact sheets. Without Pillow, you can still scout, run `prefilter --skip-pixels`, plan a screen with `--dry-run --skip-pixels`, inspect the ledger, and freeze an existing reviewed pool.

Set `POOL` and `WORK` to separate directories outside your code checkout. Set `SFW_GATE` to your local gate command, for example `python3 sfw_gate.py --strict --json`. From this project directory:

```sh
bin/gpt-curator scout --input "$POOL" --out-dir "$WORK" --sfw-gate-cmd "$SFW_GATE"
bin/gpt-curator run --input "$POOL" --out-dir "$WORK" --ledger "$WORK/verdicts.sqlite" \
  --sfw-gate-cmd "$SFW_GATE" --deep-borderline
bin/gpt-curator stats --ledger "$WORK/verdicts.sqlite"
```

`python3 -B -m gpt_curator` is equivalent to `bin/gpt-curator` from the project directory. Use `<subcommand> --help` for settings such as recursive scanning, model and effort, anchor images, and minimum pool size.

| Command | Output and behavior |
| --- | --- |
| `scout` | `S1_SOURCE_SCORECARD.json`: grade up to 12 evenly spaced source plates. |
| `prefilter` | `prefilter_manifest.json`: accepted plates plus explicit `FAIL` entries. Checks quarantine and exact SHA duplicates, then checks decode, short side (default 512 px), aspect ratio (default ≤3), alpha (minimum 250), and 64-bit dHash distance (default ≤4). Near duplicates keep the highest pixel area, then the first sorted path. |
| `screen` | `screening_results.json`: review grids of nine plates by default using parallel workers. `--anchors` adds up to three style references. `--deep-borderline` rechecks undecided plates with a full view and native-pixel crop. |
| `audit-pool` | `POOL_AUDIT_REPORT.json`: effective `KEEP` count versus the floor (default 55), shot and lighting counts, and the mean, p10, and p90 of per-image mean OKLab lightness. A live run also judges a sheet of up to 64 sampled plates. Without Pillow, dry-run lightness is `null`. |
| `freeze` | `dataset/`, `SHA256SUMS.txt`, and `CURATION_MANIFEST.json`: export effective `KEEP` plates with craft score ≥7 by default. Export names use SHA-256 plus the original extension. An existing dataset is never replaced. |
| `run` | Prefilter → screen → audit → freeze. Freezes the exact audited pool only when the final audit is `GO`. |
| `stats` | JSON counts of stored verdicts, permanent quarantines, and runs. Verdict counts include historical stages and rubrics, not just effective verdicts. |

## Gates, resume, and export

- Before sending images to Codex, provide `--sfw-gate-cmd` or explicitly opt out with `--allow-unverified-sfw` for trusted inputs. This also applies to style anchors and standalone live pool audits. The command is parsed as argv, not run in a shell; a standalone `{files}` argument expands to image paths, otherwise paths are appended. The gate may return:
  - `{"results":[{"path":"…","ok":true}]}`, or per-image `verdict` values `PASS`, `FAIL`, or `UNVERIFIED` (the strict SFW gate format);
  - `{"passed":["…"],"failed":[]}`; or
  - stdout lines such as `PASS scene.png` or `FAIL scene.png`. A bare filename is accepted in text output only when unique in the input to the gate.
- Only explicit per-path passes proceed. Missing verdicts are held; failed, ambiguous, and malformed responses cannot pass an item. Exit 1 may report mixed passes and failures. Other nonzero gate exits stop the stage.
- Rerun `screen` with the same ledger and rubric to reuse completed sheets. Task, brief, anchor bytes, model settings, and grid size are part of the rubric hash. You can turn on `--deep-borderline` later without repeating grid calls when the other settings stay the same. If a pool has `KEEP` verdicts under multiple rubrics, pass `--rubric-hash` to `audit-pool` or `freeze`.
- A model `REJECT` quarantines the exact SHA-256 across all rubrics, even after a later `KEEP`. The Python API allows a deliberate reversal via `Ledger.unquarantine(sha, force_reason="…")`; it records the reason and leaves prior verdicts intact. A quarantine takes effect for future exports and does not rewrite completed datasets.
- Use copy mode for independent exports. Hardlinks share bytes with the originals and require the same filesystem; keep both sides read-only. An optional `--pretrain-gate-cmd` receives staged file paths or a standalone `{dataset}` directory argument. It must exit 0 and leave the staged files intact. Verify an export from its output directory with `sha256sum -c SHA256SUMS.txt`.
- `screen --dry-run` still applies prefilter and SFW rules; it skips Codex and verdict writes. `audit-pool --dry-run` only computes local metrics. Live `audit-pool` and `run` exit 1 when the final audit is not `GO`; command or gate execution errors exit 2.

## Tests

Run `./check`. The core suite runs without third-party dependencies. Installing Pillow also enables the pixel, sheet, and rendered end-to-end tests. The suite uses local mock responses and does not call Codex or any network service.
