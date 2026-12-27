#!/usr/bin/env node
/**
 * Headless viewport culling and zoom LOD benchmark for a synthetic 400-node
 * graph, with a Workbench comparison when run in the full repository.
 */

import fs from "node:fs";
import { performance } from "node:perf_hooks";

import {
  DEFAULT_CONFIG,
  auditWorkflowGraph,
  computeVisibleSet,
  computeWorldViewport,
  selectLodTier,
} from "../web/canvas_turbo_core.mjs";

const FLAT_400_JSON = new URL("./fixtures/flat_400_nodes.json", import.meta.url);
const WORKBENCH_JSON = new URL("../../workbench/dist/omni_ubisoft_workbench.ui.json", import.meta.url);

function measureCulling(nodes, viewport) {
  const iterations = 1000;
  const start = performance.now();
  let visibleCount = 0;
  for (let i = 0; i < iterations; i++) {
    visibleCount = computeVisibleSet(nodes, viewport).visibleCount;
  }
  return {
    visibleCount,
    msPerPass: Number(((performance.now() - start) / iterations).toFixed(4)),
  };
}

const flat400 = JSON.parse(fs.readFileSync(FLAT_400_JSON, "utf-8"));
const viewportZoomedIn = computeWorldViewport({ scale: 0.85, offset: [-400, -100] }, 1920, 1080, 180);
const viewportZoomedOut = computeWorldViewport({ scale: 0.24, offset: [0, 0] }, 1920, 1080, 180);
const flatCull = measureCulling(flat400.nodes, viewportZoomedIn);

const report = {
  flat_400_unoptimized: {
    total_nodes: flat400.nodes.length,
    root_dom_without_turbo: flat400.nodes.length,
    live_dom_with_turbo_cull_zoomed_in: flatCull.visibleCount,
    cull_pass_ms_per_frame: flatCull.msPerPass,
    zoomed_out_lod: selectLodTier(viewportZoomedOut.scale, "full", DEFAULT_CONFIG),
    audit_score: auditWorkflowGraph(flat400).score,
  },
};

if (fs.existsSync(WORKBENCH_JSON)) {
  const omni = JSON.parse(fs.readFileSync(WORKBENCH_JSON, "utf-8"));
  const omniCull = measureCulling(omni.nodes, viewportZoomedIn);
  const omniAudit = auditWorkflowGraph(omni);
  report.omnistudio_342_with_subgraphs_and_turbo = {
    total_real_nodes: omniAudit.metrics.totalRealNodes,
    root_dom_without_turbo: omni.nodes.length,
    live_dom_with_turbo_cull_zoomed_in: omniCull.visibleCount,
    total_dom_reduction_vs_flat_pct: Number(((1 - omniCull.visibleCount / flat400.nodes.length) * 100).toFixed(1)),
    cull_pass_ms_per_frame: omniCull.msPerPass,
    zoomed_out_lod: selectLodTier(viewportZoomedOut.scale, "full", DEFAULT_CONFIG),
    audit_score: omniAudit.score,
  };
}

console.log(JSON.stringify(report, null, 2));
