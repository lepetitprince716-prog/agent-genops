// High-efficiency Midjourney CLI over ego lite (`ego-browser nodejs`).
// All submissions go through /imagine's real prompt box with human pacing (max 3/pack, 10-14s jitter).
// Emits pure JSONL on stdout and clean diagnostics on stderr.
import { appendFileSync, existsSync, mkdirSync, readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";

const DEFAULT_OUT = process.env.MJ_OUT_DIR ?? resolve("outputs/midjourney");
const MAX_PROMPTS = 3;
const EXPLORE_TABS = ["top_month", "hot", "styles_hot", "styles_top"];
const KINDS: Record<string, string[]> = { vary: ["subtle", "strong"], rerun: ["standard", "thinking"], upscale: ["4k", "subtle", "creative"] };
const py = process.env.MJ_PYTHON ?? (existsSync(".venv/bin/python") ? resolve(".venv/bin/python") : "python3");

function flag(args: string[], name: string): string | undefined {
  const i = args.indexOf(name);
  if (i < 0) return undefined;
  const v = args[i + 1];
  if (!v || v.startsWith("--")) throw new Error("missing value for " + name);
  args.splice(i, 2);
  return v;
}

function hasSwitch(args: string[], name: string): boolean {
  const i = args.indexOf(name);
  if (i < 0) return false;
  args.splice(i, 1);
  return true;
}

function parseIndices(spec: string): { all: boolean; idx: number[] } {
  if (spec === "all") return { all: true, idx: [0, 1, 2, 3] };
  const out = new Set<number>();
  for (const part of spec.split(",")) {
    const trimmed = part.trim();
    if (!trimmed) continue;
    const range = trimmed.match(/^(\d+)-(\d+)$/);
    if (range) {
      const lo = Number(range[1]);
      const hi = Number(range[2]);
      if (lo > hi || lo < 0 || hi > 23) throw new Error(`invalid index range: ${trimmed}`);
      for (let k = lo; k <= hi; k++) out.add(k);
    } else if (/^\d+$/.test(trimmed)) {
      const n = Number(trimmed);
      if (n < 0 || n > 23) throw new Error(`index out of 0-23: ${trimmed}`);
      out.add(n);
    } else {
      throw new Error(`invalid index spec: ${trimmed}`);
    }
  }
  const idx = [...out].sort((a, b) => a - b);
  if (!idx.length) throw new Error("empty --idx");
  return { all: false, idx };
}

export function validatePrompt(input: string): void {
  const p = input.toLowerCase().replace(/--version\b/g, "--v");
  if ((p.match(/(?:^|\s)--(?:relax|fast)(?=\s|$)/gi) ?? []).length !== 1) throw new Error(`prompt requires exactly one of --relax or --fast: ${p}`);
  if (/--niji\s+8\b/.test(p)) {
    const unsupported = p.match(/(?:^|\s)(--(?:q|quality|draft|exp|cref|cw|oref|dref|turbo))(?=\s|=|$)/);
    if (unsupported) throw new Error(`${unsupported[1]} is unsupported on Niji 8: ${p}`);
    if (p.includes("::")) throw new Error(`multi-prompt "::" is unsupported on Niji 8: ${p}`);
  }
  if (/--turbo\b/.test(p)) throw new Error(`--turbo is not allowed: ${p}`);
  const isNiji = /--niji\b/.test(p);
  const isV7 = /--v\s+7\b/.test(p);
  const isV6 = /--v\s+6(\.1)?\b/.test(p);
  const model = isNiji ? "Niji " + p.match(/--niji\s+(\d+)/)?.[1] : "V" + (p.match(/--v\s+([\d.]+)/)?.[1] ?? "9");
  if (!isV6 && p.includes("::")) throw new Error(`multi-prompt "::" is unsupported on ${model}`);
  if (!isV6 && /--stop\b/.test(p)) throw new Error(`--stop is unsupported on ${model}`);
  if (!isV6 && !isV7 && !isNiji) {
    const bad = p.match(/(?:^|\s)(--(?:[oc]ref|sv\s+4|quality|q))\b/);
    if (bad) throw new Error(`${bad[1]} is unsupported on ${model}`);
  }
  if (/--niji\s+[4567]\b/.test(p) && /--draft\b/.test(p)) throw new Error(`--draft is unsupported on Niji 7 and earlier: ${p}`);
}

const ENGINE_PATH = join(import.meta.dir, "mj-page.mjs");
const ENGINE_SRC = readFileSync(ENGINE_PATH, "utf8");

function runPage(req: Record<string, unknown>, printStdout = true): { rows: Record<string, unknown>[]; exitCode: number; errText: string } {
  const space = process.env.MJ_SPACE?.trim();
  const payload = space && !req.space ? { ...req, space } : req;
  const proc = Bun.spawnSync(["ego-browser", "nodejs"], {
    stdin: Buffer.from(`const REQ = ${JSON.stringify(payload)};\n${ENGINE_SRC}`),
    stdout: "pipe",
    stderr: "pipe",
  });
  const combined = `${proc.stdout.toString("utf8")}\n${proc.stderr.toString("utf8")}`;
  const rows: Record<string, unknown>[] = [];
  const errLines: string[] = [];

  for (const raw of combined.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    if (line.startsWith("__MJ__:")) {
      const jsonStr = line.slice("__MJ__:".length);
      try {
        const parsed = JSON.parse(jsonStr) as Record<string, unknown>;
        rows.push(parsed);
        if (printStdout) process.stdout.write(`${JSON.stringify(parsed)}\n`);
      } catch {
        errLines.push(line);
      }
    } else if (/^ego's nodejs process exited with code \d+\.?$/.test(line)) {
      continue;
    } else if (line.startsWith("mj:") || proc.exitCode !== 0) {
      errLines.push(line);
    }
  }

  const exitCode = proc.exitCode ?? 1;
  const errText = errLines.join("\n").trim();
  if (errText && (exitCode !== 0 || errText.includes("mj:"))) {
    process.stderr.write(`${errText}\n`);
  }
  return { rows, exitCode, errText };
}

function sleepSync(ms: number): void {
  Bun.sleepSync(ms);
}

function jitterMs(loS: number, hiS: number): number {
  return Math.round((loS + Math.random() * (hiS - loS)) * 1000);
}

type FetchSize = "small" | "thumb" | "full";
type SubmitRow = Record<string, unknown>;
type SubmissionResult = ReturnType<typeof runPage>;

interface BatchItem {
  name: string;
  prompt: string;
  size?: FetchSize;
  idx?: string;
}

function subJobs(row: SubmitRow): SubmitRow[] {
  return Array.isArray(row.sub_jobs) ? row.sub_jobs : [];
}

function submittedJobs(row: SubmitRow) {
  const jobs = new Map<string, SubmitRow & { job_id: string }>();
  for (const job of [row, ...subJobs(row)]) {
    const id = job?.job_id;
    if (typeof id === "string" && id && !jobs.has(id)) jobs.set(id, { ...job, job_id: id });
  }
  return [...jobs.values()];
}

function tileCount(job: SubmitRow): number | undefined {
  const n = job.batch_size;
  return typeof n === "number" && Number.isInteger(n) && n > 0 ? n : undefined;
}

function needsReconcile(row: SubmitRow): boolean {
  const hasId = (job: SubmitRow) => typeof job?.job_id === "string" && job.job_id.length > 0;
  return row.needs_reconcile === true || row.status === "unknown" || !hasId(row) ||
    subJobs(row).some((job) => !hasId(job));
}

function unexpectedProfile(row: SubmitRow, inputPrompt: string) {
  if (/(?:^|\s)--(?:p|profile)(?=\s|=|$)/i.test(inputPrompt)) return undefined;
  return submittedJobs(row).find((job) => Array.isArray(job.personalization) && job.personalization.length > 0);
}

function* parseJobRows(jsonl: string): Generator<SubmitRow> {
  for (const line of jsonl.split(/\r?\n/)) {
    if (!line.trim()) continue;
    yield JSON.parse(line) as SubmitRow;
  }
}

export function readBatchRecords(jsonl: string): Map<string, SubmitRow> {
  const recorded = new Map<string, SubmitRow>();
  for (const row of parseJobRows(jsonl)) {
    if (row.name) recorded.set(String(row.name), row);
  }
  return recorded;
}

function checkRecordedSubmission(item: BatchItem, row: SubmitRow, logPath: string, strictNoProfile: boolean) {
  if (needsReconcile(row)) {
    const reason = [row.status, row.http ? `HTTP ${row.http}` : null, row.reason].filter(Boolean).join("; ");
    throw new Error(`reconcile_required: ${item.name} in ${logPath}${reason ? ` (${reason})` : ""}; check the feed and record confirmed job IDs before resuming`);
  }
  if (strictNoProfile) {
    const job = unexpectedProfile(row, typeof row.prompt === "string" ? row.prompt : item.prompt);
    if (job) throw new Error(`--strict-no-profile: unexpected personalization on ${item.name} (${job.job_id}); stopping batch`);
  }
}

export function planBatch(items: BatchItem[], recorded: Map<string, SubmitRow>, logPath: string, strictNoProfile = false) {
  return items.filter((item) => {
    const row = recorded.get(item.name);
    if (!row) return true;
    checkRecordedSubmission(item, row, logPath, strictNoProfile);
    return false;
  });
}

export function persistSubmitPack(
  pack: BatchItem[],
  sub: SubmissionResult,
  logPath: string,
  strictNoProfile: boolean,
  persist: (row: SubmitRow) => void,
) {
  const records = sub.rows.map((row, i) => {
    const record = {
      ...row,
      name: pack[i]?.name,
      submitted_at: new Date().toISOString(),
      ...(needsReconcile(row) ? { needs_reconcile: true } : {}),
    };
    persist(record);
    return record;
  });
  // Only inspect failures once all returned rows (including successful siblings) are on disk.
  for (const [i, item] of pack.slice(0, records.length).entries()) {
    const row: SubmitRow = records[i];
    checkRecordedSubmission(item, row, logPath, strictNoProfile);
    if ([row, ...subJobs(row)].some((job) => job?.softban)) {
      throw new Error(`SOFTBAN on ${item.name}; stopping batch immediately`);
    }
    if (row.status !== "submitted" && row.status !== "submitted_with_extras") {
      throw new Error(`submit failed on ${item.name}: ${JSON.stringify(row)}`);
    }
    const withExtras = [row, ...subJobs(row)].find((job) => Array.isArray(job?.extras) && job.extras.length > 0);
    if (row.status === "submitted_with_extras" || withExtras) {
      throw new Error(`unexpected extras on ${item.name}: ${JSON.stringify(withExtras?.extras ?? row.extras)}`);
    }
    if (Array.isArray(row.failures) && row.failures.length) {
      throw new Error(`submit partially failed on ${item.name}: ${JSON.stringify(row.failures)}`);
    }
  }
  if (sub.exitCode !== 0 || records.length !== pack.length) {
    throw new Error(`submit returned ${records.length}/${pack.length} rows (rc=${sub.exitCode}): ${sub.errText}`);
  }
  return pack.flatMap((item, i) => submittedJobs(records[i]).map((job) => ({
    item, jobId: job.job_id, batchSize: tileCount(job),
  })));
}

export function missingIndices(jobId: string, indices: number[], size: FetchSize, files: Iterable<string>): number[] {
  const names = new Set(files);
  return indices.filter((i) => {
    const pad = indices.length > 4 ? String(i).padStart(2, "0") : String(i);
    const stem = `${jobId.slice(0, 8)}_${pad}`;
    if (size === "full") return !names.has(`${stem}.png`) && !names.has(`${stem}.webp`);
    return !names.has(`${stem}_${size === "small" ? 384 : 640}.webp`);
  });
}

function peekJobsFromRecords(rows: Iterable<SubmitRow>, include: (name: string) => boolean) {
  const jobs = new Set<string>();
  const jobNames: Record<string, string> = {};
  const jobSrefs: Record<string, string[]> = {};
  const jobTileCounts: Record<string, number> = {};
  for (const row of rows) {
    const name = String(row.name || "");
    if (!include(name)) continue;
    for (const job of submittedJobs(row)) {
      const id = job.job_id.toLowerCase();
      jobs.add(id);
      if (name) jobNames[id] = name;
      if (Array.isArray(job.sref_codes)) jobSrefs[id] = job.sref_codes.map(String);
      const n = tileCount(job);
      if (n !== undefined) jobTileCounts[id] = n;
    }
  }
  return { jobs: [...jobs], jobNames, jobSrefs, jobTileCounts };
}

function runBatch(rest: string[]): number {
  const outArg = flag(rest, "--out");
  const sizeMode = (flag(rest, "--size") ?? "auto") as "auto" | FetchSize;
  const packPauseS = Number(flag(rest, "--pack-pause") ?? 25);
  const timeoutS = Number(flag(rest, "--timeout") ?? 600);
  const onlyArg = flag(rest, "--only");
  const strictNoProfile = hasSwitch(rest, "--strict-no-profile");
  const peekAfter = hasSwitch(rest, "--peek");
  const noFetch = hasSwitch(rest, "--no-fetch") || peekAfter;
  const only = onlyArg ? new Set(onlyArg.split(",").map((s) => s.trim()).filter(Boolean)) : null;

  if (rest.length !== 1 || !outArg) {
    throw new Error("usage: batch <prompts.json> --out <DIR> [--size auto|small|thumb|full] [--pack-pause 25] [--timeout 600] [--only a,b] [--no-fetch] [--peek] [--strict-no-profile]");
  }
  const specPath = resolve(rest[0]);
  const outDir = resolve(outArg);
  if (!existsSync(specPath)) throw new Error(`prompts file not found: ${specPath}`);
  const raw = JSON.parse(readFileSync(specPath, "utf8"));
  const items: BatchItem[] = Array.isArray(raw) ? raw : raw.prompts;
  if (!Array.isArray(items) || !items.length) throw new Error("prompts.json must be an array or { prompts: [...] }");

  for (const item of items) {
    if (!item.name || !item.prompt) throw new Error(`each item needs name & prompt: ${JSON.stringify(item)}`);
    validatePrompt(item.prompt);
  }

  mkdirSync(outDir, { recursive: true });
  const logPath = join(outDir, "jobs.jsonl");
  const recorded = readBatchRecords(existsSync(logPath) ? readFileSync(logPath, "utf8") : "");
  const selected = items.filter((item) => !only || only.has(item.name));
  const todo = planBatch(selected, recorded, logPath, strictNoProfile);

  const chooseFetch = (item: BatchItem, batchSize?: number) => {
    const isDraft = /--draft\b/.test(item.prompt);
    const sz = item.size ?? (sizeMode === "auto" ? (isDraft ? "small" : "thumb") : sizeMode);
    const idxSpec = item.idx ?? (isDraft ? "0-23" : "0-3");
    const idx = idxSpec === "all"
      ? Array.from({ length: batchSize ?? (isDraft ? 24 : 4) }, (_, i) => i)
      : parseIndices(idxSpec).idx;
    return { size: sz, idx };
  };

  const filesIn = (dir: string) => existsSync(dir)
    ? readdirSync(dir, { withFileTypes: true }).filter((ent) => ent.isFile()).map((ent) => ent.name)
    : [];
  const fetchOne = (item: BatchItem, jobId: string, batchSize?: number) => {
    const dir = join(outDir, item.name);
    const f = chooseFetch(item, batchSize);
    const missing = missingIndices(jobId, f.idx, f.size, filesIn(dir));
    if (!missing.length) {
      process.stdout.write(`${JSON.stringify({ event: "fetch_skipped", name: item.name, job_id: jobId, existing: f.idx.length })}\n`);
      return;
    }
    const res = runPage({ cmd: "fetch", job: jobId, outDir: dir, idx: missing, size: f.size, padded: f.idx.length > 4 }, false);
    const saved = res.rows.filter((r) => r.status === "saved" || r.status === "exists").length;
    const stillMissing = missingIndices(jobId, f.idx, f.size, filesIn(dir));
    process.stdout.write(`${JSON.stringify({ event: "fetched", name: item.name, job_id: jobId, size: f.size, saved, total: f.idx.length, dir, missing_indices: stillMissing })}\n`);
    if (res.exitCode !== 0) throw new Error(`fetch failed on ${item.name} (${jobId}): ${res.errText}`);
    if (stillMissing.length) throw new Error(`fetch incomplete on ${item.name} (${jobId}): missing indices ${stillMissing.join(", ")}`);
  };

  // Finish pending downloads from prior interrupted runs before submitting new packs.
  if (!noFetch) {
    const pendingJobs: { item: BatchItem; jobId: string; batchSize?: number }[] = [];
    for (const item of selected) {
      const row = recorded.get(item.name);
      if (!row) continue;
      const files = filesIn(join(outDir, item.name));
      for (const job of submittedJobs(row)) {
        const batchSize = tileCount(job);
        const f = chooseFetch(item, batchSize);
        if ((item.idx === "all" && batchSize === undefined) || missingIndices(job.job_id, f.idx, f.size, files).length) {
          pendingJobs.push({ item, jobId: job.job_id, batchSize });
        }
      }
    }
    if (pendingJobs.length) {
      const waitRes = runPage({ cmd: "wait", jobs: pendingJobs.map((p) => p.jobId), timeoutS }, false);
      if (waitRes.exitCode !== 0) throw new Error(`wait failed for pending jobs: ${waitRes.errText}`);
      for (const [k, p] of pendingJobs.entries()) {
        const waited = waitRes.rows.find((row) => row.job === p.jobId);
        fetchOne(p.item, p.jobId, p.batchSize ?? (waited && tileCount(waited)));
        if (k < pendingJobs.length - 1) sleepSync(jitterMs(4, 7));
      }
    }
  }

  process.stdout.write(`${JSON.stringify({ event: "batch_plan", total: items.length, already_recorded: recorded.size, todo: todo.length, outDir })}\n`);

  for (let start = 0; start < todo.length; start += MAX_PROMPTS) {
    const pack = todo.slice(start, start + MAX_PROMPTS);
    const sub = runPage({ cmd: "submit", prompts: pack.map((p) => p.prompt), strictNoProfile }, false);
    const packJobs = persistSubmitPack(pack, sub, logPath, strictNoProfile, (record) => {
      appendFileSync(logPath, `${JSON.stringify(record)}\n`);
      const { name, job_id, status, mode, softban, size, batch_size, sref_codes, personalization,
        panel_defaults, extras, web_url, sub_jobs, failures, unexpected_profile, needs_reconcile } = record;
      if (typeof name === "string") recorded.set(name, record);
      process.stdout.write(`${JSON.stringify({ event: "submitted", name, job_id, status, mode, softban, size,
        batch_size, sref_count: Array.isArray(sref_codes) ? sref_codes.length : 0, personalization, panel_defaults,
        extras, web_url, sub_jobs, failures, unexpected_profile, needs_reconcile })}\n`);
    });

    const waitRes = runPage({ cmd: "wait", jobs: packJobs.map((p) => p.jobId), timeoutS }, false);
    for (const wr of waitRes.rows) {
      process.stdout.write(`${JSON.stringify({ event: "wait", ...wr })}\n`);
    }
    if (waitRes.exitCode !== 0) throw new Error(`wait failed: ${waitRes.errText}`);

    if (!noFetch) {
      for (let i = 0; i < packJobs.length; i++) {
        const { item, jobId, batchSize } = packJobs[i];
        const waited = waitRes.rows.find((row) => row.job === jobId);
        fetchOne(item, jobId, batchSize ?? (waited && tileCount(waited)));
        if (i < packJobs.length - 1) sleepSync(jitterMs(4, 7));
      }
    }

    if (start + MAX_PROMPTS < todo.length) {
      const pauseMs = jitterMs(packPauseS, packPauseS + 15);
      process.stdout.write(`${JSON.stringify({ event: "pack_pause", ms: pauseMs })}\n`);
      sleepSync(pauseMs);
    }
  }

  if (peekAfter && existsSync(logPath)) {
    const batchNames = new Set(selected.map((it) => it.name));
    const peekJobs = peekJobsFromRecords(recorded.values(), (name) => batchNames.has(name));
    if (peekJobs.jobs.length) {
      const peekRes = runPage(
        {
          cmd: "peek",
          outDir: join(outDir, "sheets"),
          outFile: null,
          ...peekJobs,
          limit: peekJobs.jobs.length * 4,
          cols: null,
          perPage: null,
          sidStart: "S01",
          source: "organize",
          raw: false,
          title: null,
        },
        false,
      );
      for (const pr of peekRes.rows) {
        process.stdout.write(`${JSON.stringify({ event: "peek", ...pr })}\n`);
      }
      if (peekRes.exitCode !== 0) throw new Error(`peek failed: ${peekRes.errText}`);
    }
  }

  process.stdout.write(`${JSON.stringify({ event: "batch_done", logPath, outDir })}\n`);
  return 0;
}

function lint(prompt: string, json: boolean) {
  const warnings: string[] = [];
  let error = "";
  try { validatePrompt(prompt); } catch (e) { error = (e as Error).message; }
  for (const tag of prompt.match(/\b(masterpiece|best quality|8k|ultra hd|award-winning|highly detailed)\b/gi) ?? [])
    warnings.push("Replace quality tag with a visible detail: " + tag);
  for (const [word, replacement] of Object.entries({
    "full-bleed": "borderless", knob: "fader or dial", ahoge: "stray hair curl", breastplate: "cuirass",
  })) {
    if (new RegExp("\\b" + word + "\\b", "i").test(prompt))
      warnings.push("Possible moderation ambiguity: " + word + " → " + replacement);
  }
  if (/--no\s+(?:(?!\s--).)*\bclothing\b/i.test(prompt))
    warnings.push("--no can split words and negate clothing separately");
  if (/\b(character|portrait|woman|man|girl|boy|face)\b/i.test(prompt) &&
      Number(prompt.match(/--w(?:eird)?\s+([\d.]+)/i)?.[1]) > 100)
    warnings.push("--w above 100 may distort faces");
  const status = error ? "FAIL" : warnings.length ? "WARN" : "OK";
  const next = error ? "mj lint 'Ink landscape --v 9 --relax'" : "mj doctor --offline";
  if (json) console.log(JSON.stringify({status, error, warnings, next}));
  else {
    if (error) console.log("FAIL " + error);
    if (status === "OK") console.log("OK prompt");
    for (const w of warnings) console.log("WARN " + w);
    console.log("NEXT: " + next);
  }
  return error ? 1 : 0;
}

function doctor(offline: boolean) {
  let failed = false;
  function check(ok: boolean, label: string, next: string) {
    console.log((ok ? "OK " : "FAIL ") + label);
    if (!ok) { failed = true; console.log("NEXT: " + next); }
  }
  console.log("OK bun " + Bun.version);
  const python = Bun.which(py);
  check(!!python, py, "python3 --version");
  if (python) check(Bun.spawnSync([python, "-c", "from PIL import Image"], {stderr:"pipe"}).exitCode === 0,
    "Pillow", "'" + python.replaceAll("'", "'\\''") + "' -m pip install 'Pillow>=10.1'");
  check(!!Bun.which("ego-browser"), "ego-browser", "command -v ego-browser");
  if (!offline && Bun.which("ego-browser")) {
    const result = runPage({cmd:"status"}, false);
    const panel = result.rows[0];
    check(result.exitCode === 0 && panel?.status === "ok", "/imagine " + result.errText, "mj status");
    if (panel) {
      for (const key of ["Attachments", "Settings", "desktop_input_bar"])
        check(!!panel.selectors?.[key], key, "mj status");
      console.log("Speed: " + panel.speed);
      for (const w of panel.warnings ?? []) console.log("WARN " + w);
    }
  }
  if (!failed) console.log(offline ? "NEXT: mj doctor" : "NEXT: mj status");
  return failed ? 1 : 0;
}

export function parse(cmd: string | undefined, rest: string[]): Record<string, unknown> {
  switch (cmd) {
    case "doctor": {
      const offline = hasSwitch(rest, "--offline");
      if (rest.length) throw new Error("usage: doctor [--offline]");
      return {cmd, offline};
    }
    case "animate": {
      const [job, idx, ...args] = rest;
      const prompt = flag(args, "--prompt");
      const motion = flag(args, "--motion") ?? "low";
      const bs = flag(args, "--bs") ?? "1";
      const loop = hasSwitch(args, "--loop");
      const allowFast = hasSwitch(args, "--fast");
      const hd = hasSwitch(args, "--hd");
      if (!hd) hasSwitch(args, "--sd");
      if (!/^[\w-]+$/.test(job ?? "") || !/^[0-3]$/.test(idx ?? "") || args.length ||
          !/^(low|high)$/.test(motion) || !/^[124]$/.test(bs) || /--(?:hd|sd|motion|bs|loop|turbo|fast|relax)\b/i.test(prompt ?? ""))
        throw new Error("usage: animate JOB INDEX [--motion low|high] [--loop] [--hd|--sd] [--bs 1|2|4] [--prompt TEXT] [--fast]");
      if (hd && !allowFast) throw new Error("HD animation requires --fast");
      if (!loop) console.error("WARN no --loop: natural cinematic motion may not return to the first frame");
      return {cmd, action:cmd, job, index:Number(idx), allowFast, hd, motion, bs, loop, prompt};
    }
    case "check":
    case "status":
    case "close":
      return { cmd };
    case "feed": {
      const limit = Number(flag(rest, "--limit") ?? 20);
      const showLog = hasSwitch(rest, "--log");
      if (!(limit > 0)) throw new Error("usage: feed [--limit 20] [--log]");
      return { cmd, limit, showLog };
    }
    case "submit": {
      if (!rest.length || rest.length > MAX_PROMPTS) throw new Error(`give 1-${MAX_PROMPTS} prompts`);
      for (const p of rest) validatePrompt(p);
      return { cmd, prompts: rest };
    }
    case "vary":
    case "rerun":
    case "upscale": {
      const allowFast = hasSwitch(rest, "--fast");
      if (cmd === "rerun" && rest.length === 2) rest.push("standard");
      if (rest.length !== 3 || !/^[\w-]+$/.test(rest[0])) throw new Error("expected job, index and action");
      const [job, index, kind] = rest;
      if (!job || !/^[0-3]$/.test(index ?? "") || !KINDS[cmd].includes(kind ?? "")) {
        throw new Error(`usage: ${cmd} <job> <index 0-3> ${KINDS[cmd].join("|")} [--fast]`);
      }
      return { cmd, action: cmd, job, index: Number(index), kind, allowFast };
    }
    case "wait": {
      const timeoutS = Number(flag(rest, "--timeout") ?? 600);
      if (!rest.length || !(timeoutS > 0)) throw new Error("usage: wait <job> [...] [--timeout 600]");
      return { cmd, jobs: rest, timeoutS };
    }
    case "fetch": {
      const outDir = resolve(flag(rest, "--out") ?? DEFAULT_OUT);
      const size = flag(rest, "--size") ?? "full";
      if (!["full", "thumb", "small"].includes(size)) throw new Error("--size must be full | thumb | small");
      const idxSpec = flag(rest, "--idx") ?? "0,1,2,3";
      const parsedIdx = parseIndices(idxSpec);
      if (rest.length !== 1 || !/^[\w-]+$/.test(rest[0])) throw new Error("usage: fetch <job> [--out DIR] [--size full|thumb|small] [--idx 0-3|0-23|all]");
      return { cmd, job: rest[0], outDir, size, ...parsedIdx };
    }
    case "upload": {
      if (rest.length !== 1) throw new Error("usage: upload <file>");
      const path = resolve(rest[0]);
      if (!existsSync(path)) throw new Error(`no such file: ${path}`);
      const sha256 = new Bun.CryptoHasher("sha256").update(readFileSync(path)).digest("hex");
      return { cmd, path, sha256 };
    }
    case "moodboard": {
      const [subcmd, ...subrest] = rest;
      if (subcmd === "list") return { cmd, subcmd };
      if (subcmd === "info") {
        if (subrest.length !== 1) throw new Error("usage: moodboard info <id>");
        return { cmd, subcmd, id: subrest[0].replace(/^m/, "") };
      }
      if (subcmd === "create") {
        const [name, ...rawFiles] = subrest;
        if (!name) throw new Error('usage: moodboard create "<name>" [file1 file2 ...]');
        const files = rawFiles.map((f) => {
          const p = resolve(f);
          if (!existsSync(p)) throw new Error(`no such file: ${p}`);
          return p;
        });
        return { cmd, subcmd, name, files };
      }
      if (subcmd === "add") {
        const [id, ...rawFiles] = subrest;
        if (!id || !rawFiles.length) throw new Error("usage: moodboard add <id> <file1> [file2 ...]");
        const files = rawFiles.map((f) => {
          const p = resolve(f);
          if (!existsSync(p)) throw new Error(`no such file: ${p}`);
          return p;
        });
        return { cmd, subcmd, id: id.replace(/^m/, ""), files };
      }
      if (subcmd === "rename") {
        const [id, name] = subrest;
        if (!id || !name) throw new Error('usage: moodboard rename <id> "<name>"');
        return { cmd, subcmd, id: id.replace(/^m/, ""), name };
      }
      throw new Error("usage: moodboard list | info <id> | create <name> [files...] | add <id> <files...> | rename <id> <name>");
    }
    case "peek": {
      const outArg = flag(rest, "--out");
      const jobsJsonlArg = flag(rest, "--jobs-jsonl");
      const namesArg = flag(rest, "--names");
      const prefixArg = flag(rest, "--prefix");
      const jobsArg = flag(rest, "--jobs");
      const limit = Number(flag(rest, "--limit") ?? 24);
      const colsArg = flag(rest, "--cols");
      const perPageArg = flag(rest, "--per-page");
      const sidStart = flag(rest, "--sid") ?? "S01";
      const source = flag(rest, "--source") ?? "organize";
      const title = flag(rest, "--title") ?? null;
      const raw = hasSwitch(rest, "--raw");
      if (rest.length) {
        throw new Error(
          "usage: peek [--out DIR_OR_PNG] [--jobs-jsonl PATH] [--names a,b] [--prefix P] [--jobs id1,id2] [--limit 24] [--cols N] [--per-page N] [--sid S01] [--source organize|imagine] [--raw] [--title TEXT]",
        );
      }
      if (!["organize", "imagine"].includes(source)) throw new Error("--source must be organize | imagine");
      if (!(limit > 0)) throw new Error("--limit must be > 0");
      const cols = colsArg ? Number(colsArg) : null;
      const perPage = perPageArg ? Number(perPageArg) : null;
      if (cols !== null && !(cols > 0)) throw new Error("--cols must be > 0");
      if (perPage !== null && !(perPage > 0)) throw new Error("--per-page must be > 0");

      let peekJobs = peekJobsFromRecords([], () => true);
      if (jobsJsonlArg) {
        const jp = resolve(jobsJsonlArg);
        if (!existsSync(jp)) throw new Error(`jobs.jsonl not found: ${jp}`);
        const nameSet = namesArg ? new Set(namesArg.split(",").map((s) => s.trim()).filter(Boolean)) : null;
        peekJobs = peekJobsFromRecords(parseJobRows(readFileSync(jp, "utf8")),
          (name) => (!nameSet || nameSet.has(name)) && (!prefixArg || name.startsWith(prefixArg)));
        if (!peekJobs.jobs.length) throw new Error("no matching jobs found in jobs.jsonl");
      }
      const { jobs } = peekJobs;
      if (jobsArg) {
        for (const tok of jobsArg.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean)) {
          if (!jobs.includes(tok)) jobs.push(tok);
        }
      }

      const resolvedOut = resolve(outArg ?? join(DEFAULT_OUT, `peek-${new Date().toISOString().slice(0, 10)}`));
      const isFile = /\.(png|jpg|jpeg|webp)$/i.test(resolvedOut);
      return {
        cmd,
        outDir: isFile ? null : resolvedOut,
        outFile: isFile ? resolvedOut : null,
        ...peekJobs,
        limit,
        cols,
        perPage,
        sidStart,
        source,
        raw,
        title,
      };
    }
    case "explore": {
      const tab = flag(rest, "--tab") ?? "top_month";
      const limit = Number(flag(rest, "--limit") ?? 300);
      const outDir = resolve(flag(rest, "--out") ?? join(DEFAULT_OUT, `explore-${new Date().toISOString().slice(0, 10)}`));
      const thumbs = hasSwitch(rest, "--thumbs");
      if (rest.length || !(limit > 0)) throw new Error("usage: explore [--tab top_month|hot|styles_hot|styles_top] [--limit 300] [--out DIR] [--thumbs]");
      if (!EXPLORE_TABS.includes(tab)) throw new Error(`--tab must be one of ${EXPLORE_TABS.join(", ")}`);
      return { cmd, tab, limit, outDir, thumbs };
    }
    default:
      throw new Error("commands: lint | doctor | rerun | animate | status | check | submit | batch | feed | wait | fetch | peek | moodboard | upload | vary | upscale | explore | sheet | picks | verify | close");
  }
}

if (import.meta.main) {
  const [cmd, ...rest] = process.argv.slice(2);
  try {
    if (cmd === "lint") {
      const json = hasSwitch(rest, "--json");
      if (rest.length !== 1) throw new Error("usage: lint PROMPT [--json]");
      process.exit(lint(rest[0], json));
    }
    if (cmd === "doctor") process.exit(doctor(Boolean(parse(cmd, rest).offline)));
    if (cmd === "batch") {
      process.exit(runBatch(rest));
    }
    if (cmd === "sheet" || cmd === "picks" || cmd === "verify") {
      const proc = Bun.spawnSync([py, join(import.meta.dir, `${cmd}.py`), ...rest], {
        stdout: "inherit",
        stderr: "inherit",
      });
      process.exit(proc.exitCode ?? 1);
    }
    const req = parse(cmd, rest);
    const res = runPage(req, true);
    process.exit(res.exitCode);
  } catch (e) {
    console.error(`mj: ${(e as Error).message}`);
    process.exit(1);
  }
}
