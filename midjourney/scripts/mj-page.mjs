// Runs inside ego lite's Node runtime (`ego-browser nodejs`), never standalone.
// mj.ts validates CLI arguments and prepends `const REQ = {...};` before piping this script in.
const { createHash } = await import("node:crypto");
const { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } = await import("node:fs");
const { copyFile, rename } = await import("node:fs/promises");
const { tmpdir } = await import("node:os");
const { basename, dirname, extname, join } = await import("node:path");

const SPACE = (typeof REQ !== "undefined" && typeof REQ.space === "string" && REQ.space.trim()) || "midjourney";
const EXPLORE_SPACE = "midjourney-explore";
const IMAGINE = "https://www.midjourney.com/imagine";
const ORGANIZE = "https://www.midjourney.com/organize";
const MOODBOARDS = "https://www.midjourney.com/moodboards";
const CDN_ORIGIN = "https://cdn.midjourney.com/";
const PANEL_DEFAULTS = new Set(["raw", "hd", "sd", "stylize", "chaos", "weird", "ar", "version", "v"]);
const FLAG_NAMES = {
  s: "stylize",
  c: "chaos",
  w: "weird",
  p: "profile",
  v: "version",
  q: "quality",
};

const emit = (obj) => console.log(`__MJ__:${JSON.stringify(obj)}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const jitter = (lo, hi) => lo + Math.random() * (hi - lo);

async function evalJson(page, js) {
  const data = await page.evaluate(js);
  return typeof data === "string" ? JSON.parse(data) : data;
}

async function open(page, url) {
  try {
    await page.goto(url);
  } catch (e) {
    // Cloudflare interstitial prevents load event; polling document.title handles auto-clearance.
    if (!/timed out/i.test(String(e?.message))) throw e;
  }
}

async function pageWhere(task, want) {
  const tabs = await task.tabs();
  const hit = tabs.find((t) => t.label && want(t.url));
  if (hit) return task.page(hit.label);
  const blank = tabs.find((t) => t.label && /^(about:blank|chrome:\/\/newtab)/.test(t.url));
  return blank ? task.page(blank.label) : await task.newPage();
}

async function spaceIfExists(name) {
  const all = await listTaskSpaces();
  return all.find((s) => s.name === name && s.ownership !== "user") ? await taskSpace(name) : null;
}

async function pressInPage(page, selector, key) {
  const code = key === "Enter" ? 13 : 27;
  const sent = await evalJson(
    page,
    `(()=>{const el=document.querySelector(${JSON.stringify(selector)});if(!el)return JSON.stringify(false);el.focus&&el.focus();for(const type of ['keydown','keypress','keyup'])el.dispatchEvent(new KeyboardEvent(type,{key:${JSON.stringify(key)},code:${JSON.stringify(key)},keyCode:${code},which:${code},bubbles:true,cancelable:true}));return JSON.stringify(true)})()`,
  );
  if (!sent) throw new Error(`${selector} not found for ${key}`);
}

async function pageStatus(page) {
  return evalJson(
    page,
    `JSON.stringify(/^Just a moment/.test(document.title)?'cloudflare':document.getElementById('desktop_input_bar')?'ok':/log in|sign in/i.test(document.body?document.body.innerText.slice(0,3000):'')?'login':'other')`,
  );
}

const HOOKED = ["/api/submit-jobs", "/api/storage-upload-file"];
async function hookFetch(page) {
  await evalJson(
    page,
    `(()=>{if(window.__mjhook)return JSON.stringify(1);window.__mjhook=1;window.__mjlog=[];const want=${JSON.stringify(HOOKED)};const f=window.fetch;window.fetch=async function(...a){const r=await f.apply(this,a);try{const u=String(a[0]&&a[0].url||a[0]);if(want.some(w=>u.includes(w)))r.clone().text().then(b=>window.__mjlog.push({url:u,status:r.status,t:Date.now(),body:b}));}catch(e){}return r};return JSON.stringify(1)})()`,
  );
}

async function imaginePage() {
  const task = await taskSpace(SPACE);
  const page = await pageWhere(task, (u) => u.startsWith("https://www.midjourney.com/imagine"));
  if (!String(await page.url()).startsWith(IMAGINE)) await open(page, IMAGINE);
  let s = await pageStatus(page);
  for (let k = 0; k < 8 && s !== "ok"; k++) {
    await sleep(5000);
    s = await pageStatus(page);
  }
  if (s === "cloudflare") throw new Error("Cloudflare check on /imagine did not clear: hand off to the user to pass it in ego lite");
  if (s !== "ok") throw new Error(`/imagine is not usable (${s}): ask the user to check the ego lite window`);
  await hookFetch(page);
  return page;
}

const logMark = (page) => evalJson(page, `JSON.stringify((window.__mjlog||[]).length)`);

async function captured(page, part, mark, timeoutMs = 18000) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    const hit = await evalJson(
      page,
      `JSON.stringify((window.__mjlog||[]).slice(${mark}).filter(e=>e.url.includes(${JSON.stringify(part)})).pop()||null)`,
    );
    if (hit) {
      let body = hit.body;
      try {
        body = JSON.parse(hit.body);
      } catch {}
      return { status: hit.status, body };
    }
    await sleep(1200);
  }
  return null;
}

const paramNames = (s) => [...String(s || "").matchAll(/(?:^|\s)--([a-z]+)/gi)].map((m) => FLAG_NAMES[m[1].toLowerCase()] ?? m[1].toLowerCase());
const textOf = (s) => String(s || "").replace(/https?:\/\/\S+/g, "").split(" --")[0].replace(/\s+/g, " ").trim();

function extractSrefCodes(promptStr) {
  const m = String(promptStr || "").match(/(?:^|\s)--sref\s+((?:(?!\s--).)+)/i);
  if (!m) return [];
  return m[1]
    .trim()
    .split(/\s+/)
    .filter((tok) => /^\d+$/.test(tok) || /^https?:\/\//.test(tok));
}

async function composerSpeed() {
  const pill = document.querySelector('button[aria-label^="Settings"]');
  for (const text of [pill?.ariaLabel ?? pill?.getAttribute("aria-label"), pill?.innerText]) {
    const speed = text?.match(/\b(Relax|Fast|Turbo)\b/i);
    if (speed) return speed[1].toLowerCase();
  }
  const button = pill ?? document.getElementById("desktop_input_bar")?.parentElement.querySelector("button:last-of-type");
  if (!button) return "unknown";
  button.click();
  await new Promise(r => setTimeout(r, 900));
  const active = [...document.querySelectorAll("button")].find(b =>
    /^(Relax|Fast|Turbo)$/i.test(b.innerText.trim()) && (b.matches('[aria-pressed="true"]') || /\btext-splash\b/.test(b.className)));
  button.click();
  return active?.innerText.trim().toLowerCase() ?? "unknown";
}

function composerSettings() {
  const errors = [];
  function read(key) {
    try { return JSON.parse(localStorage.getItem(key)) ?? {}; }
    catch { errors.push("Unreadable " + key); return {}; }
  }
  const old = read("settings_v30");
  const current = read("settings_v31");
  const s = {...old, ...current};
  const version = s.version ?? "8.2";
  const v = current.versions?.[version] ?? old.versions?.[version] ?? {};
  const u = s.universal ?? {};
  const pinnedFlags = current.projectDefaults?.scratchpad?.pinnedFlags ?? old.projectDefaults?.scratchpad?.pinnedFlags ?? [];
  return {
    version, pinnedFlags, videoSettings:s.videoSettings, promptPreviewHidden:s.promptPreviewHidden,
    hd:!!v.hd, raw:!!v.styleRaw, draft:!!v.draft, stylize:v.stylize ?? 100,
    weird:v.weird ?? 0, chaos:u.chaos ?? 0, ar:u.ar ? u.ar.w + ":" + u.ar.h : "1:1",
    personalizations:s.activatedPersonalizations_v2 ?? [], style_codes:s.activatedStyleCodes ?? [],
    selectors:{
      Attachments:!!document.querySelector('button[aria-label="Attachments"],button[aria-label="Add images"]'),
      Settings:!!document.querySelector('button[aria-label^="Settings"]'),
      desktop_input_bar:!!document.getElementById("desktop_input_bar"),
    }, errors,
  };
}

async function accountSpeed(page) {
  return evalJson(page, "(async()=>JSON.stringify(await (" + composerSpeed + ")()))()");
}

async function readPanelSettings(page) {
  const raw = await evalJson(page, "JSON.stringify((" + composerSettings + ")())");
  const speed = await accountSpeed(page);
  const warnings = [...raw.errors];
  if (speed === "unknown") warnings.push("Cannot confirm account speed");
  for (const flag of raw.pinnedFlags) warnings.push("Pinned default may alter prompts: " + (flag.source ?? flag));
  if (raw.ar !== "1:1") warnings.push("panel ar=" + raw.ar);
  if (raw.chaos && raw.chaos !== 0) warnings.push(`panel chaos=${raw.chaos} (pass --c 0 explicitly)`);
  if (raw.stylize && raw.stylize !== 100) warnings.push(`panel stylize=${raw.stylize} (pass --s explicitly)`);
  if (raw.hd) warnings.push("panel hd=true (pass --sd for fast exploration)");
  if (raw.raw) warnings.push("panel raw=true (cannot be turned off per-prompt)");
  if (Array.isArray(raw.personalizations) && raw.personalizations.length > 0) {
    warnings.push(`panel personalizations active: ${JSON.stringify(raw.personalizations)}`);
  }
  return { ...raw, speed, warnings };
}

async function check() {
  const page = await imaginePage();
  const panel = await readPanelSettings(page);
  emit({ status: "ok", url: await page.url(), ...panel });
}

function parseSubmitResult(prompt, detail, strictNoProfile = false) {
  if (!detail) {
    return {
      halt: true,
      row: { prompt, status: "unknown", reason: "no submit-jobs response seen within 18 s; check feed before resending" },
    };
  }
  const body = detail.body ?? {};
  const success = Array.isArray(body.success) ? body.success : [];
  const failure = body.failure;
  const failures = Array.isArray(failure) ? failure
    : failure && (typeof failure !== "object" || Object.keys(failure).length) ? [failure] : [];
  const sentFlags = new Set(paramNames(prompt));
  const explicitProfile = /(?:^|\s)--(?:p|profile)(?=\s|=|$)/i.test(prompt);
  const subJobs = success.map((ok) => {
    ok ??= {};
    const echoedFlags = paramNames(ok.prompt);
    const added = [...new Set(echoedFlags.filter((n) => n !== "profile" && !sentFlags.has(n)))];
    const personalization = Array.isArray(ok.personalization_codes)
      ? ok.personalization_codes.flatMap((c) => c?.code ? [c.code] : [])
      : [];
    return {
      extras: added.filter((n) => !PANEL_DEFAULTS.has(n)),
      panel_defaults: added.filter((n) => PANEL_DEFAULTS.has(n)),
      unexpected_profile: !explicitProfile && personalization.length > 0,
      job_id: ok.job_id,
      job_type: ok.job_type ?? null,
      batch_size: ok.meta?.batch_size ?? null,
      mode: ok.flags?.mode,
      softban: !!ok.softban,
      echoed: ok.prompt,
      echo_matches: textOf(ok.prompt) === textOf(prompt),
      personalization,
      sref_codes: extractSrefCodes(ok.prompt),
      size: `${ok.meta?.width}x${ok.meta?.height}`,
      web_url: ok.job_id ? `https://www.midjourney.com/jobs/${ok.job_id}?index=0` : undefined,
    };
  });
  const primary = subJobs[0];
  const failed = detail.status !== 200 || !primary;
  const halt = failed || failures.length > 0 || subJobs.some((job) =>
    !job.job_id || job.softban || job.extras.length > 0 || (strictNoProfile && job.unexpected_profile),
  );
  return {
    halt,
    row: {
      prompt,
      status: failed ? "failed" : primary.extras.length ? "submitted_with_extras" : "submitted",
      ...primary,
      sub_jobs: subJobs,
      ...(failed ? { http: detail.status, failure: body.failure ?? body } : {}),
      ...(failures.length ? { failures } : {}),
    },
  };
}

async function submit(prompts, strictNoProfile) {
  const page = await imaginePage();
  for (const [i, prompt] of prompts.entries()) {
    if (i > 0) await sleep(jitter(10000, 14000));
    await page.fill("#desktop_input_bar", prompt, { clearFirst: true });
    const held = await evalJson(page, `JSON.stringify(document.getElementById('desktop_input_bar').value)`);
    if (held !== prompt) {
      emit({ prompt, status: "skipped", reason: "prompt box did not hold the exact text" });
      process.exitCode = 1;
      break;
    }
    const mark = await logMark(page);
    let result;
    try {
      await pressInPage(page, "#desktop_input_bar", "Enter");
      result = parseSubmitResult(prompt, await captured(page, "/api/submit-jobs", mark), strictNoProfile);
    } catch (e) {
      result = { halt: true, row: { prompt, status: "unknown", reason: `could not confirm submission: ${e?.message ?? e}` } };
    }
    emit(result.row);
    if (result.halt) {
      process.exitCode = 1;
      break;
    }
  }
}

async function readFeedJobs(page, limit = 30) {
  return evalJson(
    page,
    `(()=>{
      const seen = new Map();
      const pushJob = (j) => {
        if (!j || !j.id || seen.has(j.id)) return;
        const p = j.prompt || {};
        const srefList = Array.isArray(p.styleRef) ? p.styleRef.map(s => String(s && s.content || '')).filter(Boolean) : [];
        seen.set(j.id, {
          id: j.id,
          progressStatus: j.progressStatus ?? null,
          job_type: j.job_type ?? null,
          event_type: j.event_type ?? null,
          width: j.width ?? null,
          height: j.height ?? null,
          batch_size: Array.isArray(j.items) ? j.items.length : (j.meta && j.meta.batch_size) || null,
          enqueue_time: j.enqueue_time ?? null,
          version: p.version ?? null,
          hd: !!p.hd,
          raw: !!p.styleRaw,
          draft: !!p.draft,
          stylize: p.stylize ?? null,
          chaos: p.chaos ?? null,
          sref_codes: srefList,
          personalization: (j.personalization_codes || []).map(c => c.code),
          text: (p.decodedPrompt || []).map(c => c.content).join(' '),
          web_url: 'https://www.midjourney.com/jobs/' + j.id + '?index=0',
        });
      };
      for (const el of document.querySelectorAll('a[href^="/jobs/"], img[src*="cdn.midjourney.com"]')) {
        const fk = Object.keys(el).find(k => k.startsWith('__reactFiber'));
        if (!fk) continue;
        let f = el[fk];
        while (f) {
          const mp = f.memoizedProps;
          if (mp && mp.job && mp.job.id) pushJob(mp.job);
          if (mp && Array.isArray(mp.jobs)) {
            for (const item of mp.jobs) pushJob(item);
          }
          f = f.return;
        }
        if (seen.size >= ${limit * 2}) break;
      }
      return JSON.stringify([...seen.values()].slice(0, ${limit}));
    })()`,
  );
}

async function feed({ limit, showLog }) {
  const page = await imaginePage();
  if (showLog) {
    const entries = await evalJson(
      page,
      `JSON.stringify((window.__mjlog||[]).slice(-${limit}).map(e=>({url:e.url,status:e.status,t:e.t,body:(()=>{try{return JSON.parse(e.body)}catch{return String(e.body).slice(0,400)}})()})))`,
    );
    for (const row of entries) emit(row);
    return;
  }
  const rows = await readFeedJobs(page, limit);
  for (const row of rows) emit(row);
}

const ACTIONS = {
  vary: { group: "Variations", labels: { subtle: "Subtle", strong: "Strong" } },
  upscale: { group: "Upscalers", labels: { subtle: "Subtle", creative: "Creative" } },
};

async function clickAction({job, index, action, kind, motion, bs, hd, loop, prompt}, spec) {
  const delay = () => new Promise(r => setTimeout(r, 500));
  const path = "/jobs/" + job;
  const link = 'a[href="' + path + '?index=' + index + '"]';
  const scroll = document.getElementById("pageScroll");
  for (let i = 0; scroll && i < 40 && !document.querySelector(link); i++) {
    scroll.scrollTop += 600;
    await delay();
  }
  const tile = document.querySelector(link);
  if (!tile) return "job not found in feed";
  tile.click();
  const aria = action === "vary" ? "Vary " + kind :
    action === "rerun" ? (kind === "thinking" ? "Rerun (Thinking)" : "Rerun") :
    kind === "4k" ? "Upscale (4K)" : null;
  for (let i = 0; i < 20; i++) {
    await delay();
    if (location.pathname !== path || Number(new URLSearchParams(location.search).get("index")) !== index) continue;
    let button = aria && document.querySelector('button[aria-label="' + aria + '"]');
    if (!button && spec?.labels[kind]) {
      const group = document.querySelector('a[href*="' + spec.group + '"]')?.parentElement.nextElementSibling;
      button = [...group?.querySelectorAll("button") ?? []].find(b => b.innerText.trim().startsWith(spec.labels[kind]));
    }
    if (action === "animate") {
      // Only submit from a configurable video form; never guess the defaults of a one-click preset.
      const animate = [...document.querySelectorAll("button")].find(b => b.innerText.trim() === "Animate");
      if (!animate) continue;
      animate.click();
      await delay();
      const input = document.querySelector('[role="dialog"] textarea, form textarea[placeholder*="motion" i]');
      const form = input?.closest('form,[role="dialog"]');
      button = form?.querySelector('button[type="submit"]');
      if (!button || !(input instanceof HTMLTextAreaElement)) return "check feed and video form manually before retrying";
      const text = [prompt, "--motion", motion, "--bs", bs, hd ? "--hd" : "--sd", loop ? "--loop" : ""].filter(Boolean).join(" ");
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(input, text);
      input.dispatchEvent(new Event("input", {bubbles:true}));
      await delay();
      if (input.value !== text) return "video options not retained";
    }
    if (button && !button.disabled) { button.click(); return "clicked"; }
    if (action === "animate") return "video submission disabled";
  }
  return "job action unavailable";
}

async function jobAction(request) {
  const {action, job, index, kind, allowFast, hd} = request;
  const page = await imaginePage();
  await sleep(jitter(10000, 14000));
  const speed = await accountSpeed(page);
  if ((hd && speed !== "fast") || (speed !== "relax" && !(allowFast && speed === "fast"))) {
    throw new Error("Account speed: " + speed + ". Use Relax or authorize Fast with --fast; HD video needs Fast.");
  }
  const started = await logMark(page);
  const clicked = await evalJson(page, "(async()=>JSON.stringify(await (" + clickAction + ")(" +
    JSON.stringify(request) + "," + JSON.stringify(ACTIONS[action] ?? null) + ")))()");
  const detail = clicked === "clicked" ? await captured(page, "/api/submit-jobs", started) : null;
  await evalJson(
    page,
    `(async()=>{if(location.pathname.startsWith('/jobs/')){history.back();await new Promise(r=>setTimeout(r,1500))}const sc=document.getElementById('pageScroll');if(sc)sc.scrollTop=0;return JSON.stringify(1)})()`,
  );
  if (clicked !== "clicked") throw new Error(`${action} ${kind}: ${clicked}`);
  if (!detail) {
    emit({ action, kind, parent: job, index, status: "unknown", reason: "no submit-jobs request seen within 18 s; check feed before clicking again" });
    process.exitCode = 1;
    return;
  }
  const ok = detail.body?.success?.[0];
  if (detail.status !== 200 || !ok) {
    emit({ action, kind, parent: job, index, status: "failed", http: detail.status, failure: detail.body?.failure ?? detail.body });
    process.exitCode = 1;
    return;
  }
  emit({
    action,
    kind,
    parent: job,
    index,
    status: "submitted",
    job_id: ok.job_id,
    event: ok.event_type,
    mode: ok.flags?.mode,
    softban: !!ok.softban,
    images: ok.meta?.batch_size,
    size: `${ok.meta?.width}x${ok.meta?.height}`,
    web_url: `https://www.midjourney.com/jobs/${ok.job_id}?index=0`,
  });
}

async function cdnPage(task, seedPath) {
  const page = await pageWhere(task, (u) => u.startsWith(CDN_ORIGIN));
  if (!String(await page.url()).startsWith(CDN_ORIGIN)) {
    // Warm CDN origin with a small 384px webp instead of a multi-MB PNG.
    await open(page, `${CDN_ORIGIN}${seedPath.replace(/^\//, "")}`);
    await sleep(2000);
  }
  return page;
}

// A challenge on the image host answers fetch() with 403; only a page load can clear it.
async function cdnReload(page, seedPath) {
  await open(page, `${CDN_ORIGIN}${seedPath.replace(/^\//, "")}`);
  await sleep(2000);
  for (let k = 0; k < 8; k++) {
    if (await evalJson(page, `JSON.stringify(!/^Just a moment/.test(document.title))`)) return;
    await sleep(5000);
  }
}

const STAGING_FILE = join(tmpdir(), `mj-fetch-staging-${process.pid}.part`);

async function cdnSave(page, path, target) {
  if (existsSync(target)) return { status: "exists" };
  const r = await page.fetch(path, { cache: "no-store", saveAs: STAGING_FILE, timeout: 180_000 });
  if (r.status !== 200) return { status: r.status };
  if (existsSync(target)) return { status: "exists" };
  try {
    await rename(STAGING_FILE, target);
  } catch {
    await copyFile(STAGING_FILE, target);
  }
  return { status: 200, type: r.headers?.["content-type"] };
}

async function probe(page, path) {
  return evalJson(
    page,
    `(async()=>{const r=await fetch(${JSON.stringify(path)}+(${JSON.stringify(path)}.includes('?')?'&w=':'?w=')+Date.now(),{cache:'no-store'});r.body&&r.body.cancel();return JSON.stringify(r.status)})()`,
  );
}

async function wait({ jobs, timeoutS }) {
  const task = await taskSpace(SPACE);
  const page = await imaginePage();
  const start = Date.now();
  const end = start + timeoutS * 1000;
  const pending = new Set(jobs);
  let lastCdnPoll = 0;
  let cdn = null;

  while (pending.size) {
    // Primary zero-network-cost completion check via /imagine live React fiber.
    const feedRows = await readFeedJobs(page, 60);
    const byId = new Map(feedRows.map((r) => [r.id, r]));
    for (const job of [...pending]) {
      const hit = byId.get(job);
      if (!hit) continue;
      const st = String(hit.progressStatus || "").toLowerCase();
      if (st === "completed") {
        pending.delete(job);
        await sleep(1200);
        emit({
          job,
          status: "done",
          source: "feed",
          batch_size: hit.batch_size,
          size: hit.width && hit.height ? `${hit.width}x${hit.height}` : null,
          job_type: hit.job_type,
          sref_codes: hit.sref_codes,
          web_url: hit.web_url,
        });
      } else if (/fail|error|cancel|moderat/.test(st)) {
        pending.delete(job);
        emit({ job, status: "failed", progressStatus: hit.progressStatus, web_url: hit.web_url });
        process.exitCode = 1;
      }
    }
    if (!pending.size) break;

    // Fallback to gentle 30s CDN probes for jobs not found in feed after 45s, and after 90s for jobs the feed still
    // shows unfinished: a feed that stopped receiving live updates keeps finished jobs at "submitted" forever.
    const now = Date.now();
    if (now - start > 45_000 && now - lastCdnPoll >= 30_000) {
      const missingInFeed = [...pending].filter((j) => !byId.has(j) || now - start > 90_000);
      if (missingInFeed.length) {
        if (!cdn) cdn = await cdnPage(task, `${missingInFeed[0]}/0_0_384_N.webp?method=shortest`);
        for (const job of missingInFeed) {
          const s = await probe(cdn, `/${job}/0_0_640_N.webp?method=shortest`);
          if (s === 200) {
            pending.delete(job);
            emit({ job, status: "done", source: "cdn", web_url: `https://www.midjourney.com/jobs/${job}?index=0` });
          } else if (s === 403) {
            throw new Error("CDN answered 403 (Cloudflare): stop and retry in 10 minutes, or hand off to the user to open one cdn image in ego lite");
          }
          await sleep(jitter(400, 700));
        }
        lastCdnPoll = Date.now();
      }
    }

    if (!pending.size) break;
    if (Date.now() > end) {
      for (const job of pending) emit({ job, status: "timeout" });
      process.exitCode = 1;
      return;
    }
    await sleep(4000);
  }
}

async function fetchJob({ job, outDir, idx, size, all, padded }) {
  mkdirSync(outDir, { recursive: true });
  const task = await taskSpace(SPACE);

  let indices = idx;
  if (all) {
    const page = await imaginePage();
    const feedRows = await readFeedJobs(page, 60);
    const hit = feedRows.find((r) => r.id === job);
    const n = hit?.batch_size || (hit?.draft ? 24 : 4);
    indices = Array.from({ length: n }, (_, k) => k);
  }

  const firstIdx = indices[0] ?? 0;
  const seedPath =
    size === "small"
      ? `${job}/0_${firstIdx}_384_N.webp?method=shortest`
      : size === "thumb"
        ? `${job}/0_${firstIdx}_640_N.webp?method=shortest`
        : `${job}/0_${firstIdx}_384_N.webp?method=shortest`;
  const page = await cdnPage(task, seedPath);
  let reloaded = false;
  const save = async (path, target) => {
    const got = await cdnSave(page, path, target);
    if (got.status !== 403 || reloaded) return got;
    reloaded = true;
    console.error("mj: image host refused a download; reloading its page and retrying once");
    await cdnReload(page, seedPath);
    return cdnSave(page, path, target);
  };

  // A partial retry MUST retain the naming and pacing of the original selection.
  const largeSelection = padded ?? (indices.length > 4);
  for (const i of indices) {
    const pad = largeSelection ? String(i).padStart(2, "0") : String(i);
    if (size === "small" || size === "thumb") {
      const px = size === "small" ? 384 : 640;
      const target = join(outDir, `${job.slice(0, 8)}_${pad}_${px}.webp`);
      if (existsSync(target)) {
        emit({ index: i, status: "exists", file: target, size });
        continue;
      }
      const got = await save(`/${job}/0_${i}_${px}_N.webp?method=shortest&v=${Date.now()}`, target);
      if (got.status === 403) throw new Error(`index ${i}: CDN answered 403 (Cloudflare); stopped the batch`);
      if (got.status !== 200) {
        emit({ index: i, status: "failed", http: got.status, size });
        continue;
      }
      emit({ index: i, status: "saved", file: target, bytes: statSync(target).size, size });
      await sleep(largeSelection ? jitter(900, 1500) : jitter(350, 650));
      continue;
    }

    const file = join(outDir, `${job.slice(0, 8)}_${pad}.png`);
    const webp = file.replace(/\.png$/, ".webp");
    if (existsSync(file) || existsSync(webp)) {
      emit({ index: i, status: "exists", file: existsSync(file) ? file : webp, size: "full" });
      continue;
    }
    let got = await save(`/${job}/0_${i}.png?v=${Date.now()}`, file);
    let target = file;
    if (got.status === 404) {
      got = await save(`/${job}/0_${i}.webp?v=${Date.now()}`, webp);
      target = webp;
    }
    if (got.status === 403) throw new Error(`index ${i}: CDN answered 403 (Cloudflare); stopped the batch`);
    if (got.status !== 200) {
      emit({ index: i, status: "failed", http: got.status, size: "full" });
      continue;
    }
    if (target === file && got.type?.includes("webp")) {
      await rename(file, webp);
      target = webp;
    }
    emit({ index: i, status: "saved", file: target, bytes: statSync(target).size, size: "full" });
    await sleep(largeSelection ? jitter(2500, 4500) : jitter(900, 1500));
    await sleep(jitter(400, 700));
  }
}

async function upload({ path, sha256 }) {
  const page = await imaginePage();
  const hasInput = () => evalJson(page, `JSON.stringify(!!document.querySelector('input[type=file]'))`);
  if (!(await hasInput())) {
    const clicked = await evalJson(
      page,
      `(()=>{const b=document.querySelector('button[aria-label="Attachments"],button[aria-label="Add images"]');if(!b)return JSON.stringify(false);b.click();return JSON.stringify(true)})()`,
    );
    if (!clicked) throw new Error("Add images button not found");
    await sleep(2000);
    if (!(await hasInput())) throw new Error("no file input after opening Add images");
  }
  const started = await logMark(page);
  await page.setInputFiles("input[type=file] >> nth=0", [path]);
  const detail = await captured(page, "/api/storage-upload-file", started, 30000);
  if (!detail || detail.status !== 200) throw new Error("Upload not confirmed; inspect the composer and detach any new tile before submitting");
  const hash = basename(String(detail.body?.bucketPathname ?? "")).replace(/\.\w+$/, "");
  await sleep(1500);
  async function detach(hash) {
    const pause = () => new Promise(r => setTimeout(r, 400));
    const empty = () => [...document.querySelectorAll("div")].some(d =>
      d.getClientRects().length && d.innerText.trim() === "Select images below");
    for (let k = 0; k < 15; k++) {
      const tiles = [...document.images].filter(i => hash && i.src.includes(hash) && i.getClientRects().length);
      const remove = tiles.map(i => i.parentElement.querySelector(
        'button[aria-label^="Remove attachment" i],button[aria-label="Detach" i]')).find(Boolean);
      if (remove) {
        remove.click();
        for (let j = 0; j < 12; j++) {
          await pause();
          if (!remove.isConnected && tiles.every(t => !t.isConnected || !t.getClientRects().length)) return "detached";
        }
        break;
      }
      if (empty()) return "already";
      if (tiles.length === 1 && tiles[0].closest('[aria-selected="true"],[aria-pressed="true"]')) {
        tiles[0].parentElement.click();
        for (let j = 0; j < 12; j++) {
          await pause();
          if (empty()) return "detached";
        }
        break;
      }
      await pause();
    }
    return "unconfirmed";
  }
  const detached = await evalJson(page, "(async()=>JSON.stringify(await (" + detach + ")(" + JSON.stringify(hash) + ")))()");
  await pressInPage(page, "body", "Escape");
  emit({ file: path, sha256, url: detail.body?.shortUrl, bucket: detail.body?.bucketPathname, attach_slot: detached });
  if (detached === "unconfirmed") throw new Error("Check the composer and remove the uploaded tile before submitting");
}


async function waitPageReady(page, checkJs, tries = 10) {
  for (let k = 0; k < tries; k++) {
    const ok = await evalJson(page, `JSON.stringify(!/^Just a moment/.test(document.title) && Boolean(${checkJs}))`);
    if (ok) return true;
    await sleep(3000);
  }
  return false;
}

async function moodboard({ subcmd, id, name, files }) {
  const task = await taskSpace(SPACE);
  const page = await task.newPage();
  try {
    if (subcmd === "list") {
      await open(page, MOODBOARDS);
      const ok = await waitPageReady(page, `document.querySelectorAll('a[href^="/moodboards/"]').length > 0 || /New moodboard/i.test(document.body?.innerText||'')`);
      if (!ok) throw new Error("Moodboards page did not load (check Cloudflare or login)");
      await sleep(1500);
      const boards = await evalJson(
        page,
        `JSON.stringify([...document.querySelectorAll('a[href^="/moodboards/"]')].map(a=>{const m=(a.getAttribute('href')||'').match(/\\/moodboards\\/(\\d+)/);if(!m)return null;const raw=(a.innerText||'').trim().replace(/\\s+/g,' ');const clean=raw.replace(/\\s*(Selected\\s*Select|Select|Selected)$/i,'').trim();return {id:m[1],name:clean,flag:'--p m'+m[1],url:'https://www.midjourney.com/moodboards/'+m[1]};}).filter(Boolean))`,
      );
      for (const b of boards) emit(b);
      return;
    }

    if (subcmd === "info") {
      await open(page, `${MOODBOARDS}/${id}`);
      const ok = await waitPageReady(page, `document.querySelector('input[type=file]')`);
      if (!ok) throw new Error(`Moodboard ${id} did not load`);
      await sleep(1500);
      const detail = await evalJson(
        page,
        `(()=>{const titleIn=[...document.querySelectorAll('input[type=text]')].find(i=>!/search/i.test(i.placeholder||''));const imgs=[...document.querySelectorAll('img')].map(i=>i.src).filter(s=>s.includes('cdn.midjourney.com/'));return JSON.stringify({id:${JSON.stringify(id)},name:titleIn?titleIn.value:document.title,flag:'--p m'+${JSON.stringify(id)},url:location.href,image_count:imgs.length,images:imgs});})()`,
      );
      emit(detail);
      return;
    }

    if (subcmd === "create") {
      await open(page, MOODBOARDS);
      const ok = await waitPageReady(page, `/New moodboard/i.test(document.body?.innerText||'')`);
      if (!ok) throw new Error("Moodboards page did not load");
      await sleep(1000);
      const clicked = await evalJson(
        page,
        `(()=>{const b=[...document.querySelectorAll('button')].find(x=>/new moodboard/i.test((x.innerText||'').trim()));if(!b)return JSON.stringify(false);b.click();return JSON.stringify(true)})()`,
      );
      if (!clicked) throw new Error("New moodboard button not found");

      let newId = null;
      for (let k = 0; k < 20; k++) {
        const u = String(await page.url());
        const m = u.match(/\/moodboards\/(\d+)/);
        if (m) {
          newId = m[1];
          break;
        }
        await sleep(800);
      }
      if (!newId) throw new Error("Timed out waiting for new moodboard URL");
      await waitPageReady(page, `document.querySelector('input[type=file]')`, 8);
      await sleep(1200);

      if (name) {
        await waitPageReady(page, `document.querySelector('input.text-3xl')`, 8);
        await page.fill("input.text-3xl", name, { clearFirst: true });
        await page.press("input.text-3xl", "Enter");
        await sleep(1500);
      }

      let imgCount = 0;
      if (files && files.length) {
        const fileSel = 'input[type="file"][multiple]';
        const hasMulti = await evalJson(page, `JSON.stringify(!!document.querySelector(${JSON.stringify(fileSel)}))`);
        await page.setInputFiles(hasMulti ? fileSel : "input[type=file] >> nth=0", files);
        for (let k = 0; k < 60; k++) {
          imgCount = await evalJson(
            page,
            `JSON.stringify([...document.querySelectorAll('img')].filter(i=>i.src&&i.src.includes('cdn.midjourney.com/u/')).length)`,
          );
          if (imgCount >= files.length) break;
          await sleep(1500);
        }
        await sleep(1500);
      }

      const finalName = await evalJson(
        page,
        `(()=>{const inp=document.querySelector('input.text-3xl');return JSON.stringify(inp?inp.value:document.title)})()`,
      );
      emit({
        status: "created",
        id: newId,
        name: finalName,
        flag: `--p m${newId}`,
        url: `https://www.midjourney.com/moodboards/${newId}`,
        image_count: imgCount,
        uploaded: files ? files.length : 0,
      });
      return;
    }

    if (subcmd === "rename") {
      await open(page, `${MOODBOARDS}/${id}`);
      const ok = await waitPageReady(page, `document.querySelector('input.text-3xl')`);
      if (!ok) throw new Error(`Moodboard ${id} title input did not load`);
      await sleep(1000);
      await page.fill("input.text-3xl", name, { clearFirst: true });
      await page.press("input.text-3xl", "Enter");
      await sleep(2000);
      const finalName = await evalJson(page, `JSON.stringify(document.querySelector('input.text-3xl')?.value || '')`);
      emit({ status: "renamed", id, name: finalName, flag: `--p m${id}`, url: `${MOODBOARDS}/${id}` });
      return;
    }

    if (subcmd === "add") {
      await open(page, `${MOODBOARDS}/${id}`);
      const ok = await waitPageReady(page, `document.querySelector('input[type=file]')`);
      if (!ok) throw new Error(`Moodboard ${id} did not load`);
      await sleep(1200);
      const before = await evalJson(
        page,
        `JSON.stringify([...document.querySelectorAll('img')].filter(i=>i.src&&i.src.includes('cdn.midjourney.com/')).length)`,
      );
      const fileSel = 'input[type="file"][multiple]';
      const hasMulti = await evalJson(page, `JSON.stringify(!!document.querySelector(${JSON.stringify(fileSel)}))`);
      await page.setInputFiles(hasMulti ? fileSel : "input[type=file] >> nth=0", files);
      let after = before;
      for (let k = 0; k < 60; k++) {
        after = await evalJson(
          page,
          `JSON.stringify([...document.querySelectorAll('img')].filter(i=>i.src&&i.src.includes('cdn.midjourney.com/')).length)`,
        );
        if (after >= before + files.length) break;
        await sleep(1500);
      }
      await sleep(1500);
      emit({ status: "added", id, flag: `--p m${id}`, before, after, uploaded: files.length });
      return;
    }

    throw new Error(`unknown moodboard subcommand: ${subcmd}`);
  } finally {
    await page.close().catch(() => {});
  }
}

const FIND_JOBS = `(()=>{for(const a of document.querySelectorAll('a[href^="/jobs/"]')){let f=a[Object.keys(a).find(k=>k.startsWith('__reactFiber'))];while(f&&!(f.memoizedProps&&Array.isArray(f.memoizedProps.jobs)))f=f.return;if(f)return f.memoizedProps.jobs}return null})()`;
const loadedJobs = (page) => evalJson(page, `(()=>{const j=${FIND_JOBS};return JSON.stringify(j?j.length:-1)})()`);
const rowsJs = (from, to) =>
  `(()=>{const jobs=${FIND_JOBS};if(!jobs)return JSON.stringify(null);const skip=new Set(['speed','visibility']);return JSON.stringify(jobs.slice(${from},${to}).map((j,i)=>{const p=j.prompt||{};const pub=(j.items||[]).findIndex(it=>it&&!it.filtered);const row={rank:${from + 1}+i,id:j.id,type:j.type,job_type:j.job_type,event_type:j.event_type,width:j.width,height:j.height,enqueue_time:j.enqueue_time,parent_id:j.parent_id,pub_index:pub<0?null:pub,text:(p.decodedPrompt||[]).map(c=>c.content).join(' :: ')};for(const [k,v] of Object.entries(p))if(!skip.has(k))row[k]=v;return row}))})()`;

async function explore({ tab, limit, outDir, thumbs }) {
  const file = join(outDir, `${tab}_${limit}.json`);
  if (existsSync(file)) throw new Error(`${file} exists; pass another --out`);
  const task = await taskSpace(EXPLORE_SPACE);
  try {
    const page = task.page("p1");
    await open(page, `https://www.midjourney.com/explore?tab=${tab}`);
    let n = -1;
    let title = "";
    for (let k = 0; k < 8 && n < 0; k++) {
      await sleep(5000);
      title = await evalJson(page, `JSON.stringify(document.title)`);
      if (!/^Just a moment/.test(title)) n = await loadedJobs(page);
    }
    if (/^Just a moment/.test(title)) throw new Error("Cloudflare check on /explore did not clear: hand off to the user to pass it in ego lite");
    if (n < 0) throw new Error(`no job grid on the Explore page (title "${title}")`);
    const landed = await evalJson(page, `JSON.stringify(location.href)`);
    if (!landed.includes(`tab=${tab}`)) throw new Error(`Explore landed on ${landed}; check the tab name`);
    for (let stalls = 0; n < limit && stalls < 3; ) {
      await evalJson(page, `(()=>{const sc=document.getElementById('pageScroll');sc.scrollTop=sc.scrollHeight;sc.dispatchEvent(new Event('scroll'));return JSON.stringify(1)})()`);
      await sleep(jitter(3000, 5000));
      const m = await loadedJobs(page);
      stalls = m > n ? 0 : stalls + 1;
      n = Math.max(n, m);
    }
    const rows = [];
    const total = Math.min(n, limit);
    for (let from = 0; from < total; from += 100) {
      const part = await evalJson(page, rowsJs(from, Math.min(from + 100, total)));
      if (!part) throw new Error("job grid vanished while reading rows");
      rows.push(...part);
    }
    mkdirSync(outDir, { recursive: true });
    writeFileSync(file, JSON.stringify({ source: `midjourney.com/explore?tab=${tab}`, captured: new Date().toISOString(), n: rows.length, rows }), { flag: "wx" });
    const report = { status: "ok", tab, n: rows.length, file };
    if (thumbs && rows.length) {
      const dir = join(outDir, "thumbs");
      mkdirSync(dir, { recursive: true });
      const cdn = await cdnPage(task, `${rows[0].id}/0_${rows[0].pub_index ?? 0}_384_N.webp?method=shortest`);
      report.thumbs = { saved: 0, exists: 0, failed: [] };
      for (const row of rows) {
        const target = join(dir, `t${String(row.rank).padStart(3, "0")}_${row.id.slice(0, 8)}_${row.pub_index}.webp`);
        const got = row.pub_index === null ? { status: 0 } : await cdnSave(cdn, `/${row.id}/0_${row.pub_index}_384_N.webp?method=shortest`, target);
        if (got.status === "exists") {
          report.thumbs.exists++;
          continue;
        }
        if (got.status === 403) throw new Error(`thumb ${row.rank}: CDN answered 403 (Cloudflare); rows are saved in ${file}`);
        if (got.status !== 200) {
          report.thumbs.failed.push(row.rank);
          continue;
        }
        report.thumbs.saved++;
        await sleep(jitter(400, 700));
      }
    }
    emit(report);
  } finally {
    await task.finish({ keep: [] });
  }
}

async function organizePage(task) {
  const page = await pageWhere(task, (u) => u.startsWith(ORGANIZE));
  const curUrl = String(await page.url());
  const freshlyOpened = !curUrl.startsWith(ORGANIZE);
  if (freshlyOpened) await open(page, ORGANIZE);
  const ready = await waitPageReady(
    page,
    `document.querySelectorAll('a[href^="/jobs/"]').length > 0`,
    10,
  );
  if (!ready) throw new Error("/organize did not load (check Cloudflare or login in ego lite)");
  return { page, freshlyOpened };
}

function sha256File(path) {
  return createHash("sha256").update(readFileSync(path)).digest("hex");
}

function parseSid(sid) {
  const m = String(sid || "S01").match(/^([A-Za-z]+)(\d+)$/);
  if (!m) return { prefix: "S", num: 1, width: 2 };
  return { prefix: m[1].toUpperCase(), num: Number(m[2]), width: Math.max(2, m[2].length) };
}

function peekCoverage(targets, seenJobs, tiles, jobTileCounts) {
  const byJob = new Map();
  for (const { job_id, index } of tiles) {
    if (!byJob.has(job_id)) byJob.set(job_id, new Set());
    byJob.get(job_id).add(index);
  }
  const missing_jobs = [];
  const incomplete_jobs = [];
  for (const target of targets) {
    const matches = target.length === 8
      ? [...seenJobs.keys()].filter((id) => id.slice(0, 8) === target)
      : seenJobs.has(target) ? [target] : [];
    if (!matches.length) {
      missing_jobs.push(target);
    } else if (matches.some((id) => {
      const expected = jobTileCounts?.[id] ?? jobTileCounts?.[target] ?? seenJobs.get(id) ?? 4;
      return (byJob.get(id)?.size ?? 0) < expected;
    })) {
      incomplete_jobs.push(target);
    }
  }
  return { missing_jobs, incomplete_jobs };
}

async function scanGridTiles(page, targets, limit, jobTileCounts, maxSteps = 36) {
  const seenJobs = new Map();
  const collected = new Map();
  let brokenCount = 0;
  let totalCount = 0;

  await evalJson(page, `(()=>{const sc=document.getElementById('pageScroll');if(sc)sc.scrollTop=0;return JSON.stringify(1)})()`);
  await sleep(450);

  const readVisible = async () =>
    evalJson(
      page,
      `(()=>{
        const out = [];
        const want = new Set(${JSON.stringify(targets)});
        const sc = document.getElementById('pageScroll');
        const links = document.querySelectorAll('a[href^="/jobs/"]');
        for (const a of links) {
          const href = a.getAttribute('href') || '';
          const m = href.match(/^\\/jobs\\/([0-9a-f-]+)(?:\\?index=(\\d+))?/i);
          if (!m) continue;
          const job_id = m[1].toLowerCase();
          if (want.size && !want.has(job_id) && !want.has(job_id.slice(0, 8))) continue;
          const im = a.querySelector('img[src*="cdn.midjourney.com"]');
          if (!want.size && !im?.src) continue;
          let expected = null;
          if (want.size) {
            let f = a[Object.keys(a).find(k => k.startsWith('__reactFiber'))];
            for (; f; f = f.return) {
              const j = f.memoizedProps?.job;
              if (j?.id?.toLowerCase() !== job_id) continue;
              expected = j.items?.length || j.meta?.batch_size || (j.prompt?.draft ? 24 : null);
              break;
            }
          }
          const r = a.getBoundingClientRect();
          out.push({
            job_id,
            index: m[2] !== undefined ? Number(m[2]) : 0,
            src: im?.src,
            complete: !im || !!im.complete,
            natW: im?.naturalWidth || 0,
            natH: im?.naturalHeight || 0,
            expected,
            x: Math.round(r.x),
            y: Math.round(r.y),
            w: Math.round(r.width),
            h: Math.round(r.height),
          });
        }
        return JSON.stringify({
          tiles: out,
          scrollTop: sc ? sc.scrollTop : window.scrollY,
          scrollHeight: sc ? sc.scrollHeight : document.documentElement.scrollHeight,
          clientHeight: sc ? sc.clientHeight : window.innerHeight,
        });
      })()`,
    );

  let prevScrollTop = -1;
  for (let step = 0; step < maxSteps; step++) {
    let snap = await readVisible();
    const pendingLoad = snap.tiles.filter((t) => !t.complete).length;
    if (pendingLoad > 0) {
      await sleep(1200);
      snap = await readVisible();
    }
    for (const t of snap.tiles) {
      seenJobs.set(t.job_id, t.expected ?? seenJobs.get(t.job_id));
      if (!t.src) continue;
      const key = `${t.job_id}:${t.index}`;
      if (collected.has(key)) continue;
      totalCount++;
      if (t.natW > 0 && t.natH > 0) {
        collected.set(key, t);
      } else {
        brokenCount++;
      }
    }

    if (targets.length) {
      const coverage = peekCoverage(targets, seenJobs, collected.values(), jobTileCounts);
      if (step > 0 && !coverage.missing_jobs.length && !coverage.incomplete_jobs.length) break;
    } else if (collected.size >= limit) {
      break;
    }

    if (snap.scrollTop === prevScrollTop || snap.scrollTop + snap.clientHeight >= snap.scrollHeight - 20) {
      break;
    }
    prevScrollTop = snap.scrollTop;
    const delta = Math.max(400, Math.round(snap.clientHeight * 0.8));
    await evalJson(
      page,
      `(()=>{const sc=document.getElementById('pageScroll');if(sc){sc.scrollTop+=${delta};sc.dispatchEvent(new Event('scroll',{bubbles:true}));}else{window.scrollBy(0,${delta});}return JSON.stringify(1)})()`,
    );
    await sleep(500);
  }

  return { tiles: [...collected.values()], seenJobs, brokenCount, totalCount };
}

async function peek({ outDir, outFile, jobs, jobNames, jobSrefs, jobTileCounts, limit, cols, perPage, sidStart, source, raw, title }) {
  const task = await taskSpace(SPACE);
  let page;
  let freshlyOpened = false;
  if (source === "imagine") {
    page = await imaginePage();
  } else {
    ({ page, freshlyOpened } = await organizePage(task));
  }

  const targetList = Array.isArray(jobs) ? [...new Set(jobs.map((j) => String(j).toLowerCase()))] : [];

  let scan = await scanGridTiles(page, targetList, limit, jobTileCounts);
  if (targetList.length && source !== "imagine" && !freshlyOpened) {
    const foundJobs = new Set(scan.tiles.map((t) => t.job_id));
    const missingAny = targetList.some((w) =>
      w.length === 8 ? ![...foundJobs].some((id) => id.startsWith(w)) : !foundJobs.has(w),
    );
    if (missingAny) {
      await open(page, ORGANIZE);
      await waitPageReady(page, `document.querySelectorAll('a[href^="/jobs/"]').length > 0`, 10);
      scan = await scanGridTiles(page, targetList, limit, jobTileCounts);
    }
  }

  const coverageFor = (tiles) =>
    targetList.length ? peekCoverage(targetList, scan.seenJobs, tiles, jobTileCounts) : {};
  const coverage = coverageFor(scan.tiles);
  if (!scan.tiles.length || scan.brokenCount > scan.tiles.length) {
    const reason = scan.tiles.length
      ? `majority of thumbnails failed to load (${scan.brokenCount} broken vs ${scan.tiles.length} ok, possible CDN 403)`
      : scan.brokenCount > 0
        ? `organize thumbnails failed to load (${scan.brokenCount} broken, possible CDN 403)`
        : "no matching thumbnails found on page";
    if (targetList.length) emit({ status: "failed", reason, ...coverage });
    throw new Error(reason);
  }

  let ordered = scan.tiles;
  if (targetList.length) {
    const rank = new Map();
    targetList.forEach((w, i) => rank.set(w, i));
    const rankOf = (id) => rank.get(id) ?? rank.get(id.slice(0, 8)) ?? 1e9;
    ordered = [...scan.tiles].sort((a, b) => rankOf(a.job_id) - rankOf(b.job_id) || a.index - b.index);
  } else {
    ordered = scan.tiles.slice(0, limit);
  }

  const namesMap = jobNames || {};
  const srefsMap = jobSrefs || {};
  const enriched = ordered.map((t) => {
    const name = namesMap[t.job_id] ?? namesMap[t.job_id.slice(0, 8)] ?? null;
    const srefList = srefsMap[t.job_id] ?? srefsMap[t.job_id.slice(0, 8)] ?? [];
    const sref = Array.isArray(srefList) && srefList[t.index] ? String(srefList[t.index]) : null;
    return { ...t, name, sref };
  });

  const targetDir = outFile ? dirname(outFile) : outDir;
  mkdirSync(targetDir, { recursive: true });
  const sidSpec = parseSid(sidStart || "S01");

  if (raw) {
    await evalJson(page, `(()=>{const sc=document.getElementById('pageScroll');if(sc)sc.scrollTop=0;return JSON.stringify(1)})()`);
    await sleep(350);
    const sid = `${sidSpec.prefix}${String(sidSpec.num).padStart(sidSpec.width, "0")}`;
    const sheetPath = outFile || join(targetDir, `${sid}_organize_384.png`);
    const stem = basename(sheetPath, extname(sheetPath));
    const indexPath = join(dirname(sheetPath), `${stem}.index.json`);

    let visibleTiles = [];
    let clipBox = null;
    try {
      const rawInfo = await evalJson(
        page,
        `(()=>{
          const want = new Set(${JSON.stringify(targetList)});
          const names = ${JSON.stringify(namesMap)};
          const out = [];
          const links = [...document.querySelectorAll('a[href^="/jobs/"]')];
          let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
          let n = 0;
          for (const a of links) {
            const r = a.getBoundingClientRect();
            // Keep only fully visible tiles so neither page UI nor half-cut bottom rows enter the crop.
            if (r.width < 20 || r.height < 20 || r.top < 0 || r.left < 0 || r.bottom > window.innerHeight - 2 || r.right > window.innerWidth) continue;
            const href = a.getAttribute('href') || '';
            const m = href.match(/^\\/jobs\\/([0-9a-f-]+)(?:\\?index=(\\d+))?/i);
            if (!m) continue;
            const job_id = m[1].toLowerCase();
            const index = m[2] !== undefined ? Number(m[2]) : 0;
            if (want.size && !want.has(job_id) && !want.has(job_id.slice(0, 8))) continue;
            n++;
            if (r.left < minX) minX = r.left;
            if (r.top < minY) minY = r.top;
            if (r.right > maxX) maxX = r.right;
            if (r.bottom > maxY) maxY = r.bottom;
            const badge = document.createElement('div');
            badge.className = '__mj_peek_badge';
            const nm = names[job_id] || names[job_id.slice(0, 8)] || '';
            badge.textContent = nm ? String(n).padStart(2, '0') + ' ' + nm : String(n).padStart(2, '0');
            badge.style.cssText = 'position:absolute;top:4px;left:4px;z-index:99999;background:rgba(16,18,24,0.88);color:#ffd166;font:700 12px/1.2 -apple-system,monospace;padding:2px 6px;border-radius:4px;border:1px solid rgba(255,209,102,0.5);pointer-events:none;';
            if (getComputedStyle(a).position === 'static') a.style.position = 'relative';
            a.appendChild(badge);
            const image = a.querySelector('img[src*="cdn.midjourney.com"]');
            out.push({ n, job_id, index, name: nm || null, loaded: !!(image?.naturalWidth && image?.naturalHeight) });
          }
          const clip = out.length
            ? {
                x: Math.max(0, Math.ceil(minX)),
                y: Math.max(0, Math.ceil(minY)),
                width: Math.min(window.innerWidth, Math.floor(maxX)) - Math.max(0, Math.ceil(minX)),
                height: Math.min(window.innerHeight, Math.floor(maxY)) - Math.max(0, Math.ceil(minY)),
                scale: 1,
              }
            : null;
          return JSON.stringify({ tiles: out, clip });
        })()`,
      );
      visibleTiles = rawInfo.tiles || [];
      clipBox = rawInfo.clip || null;
      if (!visibleTiles.length || !clipBox) {
        const reason = "no fully visible tiles found in viewport for --raw capture";
        if (targetList.length) emit({ status: "failed", reason, ...coverageFor([]) });
        throw new Error(reason);
      }
      await sleep(120);
      const shot = await page.cdp("Page.captureScreenshot", { format: "png", clip: clipBox });
      writeFileSync(sheetPath, Buffer.from(shot.data, "base64"));
    } finally {
      await evalJson(page, `(()=>{document.querySelectorAll('.__mj_peek_badge').forEach(el=>el.remove());return JSON.stringify(1)})()`);
    }

    const digest = sha256File(sheetPath);
    const indexDoc = {
      schema: "mj-sheet-index-v1",
      sid,
      image: basename(sheetPath),
      created_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
      cols: 0,
      source_size: "384",
      capture: `browser_${source || "organize"}_raw`,
      tiles: visibleTiles.map((t) => ({
        n: t.n,
        job_id: t.job_id,
        index: t.index,
        file: basename(sheetPath),
        sha256: digest,
        sref: null,
        name: t.name,
      })),
    };
    writeFileSync(indexPath, JSON.stringify(indexDoc, null, 2));
    emit({
      status: "ok",
      sid,
      mode: "raw",
      source: source || "organize",
      sheet: sheetPath,
      index: indexPath,
      tiles: visibleTiles.length,
      extra_cdn_requests: 0,
      ...coverageFor(visibleTiles.filter((t) => t.loaded)),
    });
    return;
  }

  const ratios = enriched.map((t) => t.natH / Math.max(t.natW, 1)).sort((a, b) => a - b);
  const medRatio = ratios[Math.floor(ratios.length / 2)] || 1;
  const effCols = cols || (medRatio > 1.15 ? 6 : 4);
  const effPerPage = perPage || (effCols >= 6 ? effCols * 2 : medRatio < 0.87 ? effCols * 3 : effCols * 2);
  const totalPages = Math.ceil(enriched.length / effPerPage);

  for (let p = 0; p < totalPages; p++) {
    const chunk = enriched.slice(p * effPerPage, (p + 1) * effPerPage);
    const sid = `${sidSpec.prefix}${String(sidSpec.num + p).padStart(sidSpec.width, "0")}`;
    let sheetPath;
    if (outFile) {
      if (totalPages === 1) {
        sheetPath = outFile;
      } else {
        const ext = extname(outFile) || ".png";
        const base = outFile.slice(0, outFile.length - ext.length);
        sheetPath = `${base}_${sid}${ext}`;
      }
    } else {
      sheetPath = join(targetDir, `${sid}_peek_384.png`);
    }
    const stem = basename(sheetPath, extname(sheetPath));
    const indexPath = join(dirname(sheetPath), `${stem}.index.json`);
    const rowsCount = Math.ceil(chunk.length / effCols);
    const headerTitle = title
      ? `${sid} · ${title}${totalPages > 1 ? ` (${p + 1}/${totalPages})` : ""}`
      : `${sid} · Midjourney /${source || "organize"} peek${totalPages > 1 ? ` (${p + 1}/${totalPages})` : ""} · ${chunk.length} tiles`;

    let deltaNetwork = 0;
    try {
      const renderRes = await evalJson(
        page,
        `(async ()=>{
          const before = performance.getEntriesByType('resource').filter(r => r.name.includes('cdn.midjourney.com')).length;
          const old = document.getElementById('__mj_peek_overlay');
          if (old) old.remove();
          const tiles = ${JSON.stringify(chunk.map((t, idx) => ({
            n: idx + 1,
            src: t.src,
            label: t.sref ? `sref ${t.sref}` : (t.name ? `${t.name} · ${t.job_id.slice(0, 8)}_${t.index}` : `${t.job_id.slice(0, 8)}_${t.index}`),
          })))};
          const ov = document.createElement('div');
          ov.id = '__mj_peek_overlay';
          ov.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:#101218;color:#ebeff5;display:flex;flex-direction:column;padding:12px 14px;box-sizing:border-box;font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text",sans-serif;';

          const hdr = document.createElement('div');
          hdr.style.cssText = 'display:flex;justify-content:space-between;align-items:center;padding:0 2px 10px 2px;font-size:15px;font-weight:700;color:#ebeff5;flex:0 0 auto;';
          hdr.innerHTML = '<span>' + ${JSON.stringify(headerTitle)}.replace(/</g,'&lt;') + '</span><span style="font-size:12px;font-weight:500;color:#93a0b8;">zero-fetch cache capture</span>';
          ov.appendChild(hdr);

          const grid = document.createElement('div');
          grid.style.cssText = 'flex:1 1 auto;min-height:0;display:grid;grid-template-columns:repeat(${effCols},minmax(0,1fr));grid-template-rows:repeat(${rowsCount},minmax(0,1fr));gap:10px;';

          for (const t of tiles) {
            const card = document.createElement('div');
            card.style.cssText = 'background:#1a1e28;border-radius:6px;overflow:hidden;display:flex;flex-direction:column;min-height:0;border:1px solid #262c3a;';

            const imgWrap = document.createElement('div');
            imgWrap.style.cssText = 'flex:1 1 auto;min-height:0;display:flex;align-items:center;justify-content:center;background:#141720;overflow:hidden;';
            const im = document.createElement('img');
            im.src = t.src;
            im.style.cssText = 'max-width:100%;max-height:100%;width:100%;height:100%;object-fit:contain;display:block;';
            imgWrap.appendChild(im);
            card.appendChild(imgWrap);

            const bar = document.createElement('div');
            bar.style.cssText = 'flex:0 0 26px;background:#181c26;display:flex;align-items:center;gap:6px;padding:0 6px;box-sizing:border-box;border-top:1px solid #252b38;';
            const num = document.createElement('span');
            num.textContent = String(t.n).padStart(2, '0');
            num.style.cssText = 'background:#2c303e;color:#ffd166;font-weight:700;font-size:12px;padding:1px 6px;border-radius:4px;font-variant-numeric:tabular-nums;flex:0 0 auto;';
            const lbl = document.createElement('span');
            lbl.textContent = t.label;
            lbl.style.cssText = 'color:#dce3ee;font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;';
            bar.appendChild(num);
            bar.appendChild(lbl);
            card.appendChild(bar);
            grid.appendChild(card);
          }
          ov.appendChild(grid);
          document.body.appendChild(ov);

          await Promise.all([...ov.querySelectorAll('img')].map(im => im.complete ? Promise.resolve() : new Promise(r => { im.onload = r; im.onerror = r; setTimeout(r, 3000); })));
          await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
          const after = performance.getEntriesByType('resource').filter(r => r.name.includes('cdn.midjourney.com')).length;
          return JSON.stringify({ deltaNetwork: after - before });
        })()`,
      );
      deltaNetwork = renderRes.deltaNetwork || 0;
      await page.screenshot({ path: sheetPath });
    } finally {
      await evalJson(page, `(()=>{const el=document.getElementById('__mj_peek_overlay');if(el)el.remove();return JSON.stringify(1)})()`);
    }

    const digest = sha256File(sheetPath);
    const indexDoc = {
      schema: "mj-sheet-index-v1",
      sid,
      image: basename(sheetPath),
      created_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
      cols: effCols,
      source_size: "384",
      capture: `browser_${source || "organize"}`,
      tiles: chunk.map((t, idx) => ({
        n: idx + 1,
        job_id: t.job_id,
        index: t.index,
        file: basename(sheetPath),
        sha256: digest,
        sref: t.sref,
        name: t.name,
      })),
    };
    writeFileSync(indexPath, JSON.stringify(indexDoc, null, 2));
    emit({
      status: "ok",
      sid,
      mode: "sheet",
      source: source || "organize",
      sheet: sheetPath,
      index: indexPath,
      tiles: chunk.length,
      cols: effCols,
      extra_cdn_requests: deltaNetwork,
      ...coverage,
    });
  }
}

async function close() {
  const closed = [];
  for (const name of [SPACE, EXPLORE_SPACE]) {
    const task = await spaceIfExists(name);
    if (task) {
      await task.finish({ keep: [] });
      closed.push(name);
    }
  }
  emit({ status: "closed", spaces: closed });
}

const COMMANDS = {
  check,
  status: check,
  submit: () => submit(REQ.prompts, REQ.strictNoProfile),
  feed: () => feed(REQ),
  vary: () => jobAction(REQ),
  rerun: () => jobAction(REQ),
  animate: () => jobAction(REQ),
  upscale: () => jobAction(REQ),
  wait: () => wait(REQ),
  fetch: () => fetchJob(REQ),
  peek: () => peek(REQ),
  upload: () => upload(REQ),
  moodboard: () => moodboard(REQ),
  explore: () => explore(REQ),
  close,
};

try {
  await COMMANDS[REQ.cmd]();
} catch (e) {
  console.error(`mj: ${e?.message ?? e}`);
  process.exit(1);
}
