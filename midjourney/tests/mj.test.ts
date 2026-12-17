import { describe, expect, test } from "bun:test";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { missingIndices, persistSubmitPack, planBatch, readBatchRecords, validatePrompt } from "../scripts/mj.ts";

import { parse } from "../scripts/mj.ts";

test("modern versions and legacy exceptions", () => {
  for (const version of ["--v 9", "--v 9.0", "--v 8.2", "--niji 8", "--niji 7", "--v 7"]) {
    for (const bad of ["::2", "--stop 30", "--turbo"])
      expect(() => validatePrompt("fog " + version + " " + bad + " --relax")).toThrow();
  }
  for (const tile of ["--tile", "--tile x", "--tile y"])
    validatePrompt("fog --v 9 --thinking 1 " + tile + " --relax");
  validatePrompt("fog::2 --v 6.1 --stop 40 --fast");
  for (const bad of ["--sv 4", "--quality 2", "--oref img", "--cref img"])
    expect(() => validatePrompt("fog --thinking --v 9 --fast " + bad)).toThrow();
});

test("actions and offline diagnostics", () => {
  expect(parse("upscale", ["sample","0","4k"]).kind).toBe("4k");
  expect(parse("rerun", ["sample","1"]).kind).toBe("standard");
  expect(parse("rerun", ["sample","1","thinking"]).kind).toBe("thinking");
  expect(parse("animate", ["sample","2","--motion","high","--bs","2","--loop","--prompt","pan","--hd","--fast"]))
    .toMatchObject({motion:"high", bs:"2", loop:true, prompt:"pan", hd:true, allowFast:true});
  expect(() => parse("animate", ["sample","0","--hd"])).toThrow("--fast");
  expect(parse("doctor", ["--offline"]).offline).toBe(true);
});

test("offline lint prints warnings, next commands and JSON failures", () => {
  const cli = (...args:string[]) => Bun.spawnSync([join(import.meta.dir,"../scripts/mj"),"lint",...args]);
  const text = cli("portrait masterpiece knob breastplate ahoge full-bleed --w 101 --no clothing --relax").stdout.toString();
  for (const token of ["WARN", "NEXT:", "masterpiece", "dial", "cuirass", "stray hair curl", "borderless","100","split"])
    expect(text).toContain(token);
  const failed = cli("lake --v 9", "--json");
  expect(failed.exitCode).toBe(1);
  expect(JSON.parse(failed.stdout.toString()).status).toBe("FAIL");
  expect(cli("lake --v 9 --relax").stdout.toString()).toStartWith("OK");
});

const prompt = "Rooftops at dawn --niji 8 --fast";
const nextPrompt = "A quiet garden --niji 8 --fast";
const jobA = "a1b2c3d4-1111-4111-8111-111111111111";
const jobB = "bbbbbbbb-2222-4222-8222-222222222222";
const jobC = "cccccccc-3333-4333-8333-333333333333";
const noJob = "dddddddd-4444-4444-8444-444444444444";
const spec = [
  { name: "rooftops", prompt },
  { name: "garden", prompt: nextPrompt },
  { name: "lake", prompt: "A hillside lake --niji 8 --fast" },
];
const logPath = "jobs.jsonl";
const responseJob = (job_id: string, override: Record<string, unknown> = {}) => ({
  job_id, job_type: "diffusion", prompt, flags: { mode: "fast" },
  meta: { width: 896, height: 1344, batch_size: 4 },
  ...override,
});
const response = (status: number, body: unknown) => ({ status, body: JSON.stringify(body) });

// Execute the actual stdin script; the task space, page, clock and process are local fixtures.
const engineSrc = readFileSync(new URL("../scripts/mj-page.mjs", import.meta.url), "utf8");
const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor;
const engine = new AsyncFunction("REQ", "taskSpace", "console", "process", "setTimeout", "Date", engineSrc);

async function runEngine(
  req: Record<string, unknown>,
  handleEval: (script: string) => unknown | Promise<unknown>,
  onFill: (value: string) => void = () => {},
) {
  let currentUrl = "https://www.midjourney.com/imagine";
  const visited: string[] = [];
  const page = {
    url: async () => currentUrl,
    goto: async (next: string) => {
      visited.push(next);
      currentUrl = next;
    },
    fill: async (selector: string, value: string) => {
      expect(selector).toBe("#desktop_input_bar");
      onFill(value);
    },
    evaluate: async (script: string) => {
      if (script.includes("document.title")) return JSON.stringify("ok");
      if (script.includes("window.__mjhook")) return JSON.stringify(1);
      return handleEval(script);
    },
  };
  const rows: Record<string, any>[] = [];
  const errors: string[] = [];
  const proc = { pid: 0, exitCode: 0, exit(code: number) { this.exitCode = code; } };
  let time = 0;
  await engine(
    req,
    async () => ({ tabs: async () => [{ label: "imagine", url: currentUrl }], page: () => page }),
    {
      log: (line: string) => {
        expect(line.startsWith("__MJ__:")).toBe(true);
        rows.push(JSON.parse(line.slice("__MJ__:".length)));
      },
      error: (line: string) => errors.push(line),
    },
    proc,
    (cb: () => void) => cb(),
    { now: () => (time += 1_200) },
  );
  return { rows, exitCode: proc.exitCode, errText: errors.join("\n"), visited };
}

test("status reads the live speed without clicking and preserves both settings generations", async () => {
  const pinnedFlags = [{source:"--ar 3:4", locked:false}, {source:"--p example", locked:true}];
  const storage = {
    settings_v31: {projectDefaults:{scratchpad:{pinnedFlags}}, videoSettings:{motion:"low"}, promptPreviewHidden:true},
    settings_v30: {universal:{chaos:25}, version:"9"},
  };
  for (const speed of ["Relax","Fast","Turbo"]) {
    const document = {
      querySelector: () => ({ariaLabel:"Settings · " + speed, innerText:"fast"}),
      getElementById: () => ({}),
    };
    const result = await runEngine({cmd:"status"}, script =>
      new Function("document","localStorage","return " + script)(document, {
        getItem:(key:keyof typeof storage) => JSON.stringify(storage[key]),
      }));
    expect(result.rows[0]).toMatchObject({speed:speed.toLowerCase(), chaos:25, pinnedFlags,
      videoSettings:{motion:"low"}, promptPreviewHidden:true});
    expect(result.rows[0].warnings.join(" ")).toContain("--ar 3:4");
  }
});

test.each([
  ["upscale","4k","Upscale (4K)"],
  ["rerun","standard","Rerun"],
  ["rerun","thinking","Rerun (Thinking)"],
  ["vary","strong","Vary strong"],
  ["vary","subtle","Vary subtle"],
])("%s %s navigates directly and clicks the exact job button", async (cmd, kind, label) => {
  const clicked:string[] = [];
  const document = {
    getElementById: () => null,
    querySelector(selector:string) {
      if (selector === 'button[aria-label="' + label + '"]') return {disabled:false, click:() => clicked.push(label)};
      return null;
    },
  };
  const result = await runEngine(parse(cmd,[jobA,"1",kind]), script => {
    if (script.includes("composerSpeed")) return JSON.stringify("relax");
    if (script.includes("probeAndClickAction")) return new Function("document","return " + script)(document);
    if (script.includes("submit-jobs")) return response(200,{success:[responseJob(jobB)]});
    return 0;
  });
  expect(result.visited).toEqual([
    `https://www.midjourney.com/jobs/${jobA}?index=1`,
    "https://www.midjourney.com/imagine",
  ]);
  expect(clicked).toEqual([label]);
  expect(result.rows[0].job_id).toBe(jobB);
});

test("Turbo cannot be authorized by the Fast switch", async () => {
  const result = await runEngine(parse("upscale",[jobA,"1","4k","--fast"]), script => {
    expect(script).toContain("composerSpeed");
    return JSON.stringify("turbo");
  });
  expect(result.exitCode).not.toBe(0);
  expect(result.errText).toContain("turbo");
});

async function submitFixture(
  replies: (ReturnType<typeof response> | null)[],
  prompts = spec.map((item) => item.prompt),
  strictNoProfile = false,
) {
  let held = "";
  const sent: string[] = [];
  const result = await runEngine({ cmd: "submit", prompts, strictNoProfile }, (script) => {
    if (script.includes("desktop_input_bar').value")) return JSON.stringify(held);
    if (script.includes("__mjlog||[]).length")) return JSON.stringify(sent.length);
    if (script.includes("new KeyboardEvent")) {
      sent.push(held);
      return JSON.stringify(true);
    }
    if (script.includes("/api/submit-jobs")) return JSON.stringify(replies[sent.length - 1] ?? null);
    throw new Error(`unexpected page evaluation: ${script}`);
  }, (value) => { held = value; });
  return { ...result, sent };
}

function journal() {
  const lines: string[] = [];
  return {
    append: (row: Record<string, unknown>) => lines.push(JSON.stringify(row)),
    read: () => readBatchRecords(lines.join("\n")),
    lines,
  };
}

describe("Niji 8 prompt validation", () => {
  test("accepts supported flags and keeps existing model checks", () => {
    expect(() => validatePrompt("Rooftops --niji 8 --hd --raw --s 200 --c 10 --ar 2:3 --fast")).not.toThrow();
    expect(() => validatePrompt("Rooftops::2 --v 6 --q 2 --fast")).not.toThrow();
    expect(() => validatePrompt("Rooftops --v 7 --quality 2 --fast")).not.toThrow();
    expect(() => validatePrompt("Rooftops --v 8.2 --q 2 --fast")).toThrow("V8.2");
    expect(() => validatePrompt("Rooftops --niji 7 --draft --fast")).toThrow("Niji 7 and earlier");
  });

  test.each(["--q 2", "--quality 2", "--draft", "--exp 5", "--cref x", "--cw 10", "--oref x", "--dref x", "--turbo", "::2"])(
    "rejects %s",
    (flag) => {
      const parameter = flag === "::2" ? 'multi-prompt "::"' : flag.split(" ")[0];
      expect(() => validatePrompt(`Rooftops ${flag} --niji 8 --fast`)).toThrow(`${parameter} is unsupported on Niji 8`);
    },
  );
});

describe("submit pack", () => {
  test("keeps primary fields and captures every success and failure", async () => {
    const failures = [{ reason: "first rejection" }, { reason: "second rejection" }];
    const requested = `${prompt} --sref random`;
    const result = await submitFixture([response(200, {
      success: [
        responseJob(jobA, { prompt: `${requested} --raw` }),
        responseJob(jobB, {
          prompt: `${prompt} --sref 123 456 --profile example`,
          flags: { mode: "relaxed" },
          meta: { width: 1792, height: 2688, batch_size: 24 },
          personalization_codes: [{ code: "example" }],
        }),
      ],
      failure: failures,
    })], [requested, nextPrompt]);
    expect(result.sent).toEqual([requested]);
    expect(result.exitCode).toBe(1);
    expect(result.rows).toHaveLength(1);
    expect(result.rows[0]).toMatchObject({
      job_id: jobA, job_type: "diffusion", status: "submitted", mode: "fast", softban: false,
      echoed: `${requested} --raw`, echo_matches: true, size: "896x1344", batch_size: 4, personalization: [],
      sref_codes: [], panel_defaults: ["raw"], extras: [], unexpected_profile: false,
      web_url: `https://www.midjourney.com/jobs/${jobA}?index=0`, failures,
      sub_jobs: [
        { job_id: jobA, echoed: `${requested} --raw`, mode: "fast", size: "896x1344",
          personalization: [], sref_codes: [], softban: false, web_url: `https://www.midjourney.com/jobs/${jobA}?index=0` },
        { job_id: jobB, echoed: `${prompt} --sref 123 456 --profile example`, mode: "relaxed", size: "1792x2688",
          personalization: ["example"], sref_codes: ["123", "456"], softban: false, unexpected_profile: true,
          web_url: `https://www.midjourney.com/jobs/${jobB}?index=0` },
      ],
    });
  });

  test("a softban on a non-primary job halts the pack", async () => {
    const result = await submitFixture([response(200, { success: [responseJob(jobA), responseJob(jobB, { softban: true })] })]);
    expect(result.sent).toEqual([prompt]);
    expect(result.exitCode).toBe(1);
    expect(result.rows[0].softban).toBe(false);
    expect(result.rows[0].sub_jobs[1]).toMatchObject({ job_id: jobB, softban: true });
  });

  test.each([403, 429, 200])("stops on HTTP %d without successful jobs", async (http) => {
    const result = await submitFixture([response(http, { success: [], failure: [{ reason: "rejected" }] })]);
    expect(result.sent).toEqual([prompt]);
    expect(result.exitCode).toBe(1);
    expect(result.rows).toMatchObject([{ status: "failed", http, sub_jobs: [], failures: [{ reason: "rejected" }] }]);
  });

  test("a forbidden response halts even if its body includes a job ID", async () => {
    const result = await submitFixture([response(403, { success: [responseJob(jobA)] })]);
    expect(result.sent).toEqual([prompt]);
    expect(result.exitCode).toBe(1);
    expect(result.rows).toMatchObject([{ status: "failed", http: 403, job_id: jobA, sub_jobs: [{ job_id: jobA }] }]);
  });

  test("strict mode halts on personalization on a non-primary job before sending the next prompt", async () => {
    const replies = [
      response(200, { success: [responseJob(jobA), responseJob(jobB, { personalization_codes: [{ code: "example" }] })] }),
      response(200, { success: [responseJob(jobC, { prompt: nextPrompt })] }),
    ];
    const strict = await submitFixture(replies, [prompt, nextPrompt], true);
    expect(strict.sent).toEqual([prompt]);
    expect(strict.exitCode).toBe(1);
    const normal = await submitFixture(replies, [prompt, nextPrompt]);
    expect(normal.sent).toEqual([prompt, nextPrompt]);
    expect(normal.exitCode).toBe(0);
  });
});

describe("jobs.jsonl persistence and resume", () => {
  test("persists primary and sibling UUIDs before throwing on partial pack count mismatch", async () => {
    const result = await submitFixture(
      [response(200, { success: [responseJob(jobA), responseJob(jobB)] })], [prompt],
    );
    const log = journal();
    expect(() => persistSubmitPack(spec, result, logPath, false, log.append)).toThrow("1/3 rows");
    const recorded = log.read();
    expect(recorded.get("rooftops")).toMatchObject({ job_id: jobA, sub_jobs: [{ job_id: jobA }, { job_id: jobB }] });
    expect(planBatch(spec, recorded, logPath)).toEqual(spec.slice(1));
  });

  test("records a timeout as unknown and refuses to resend it on resume", async () => {
    const result = await submitFixture([response(200, { success: [responseJob(jobA)] }), null]);
    expect(result.sent).toEqual([prompt, nextPrompt]);
    expect(result.exitCode).toBe(1);
    const log = journal();
    expect(() => persistSubmitPack(spec, result, logPath, false, log.append)).toThrow("reconcile_required: garden");
    expect(log.lines).toHaveLength(2);
    const recorded = log.read();
    expect(recorded.get("rooftops")?.job_id).toBe(jobA);
    expect(recorded.get("garden")).toMatchObject({ status: "unknown", needs_reconcile: true });
    expect(() => planBatch(spec, recorded, logPath)).toThrow("reconcile_required: garden");
    log.append({ name: "garden", status: "submitted", job_id: jobB });
    expect(planBatch(spec, log.read(), logPath)).toEqual([spec[2]]);
  });

  test("marks missing primary IDs even on legacy error rows", () => {
    const log = journal();
    const result = { rows: [{ status: "failed", http: 403 }], exitCode: 1, errText: "" };
    expect(() => persistSubmitPack(spec, result, logPath, false, log.append)).toThrow("reconcile_required: rooftops");
    expect(log.read().get("rooftops")?.needs_reconcile).toBe(true);
    const legacy = readBatchRecords('{"name":"rooftops","status":"failed","http":403}\n');
    expect(() => planBatch(spec, legacy, logPath)).toThrow("reconcile_required: rooftops");
  });

  test("stores all returned rows before raising strict-policy errors; flags --p and --profile opt in", () => {
    const log = journal();
    const profileRow = {
      status: "submitted", job_id: jobA, personalization: [],
      sub_jobs: [{ job_id: jobA, personalization: [] }, { job_id: jobB, personalization: ["example"], batch_size: 24 }],
    };
    const result = { rows: [profileRow, { status: "submitted", job_id: jobC }], exitCode: 0, errText: "" };
    expect(() => persistSubmitPack(spec.slice(0, 2), result, logPath, true, log.append)).toThrow("--strict-no-profile");
    expect(log.lines).toHaveLength(2);
    expect(log.read().get("garden")?.job_id).toBe(jobC);
    expect(() => planBatch(spec, log.read(), logPath, true)).toThrow(jobB);
    const normal = persistSubmitPack(spec.slice(0, 2), result, logPath, false, () => {});
    expect(normal.map(({ jobId, batchSize }) => [jobId, batchSize])).toEqual([[jobA, undefined], [jobB, 24], [jobC, undefined]]);
    for (const optIn of ["--p example", "--profile example"]) {
      const explicitlyProfiled = [{ ...spec[0], prompt: `${prompt} ${optIn}` }, spec[1]];
      expect(() => persistSubmitPack(explicitlyProfiled, result, logPath, true, () => {})).not.toThrow();
    }
  });
});

describe("exact fetch filenames", () => {
  test("full accepts either extension but detects missing CDN panel 0_2 despite other files", () => {
    const files = [
      "a1b2c3d4_0.png", "a1b2c3d4_1.webp", "a1b2c3d4_3.png",
      "a1b2c3d4_2_640.webp", "a1b2c3d4_2_384.webp", "a1b2c3d4_4.png", "bbbbbbbb_2.png",
    ];
    expect(missingIndices(jobA, [0, 1, 2, 3], "full", files)).toEqual([2]);
    expect(missingIndices(jobA, [0, 1, 2, 3], "full", [...files, "a1b2c3d4_2.webp"])).toEqual([]);
  });

  test("small and thumb accept only their own suffix and keep wide-grid padding", () => {
    const files = ["a1b2c3d4_0_384.webp", "a1b2c3d4_1_640.webp", "a1b2c3d4_2.png"];
    expect(missingIndices(jobA, [0, 1, 2], "small", files)).toEqual([1, 2]);
    expect(missingIndices(jobA, [0, 1, 2], "thumb", files)).toEqual([0, 2]);
    expect(missingIndices(jobA, [0, 1, 2, 3, 4], "small", [...files, "a1b2c3d4_02_384.webp"])).toEqual([0, 1, 3, 4]);
  });
});

describe("image host 403", () => {
  async function fetchFixture(statuses: number[]) {
    const outDir = mkdtempSync(join(tmpdir(), "mj-fetch-test-"));
    const url = "https://cdn.midjourney.com/seed";
    const loads: string[] = [];
    const page = {
      url: async () => url,
      goto: async (to: string) => { loads.push(to); },
      evaluate: async () => JSON.stringify(true),
      fetch: async (_path: string, options: { saveAs: string }) => {
        const status = statuses.shift() ?? 200;
        if (status === 200) writeFileSync(options.saveAs, "image");
        return { status, headers: { "content-type": "image/png" } };
      },
    };
    const rows: Record<string, any>[] = [];
    const errors: string[] = [];
    const proc = { pid: process.pid, exitCode: 0, exit(code: number) { this.exitCode = code; } };
    await engine(
      { cmd: "fetch", job: jobA, outDir, idx: [0, 1], size: "full" },
      async () => ({ tabs: async () => [{ label: "cdn", url }], page: () => page }),
      { log: (line: string) => rows.push(JSON.parse(line.slice("__MJ__:".length))), error: (line: string) => errors.push(line) },
      proc,
      (cb: () => void) => cb(),
      Date,
    );
    return { rows, loads, exitCode: proc.exitCode, errText: errors.join("\n") };
  }

  test("reloads the image host once and then saves", async () => {
    const result = await fetchFixture([403, 200, 200]);
    expect(result.loads).toHaveLength(1);
    expect(result.rows.filter((row) => row.status === "saved")).toHaveLength(2);
    expect(result.exitCode).toBe(0);
  });

  test("stops when the reload does not clear it, and never reloads twice", async () => {
    const result = await fetchFixture([403, 403]);
    expect(result.loads).toHaveLength(1);
    expect(result.rows.filter((row) => row.status === "saved")).toHaveLength(0);
    expect(result.exitCode).toBe(1);
    expect(result.errText).toContain("403");
  });
});

test("explicit peek distinguishes missing jobs from loaded but incomplete jobs in JSONL", async () => {
  const result = await runEngine(
    { cmd: "peek", source: "imagine", jobs: [jobA.slice(0, 8), jobB, jobC, noJob], jobTileCounts: { [jobA]: 24, [jobB]: 1 }, limit: 24 },
    (script) => {
      if (script.includes("scrollTop=0")) return JSON.stringify(1);
      if (!script.includes("tiles: out")) throw new Error(`unexpected page evaluation: ${script}`);
      return JSON.stringify({
        tiles: [
          ...Array.from({ length: 4 }, (_, index) => ({ job_id: jobA, index, src: "fixture", complete: true, natW: 384, natH: 384 })),
          { job_id: jobB, index: 0, src: "fixture", complete: true, natW: 384, natH: 384 },
          ...Array.from({ length: 6 }, (_, index) => ({ job_id: jobC, index, src: "broken", complete: true, natW: 0, natH: 0 })),
        ],
        scrollTop: 0, clientHeight: 100, scrollHeight: 100,
      });
    },
  );
  // The existing majority-broken guard stops before creating a screenshot or writing any files.
  expect(result.exitCode).toBe(1);
  expect(result.rows).toMatchObject([{
    status: "failed", missing_jobs: [noJob], incomplete_jobs: [jobA.slice(0, 8), jobC],
  }]);
});
