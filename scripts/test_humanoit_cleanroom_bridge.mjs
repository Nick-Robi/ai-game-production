import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  GAUGES_VERTEX_OFFSET,
  HAIR_LOD_SPECS,
  HUMANOIT_JOINTS_28,
  MANIFEST_FILENAME,
  adaptCanonicalBody,
  parseArgs,
  probeCleanroomDeps,
  verifyCleanroomTree,
} from "./humanoit_cleanroom_bridge.mjs";

const THIS_DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(THIS_DIR, "..");
const BRIDGE_SCRIPT = path.join(THIS_DIR, "humanoit_cleanroom_bridge.mjs");
const EXTRACT_SCRIPT = path.join(THIS_DIR, "extract_humanoit_cleanroom.py");
const DEFAULT_HUMANOIT_SRC =
  "C:\\Users\\nicho\\.t3\\userdata\\providers\\antigravity\\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\\antigravity-acp\\brain\\c764d3ef-d0e6-48f9-b924-87c6b4292348\\scratch\\humanoit";
const DEFAULT_STUDY_HUMANOIT =
  "G:\\T3Projects\\_sgmaka_model_studies\\20261215-reference-first\\face-identity-20261219\\humanoit\\upstream";

function locateHumanoitSource() {
  const envDir = process.env.HUMANOIT_SOURCE_DIR;
  if (envDir && fs.existsSync(envDir) && fs.statSync(envDir).isDirectory()) return envDir;
  for (const cand of [DEFAULT_HUMANOIT_SRC, DEFAULT_STUDY_HUMANOIT]) {
    if (fs.existsSync(cand) && fs.statSync(cand).isDirectory()) return cand;
  }
  return null;
}

function makeSyntheticDomain(archetype) {
  const h = archetype === "realistic_mhr" ? 1.75 : 1.62;
  const sw = archetype === "realistic_mhr" ? 0.205 : 0.175;
  const hw = archetype === "realistic_mhr" ? 0.098 : 0.088;
  const al = archetype === "realistic_mhr" ? 0.60 : 0.54;
  const ca = Math.cos((35 * Math.PI) / 180), sa = Math.sin((35 * Math.PI) / 180), shZ = 0.805 * h;
  const bones = [
    { name: "root", parent: null, head: [0, 0, 0], tail: [0, 0, 0.08 * h] },
    { name: "hips", parent: "root", head: [0, 0, 0.51 * h], tail: [0, 0, 0.57 * h] },
    { name: "spine", parent: "hips", head: [0, 0, 0.57 * h], tail: [0, 0, 0.65 * h] },
    { name: "chest", parent: "spine", head: [0, 0, 0.65 * h], tail: [0, 0, 0.74 * h] },
    { name: "upperChest", parent: "chest", head: [0, 0, 0.74 * h], tail: [0, 0, 0.82 * h] },
    { name: "neck", parent: "upperChest", head: [0, 0, 0.82 * h], tail: [0, 0, 0.875 * h] },
    { name: "head", parent: "neck", head: [0, 0, 0.875 * h], tail: [0, 0, 0.99 * h] },
  ];
  for (const [side, sgn] of [["left", 1], ["right", -1]]) {
    const pUa = [sgn * sw, 0, shZ];
    const pLa = [pUa[0] + sgn * 0.48 * al * ca, 0, pUa[2] - 0.48 * al * sa];
    const pHa = [pUa[0] + sgn * 0.9 * al * ca, 0, pUa[2] - 0.9 * al * sa];
    bones.push(
      { name: `${side}Shoulder`, parent: "upperChest", head: [sgn * 0.045 * h, 0, shZ], tail: pUa },
      { name: `${side}UpperArm`, parent: `${side}Shoulder`, head: pUa, tail: pLa },
      { name: `${side}LowerArm`, parent: `${side}UpperArm`, head: pLa, tail: pHa },
      { name: `${side}Hand`, parent: `${side}LowerArm`, head: pHa, tail: [pUa[0] + sgn * al * ca, 0, pUa[2] - al * sa] },
      { name: `${side}UpperLeg`, parent: "hips", head: [sgn * hw, 0, 0.5 * h], tail: [sgn * hw, 0, 0.275 * h] },
      { name: `${side}LowerLeg`, parent: `${side}UpperLeg`, head: [sgn * hw, 0, 0.275 * h], tail: [sgn * hw, 0, 0.055 * h] },
      { name: `${side}LowerLegTwist`, parent: `${side}LowerLeg`, head: [sgn * hw, 0, 0.165 * h], tail: [sgn * hw, 0, 0.055 * h] },
      { name: `${side}Foot`, parent: `${side}LowerLeg`, head: [sgn * hw, 0, 0.055 * h], tail: [sgn * hw, -0.085 * h, 0.025 * h] },
      { name: `${side}Toes`, parent: `${side}Foot`, head: [sgn * hw, -0.085 * h, 0.025 * h], tail: [sgn * hw, -0.125 * h, 0.02 * h] },
    );
  }
  return {
    schema_version: "1.0.0",
    domain_id: "CanonicalDomain_v1",
    archetype,
    base_version: "1.0.0",
    artifacts: { blend: `base_${archetype}.blend`, glb: `missing_${archetype}.glb` },
    armature: { name: "CanonicalArmature_v1", bones },
    canonical_cage_v1: { bbox_min: [-0.5, -0.2, 0], bbox_max: [0.5, 0.2, h] },
    humanoit_adapter: {
      gauges_vertex_offset: GAUGES_VERTEX_OFFSET,
      body: { anchor: { bone: "hips", position: [0, 0, 0.51 * h], waist_z: 0.595 * h, neck_z: 0.84 * h }, regions: {}, waist_loop_indices: [] },
    },
  };
}

function makeSyntheticCleanroom(rootDir) {
  const files = {
    "LICENSE": "MIT License\n",
    "src/hair-studio/export-terms.js": "export async function confirmHairExport() { return true; }\nexport function includeHairNotice() {}\n",
    "humanoit-bridge/package.json": JSON.stringify({ name: "humanoit-cleanroom-bridge", private: true, type: "module" }) + "\n",
  };
  const records = [];
  for (const [rel, content] of Object.entries(files)) {
    const full = path.join(rootDir, rel);
    fs.mkdirSync(path.dirname(full), { recursive: true });
    fs.writeFileSync(full, content, "utf8");
    const raw = Buffer.from(content, "utf8");
    records.push({
      path: rel,
      sha256: crypto.createHash("sha256").update(raw).digest("hex"),
      bytes: raw.length,
      spdx_license: "MIT",
      package: "humanoit-mit-cleanroom",
      origin: "synthetic",
    });
  }
  const manifest = { schema_version: "1.0.0", upstream_commit: "29ef3b4d429ff6211194d36fe369158e784d0e1c", files: records };
  fs.writeFileSync(path.join(rootDir, MANIFEST_FILENAME), JSON.stringify(manifest, null, 2) + "\n", "utf8");
}

function runBridge(args, timeoutMs = 10000) {
  return spawnSync(process.execPath, [BRIDGE_SCRIPT, ...args], {
    cwd: REPO_ROOT,
    encoding: "utf8",
    timeout: timeoutMs,
  });
}

test("adapt-body contract satisfies 24049 gauge offset, anchor, regions, and 28 joints for both archetypes", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "humanoit-adapt-"));
  try {
    for (const archetype of ["stylized_anime_vrm", "realistic_mhr"]) {
      const domain = makeSyntheticDomain(archetype);
      const inPath = path.join(tmpDir, `${archetype}_domain.json`);
      const outPath = path.join(tmpDir, `${archetype}_adapted.json`);
      fs.writeFileSync(inPath, JSON.stringify(domain, null, 2));

      const proc = runBridge(["adapt-body", "--input", inPath, "--out", outPath]);
      assert.equal(proc.status, 0, `adapt-body failed: ${proc.stderr}`);
      const cliSummary = JSON.parse(proc.stdout);
      assert.equal(cliSummary.ok, true);
      assert.equal(cliSummary.archetype, archetype);
      assert.equal(cliSummary.gauges_vertex_offset, 24049);
      assert.equal(cliSummary.joint_count, 28);

      const adapted = JSON.parse(fs.readFileSync(outPath, "utf8"));
      assert.equal(adapted.gauges_vertex_offset, GAUGES_VERTEX_OFFSET);
      assert.deepEqual(adapted.body.jointNames, HUMANOIT_JOINTS_28);
      assert.equal(adapted.frame.joints.length, 28 * 3);
      assert.equal(adapted.frame.rotations.length, 28 * 4);
      assert.equal(adapted.frame.positions.length, adapted.total_vertex_count * 3);
      assert.equal(adapted.body.anchor.length, adapted.frame.positions.length);
      assert.ok(adapted.total_vertex_count > GAUGES_VERTEX_OFFSET);

      for (const regionName of ["bicep", "forearm", "hand", "arms"]) {
        assert.equal(adapted.body.regions[regionName].length, adapted.total_vertex_count);
      }
      assert.ok(adapted.body.triangles.length > 0);
      assert.ok(adapted.body.triangles.every((idx) => idx >= GAUGES_VERTEX_OFFSET && idx < adapted.total_vertex_count));

      const waistSamples = adapted.frame.samples[4];
      assert.ok(Array.isArray(waistSamples) && waistSamples.length >= 8);
      const avgWaistY = waistSamples.reduce((acc, [i, k, l, a, b, c]) => {
        assert.ok(i >= GAUGES_VERTEX_OFFSET && k >= GAUGES_VERTEX_OFFSET);
        return acc + a * adapted.frame.positions[3 * i + 1] + b * adapted.frame.positions[3 * k + 1] + c * adapted.frame.positions[3 * l + 1];
      }, 0) / waistSamples.length;
      const expectedWaistY = domain.humanoit_adapter.body.anchor.waist_z;
      assert.ok(Math.abs(avgWaistY - expectedWaistY) < 0.01, `Expected waist ${expectedWaistY}, got ${avgWaistY}`);
    }
    assert.deepEqual(HAIR_LOD_SPECS.map((s) => [s.id, s.budget]), [["near", 3000], ["mid", 1500], ["crowd", 500]]);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("quarantine check rejects injected src/epic file, SHA tampering, and bad export-terms shim", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "humanoit-quarantine-"));
  try {
    makeSyntheticCleanroom(tmpDir);
    const clean = verifyCleanroomTree(tmpDir);
    assert.equal(clean.valid, true, `Expected synthetic cleanroom valid, got: ${clean.errors.join("; ")}`);
    assert.equal(probeCleanroomDeps(tmpDir).three, false);

    const epicFile = path.join(tmpDir, "src", "epic", "body_model.dna");
    fs.mkdirSync(path.dirname(epicFile), { recursive: true });
    fs.writeFileSync(epicFile, "FORBIDDEN_METAHUMAN_DNA", "utf8");

    const dirty = verifyCleanroomTree(tmpDir);
    assert.equal(dirty.valid, false);
    assert.ok(dirty.errors.some((e) => e.includes("QUARANTINE_PATH")));

    const proc = runBridge(["inspect-cleanroom", "--cleanroom-dir", tmpDir, "--no-wasm-probe"]);
    assert.equal(proc.status, 1);
    const report = JSON.parse(proc.stdout);
    assert.equal(report.valid, false);
    assert.equal(report.quarantine_clean, false);
    assert.ok(report.errors.some((e) => e.includes("QUARANTINE_PATH")));

    fs.rmSync(path.join(tmpDir, "src", "epic"), { recursive: true, force: true });
    const thumbFile = path.join(tmpDir, "public", "thumbs", "garments", "hoodie.webp");
    fs.mkdirSync(path.dirname(thumbFile), { recursive: true });
    fs.writeFileSync(thumbFile, "NON_MIT_THUMB", "utf8");
    const badThumb = verifyCleanroomTree(tmpDir);
    assert.equal(badThumb.valid, false);
    assert.ok(badThumb.errors.some((e) => e.includes("QUARANTINE_PATH")));
    fs.rmSync(path.join(tmpDir, "public"), { recursive: true, force: true });

    fs.writeFileSync(path.join(tmpDir, "src/hair-studio/export-terms.js"), "export function confirmHairExport(){ return window.dialogEpic(); }\n", "utf8");
    const badShim = verifyCleanroomTree(tmpDir);
    assert.equal(badShim.valid, false);
    assert.ok(badShim.errors.some((e) => e.includes("INVALID_SHIM") || e.includes("SHA256_MISMATCH")));
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("CLI argument validation and unhydrated dependency guard fail cleanly", () => {
  assert.throws(() => parseArgs(["adapt-body", "stray-positional"]), /Unexpected positional/);
  assert.throws(() => adaptCanonicalBody({}), /Invalid canonical_domain_v1\.json/);

  const badCmd = runBridge(["unknown-subcommand"]);
  assert.equal(badCmd.status, 1);
  assert.equal(JSON.parse(badCmd.stderr).ok, false);

  const missingArg = runBridge(["adapt-body", "--input", "only_input.json"]);
  assert.equal(missingArg.status, 1);
  assert.match(missingArg.stderr, /Missing required argument --out/);

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "humanoit-unhydrated-"));
  try {
    const cleanDir = path.join(tmpDir, "cleanroom");
    const workDir = path.join(tmpDir, "work");
    fs.mkdirSync(cleanDir, { recursive: true });
    fs.mkdirSync(workDir, { recursive: true });
    makeSyntheticCleanroom(cleanDir);
    const bodyPath = path.join(workDir, "body.json");
    const patPath = path.join(workDir, "pat.json");
    fs.writeFileSync(bodyPath, JSON.stringify(adaptCanonicalBody(makeSyntheticDomain("stylized_anime_vrm"))));
    fs.writeFileSync(patPath, JSON.stringify({ preset: "skirt" }));

    const fitProc = runBridge(["fit-pattern", "--cleanroom-dir", cleanDir, "--body", bodyPath, "--pattern", patPath, "--out", path.join(workDir, "out.glb")]);
    assert.equal(fitProc.status, 2, `Expected status 2, got ${fitProc.status}: ${fitProc.stderr}`);
    const fitErr = JSON.parse(fitProc.stderr);
    assert.equal(fitErr.code, "DEPS_NOT_HYDRATED");

    const faceProc = runBridge(["sample-face-motion", "--cleanroom-dir", cleanDir, "--frames", "12"]);
    assert.equal(faceProc.status, 2, `Expected status 2, got ${faceProc.status}: ${faceProc.stderr}`);
    assert.equal(JSON.parse(faceProc.stderr).code, "DEPS_NOT_HYDRATED");
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("live Node 24 WASM probe loads mesh_to_groom.js via inspect-cleanroom and exits 0 in < 10s", (t) => {
  const sourceDir = locateHumanoitSource();
  if (!sourceDir) {
    t.skip("Local scratch humanoit checkout not present (CI skip).");
    return;
  }
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "humanoit-live-wasm-"));
  try {
    const pyBin = process.platform === "win32" ? "python" : "python3";
    const ext = spawnSync(pyBin, [EXTRACT_SCRIPT, "extract", "--source", sourceDir, "--dest", tmpDir], {
      cwd: REPO_ROOT,
      encoding: "utf8",
      timeout: 30000,
    });
    assert.equal(ext.status, 0, `extract_humanoit_cleanroom.py failed: ${ext.stderr || ext.stdout}`);

    const t0 = performance.now();
    const proc = runBridge(["inspect-cleanroom", "--cleanroom-dir", tmpDir], 10000);
    const elapsedMs = performance.now() - t0;

    assert.equal(proc.signal, null, `inspect-cleanroom hung or timed out (${elapsedMs.toFixed(0)}ms)`);
    assert.equal(proc.status, 0, `inspect-cleanroom failed: ${proc.stderr || proc.stdout}`);
    assert.ok(elapsedMs < 10000, `Expected < 10000ms exit, got ${elapsedMs.toFixed(1)}ms`);

    const report = JSON.parse(proc.stdout);
    assert.equal(report.valid, true);
    assert.equal(report.upstream_commit, "29ef3b4d429ff6211194d36fe369158e784d0e1c");
    assert.equal(report.quarantine_clean, true);
    assert.equal(report.wasm_hair_solver.present, true);
    assert.equal(report.wasm_hair_solver.loaded, true);
    assert.equal(report.wasm_hair_solver.has_mtg_wasm_solve, true);
    assert.equal(report.wasm_hair_solver.gpu_physics_layout, 1);

    const srcNm = path.join(sourceDir, "node_modules");
    if (fs.existsSync(path.join(srcNm, "three", "build")) && fs.existsSync(path.join(srcNm, "three-mesh-bvh"))) {
      const dstNm = path.join(tmpDir, "humanoit-bridge", "node_modules");
      fs.mkdirSync(path.join(dstNm, "three"), { recursive: true });
      fs.copyFileSync(path.join(srcNm, "three", "package.json"), path.join(dstNm, "three", "package.json"));
      fs.cpSync(path.join(srcNm, "three", "build"), path.join(dstNm, "three", "build"), { recursive: true });
      fs.cpSync(path.join(srcNm, "three-mesh-bvh"), path.join(dstNm, "three-mesh-bvh"), { recursive: true });

      const faceOut = path.join(tmpDir, "face.json");
      const faceRun = runBridge(["sample-face-motion", "--cleanroom-dir", tmpDir, "--frames", "24", "--out", faceOut], 15000);
      assert.equal(faceRun.status, 0, `sample-face-motion failed: ${faceRun.stderr || faceRun.stdout}`);
      const faceSummary = JSON.parse(faceRun.stdout);
      assert.equal(faceSummary.ok, true);
      assert.equal(faceSummary.channel_count, 24);
      assert.equal(faceSummary.iris_bytes, 512 * 512 * 7);
      assert.equal(faceSummary.lip_bytes, 512 * 256);

      const exportCheck = spawnSync(process.execPath, [
        "--input-type=module", "-e",
        "import { createRequire, registerHooks } from 'node:module'; import path from 'node:path'; import { pathToFileURL } from 'node:url'; import assert from 'node:assert/strict'; " +
        "const d = process.argv[1]; const req = createRequire(path.join(d, 'humanoit-bridge/package.json')); " +
        "const map = new Map([['three', pathToFileURL(req.resolve('three')).href], ['three-mesh-bvh', pathToFileURL(req.resolve('three-mesh-bvh')).href]]); " +
        "registerHooks({ resolve(spec, ctx, next) { const hit = map.get(spec); if (hit) return { url: hit, shortCircuit: true }; return next(spec, ctx); } }); " +
        "const mod = await import(pathToFileURL(path.join(d, 'src/clothing/export.js')).href); " +
        "assert.equal(typeof mod.garmentBinder, 'function'); assert.equal(typeof mod.importBinder, 'function'); assert.equal(typeof mod.refineExportSurface, 'function');",
        tmpDir,
      ], { encoding: "utf8", timeout: 10000 });
      assert.equal(exportCheck.status, 0, `Sanitized export.js import failed: ${exportCheck.stderr || exportCheck.stdout}`);
    }

    const injected = path.join(tmpDir, "src", "epic", "injected_probe.js");
    fs.mkdirSync(path.dirname(injected), { recursive: true });
    fs.writeFileSync(injected, "export const forbidden = true;\n", "utf8");
    const blocked = runBridge(["inspect-cleanroom", "--cleanroom-dir", tmpDir, "--no-wasm-probe"], 10000);
    assert.equal(blocked.status, 1);
    const blockedReport = JSON.parse(blocked.stdout);
    assert.equal(blockedReport.valid, false);
    assert.ok(blockedReport.errors.some((e) => e.includes("QUARANTINE_PATH")));
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
