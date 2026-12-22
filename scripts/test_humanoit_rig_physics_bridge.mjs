import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  bakeHairGame,
  compactGlbFile,
  evalSoftTissue,
  inspectV11,
  reduceRigLod,
  runCli,
  solveIk,
} from "./humanoit_rig_physics_bridge.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const EXTRACTOR_PY = fs.existsSync(path.join(HERE, "extract_humanoit_cleanroom.py"))
  ? path.join(HERE, "extract_humanoit_cleanroom.py")
  : path.resolve(HERE, "../scripts/extract_humanoit_cleanroom.py");

const DEFAULT_SCRATCH_HUMANOIT =
  "C:\\Users\\nicho\\.t3\\userdata\\providers\\antigravity\\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\\antigravity-acp\\brain\\c764d3ef-d0e6-48f9-b924-87c6b4292348\\scratch\\humanoit";

function locateHumanoitSource() {
  const envDir = process.env.HUMANOIT_SOURCE_DIR;
  if (envDir && fs.existsSync(envDir)) return envDir;
  if (fs.existsSync(DEFAULT_SCRATCH_HUMANOIT)) return DEFAULT_SCRATCH_HUMANOIT;
  return null;
}

function buildDenseMorphGlb(writeGlbFn) {
  const vertCount = 128;
  const pos = new Float32Array(vertCount * 3);
  const morph = new Float32Array(vertCount * 3);
  for (let i = 0; i < vertCount; i++) {
    pos[3 * i] = (i % 16) * 0.05;
    pos[3 * i + 1] = Math.floor(i / 16) * 0.05;
    pos[3 * i + 2] = 0;
  }
  morph[3] = 0.012;
  morph[4] = 0.008;
  morph[5] = -0.004;
  const idx = new Uint16Array([0, 1, 2, 2, 1, 3]);
  const parts = [new Uint8Array(pos.buffer), new Uint8Array(morph.buffer), new Uint8Array(idx.buffer)];
  const align4 = (n) => Math.ceil(n / 4) * 4;
  let off = 0;
  const views = [];
  const offsets = [];
  for (const p of parts) {
    offsets.push(off);
    views.push({ buffer: 0, byteOffset: off, byteLength: p.byteLength });
    off += align4(p.byteLength);
  }
  const bin = new Uint8Array(off);
  parts.forEach((p, i) => bin.set(p, offsets[i]));
  const json = {
    asset: { version: "2.0", generator: "synthetic-morph-test" },
    scene: 0,
    scenes: [{ nodes: [0] }],
    nodes: [{ name: "Head", mesh: 0 }],
    meshes: [{
      name: "HeadMesh",
      primitives: [{ attributes: { POSITION: 0 }, targets: [{ POSITION: 1 }], indices: 2 }],
    }],
    buffers: [{ byteLength: off }],
    bufferViews: views,
    accessors: [
      { bufferView: 0, componentType: 5126, count: vertCount, type: "VEC3", min: [0, 0, 0], max: [0.75, 0.35, 0] },
      { bufferView: 1, componentType: 5126, count: vertCount, type: "VEC3", min: [0, 0, -0.004], max: [0.012, 0.008, 0] },
      { bufferView: 2, componentType: 5123, count: idx.length, type: "SCALAR" },
    ],
  };
  return writeGlbFn(json, bin);
}

function buildCanonical56Rig() {
  const bonePairs = [
    ["root", null], ["hips", "root"], ["spine", "hips"], ["chest", "spine"], ["upperChest", "chest"],
    ["neck", "upperChest"], ["head", "neck"], ["jaw", "head"], ["leftEye", "head"], ["rightEye", "head"],
    ["leftShoulder", "upperChest"], ["leftUpperArm", "leftShoulder"], ["leftLowerArm", "leftUpperArm"], ["leftHand", "leftLowerArm"],
    ["rightShoulder", "upperChest"], ["rightUpperArm", "rightShoulder"], ["rightLowerArm", "rightUpperArm"], ["rightHand", "rightLowerArm"],
    ["leftUpperLeg", "hips"], ["leftLowerLeg", "leftUpperLeg"], ["leftFoot", "leftLowerLeg"], ["leftToes", "leftFoot"],
    ["rightUpperLeg", "hips"], ["rightLowerLeg", "rightUpperLeg"], ["rightFoot", "rightLowerLeg"], ["rightToes", "rightFoot"],
  ];
  for (const side of ["left", "right"]) {
    for (const digit of ["Thumb", "Index", "Middle", "Ring", "Little"]) {
      const hand = `${side}Hand`;
      bonePairs.push([`${side}${digit}Proximal`, hand]);
      bonePairs.push([`${side}${digit}Intermediate`, `${side}${digit}Proximal`]);
      bonePairs.push([`${side}${digit}Distal`, `${side}${digit}Intermediate`]);
    }
  }
  const bones = bonePairs.map(([name, parent]) => ({ name, parent }));
  const skinIndices = [
    26, 27, 28, 13,
    18, 19, 20, 21,
    6, 7, 8, 9,
  ];
  const skinWeights = [
    0.4, 0.3, 0.2, 0.1,
    0.25, 0.25, 0.25, 0.25,
    0.5, 0.2, 0.15, 0.15,
  ];
  return {
    schema: "canonical_56_plus_8",
    bones,
    vertices: { skinIndices, skinWeights },
    attachments: [
      { name: "RingProp", bone: "leftRingDistal" },
      { name: "EarringProp", bone: "jaw" },
    ],
  };
}

let tmpRoot = null;
let cleanroomDir = null;

test.before(() => {
  const source = locateHumanoitSource();
  if (!source) return;
  tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "humanoit-v11-bridge-"));
  cleanroomDir = path.join(tmpRoot, "humanoit-cleanroom");
  execFileSync("python", [EXTRACTOR_PY, "extract", "--source", source, "--dest", cleanroomDir], { stdio: "pipe" });
});

test.after(() => {
  if (tmpRoot && fs.existsSync(tmpRoot)) fs.rmSync(tmpRoot, { recursive: true, force: true });
});

test("CLI --help exits 0 and prints supported subcommands", async () => {
  const out = execFileSync(process.execPath, [path.join(HERE, "humanoit_rig_physics_bridge.mjs"), "--help"], { encoding: "utf8" });
  const parsed = JSON.parse(out);
  for (const cmd of ["inspect-v11", "compact-glb", "reduce-rig", "collapse-lod-rig", "solve-ik", "eval-soft-tissue", "solve-dynamics", "bake-hair-game"]) {
    assert.ok(parsed.commands.includes(cmd), `Missing command ${cmd} in --help`);
  }
  assert.equal(await runCli(["--help"]), 0);
});

test("inspect-v11 validates v1.1 clean-room extraction and rejects poisoned files", (t) => {
  if (!cleanroomDir) return t.skip("Cloned azakhary/humanoit source not present");
  const okRes = inspectV11(cleanroomDir);
  assert.equal(okRes.valid, true, `inspectV11 errors: ${okRes.errors.join("; ")}`);
  assert.equal(okRes.excluded_tainted_absent, true);
  assert.equal(okRes.required_modules["src/rig/sparse.js"], true);
  assert.equal(okRes.required_modules["src/dynamics/plantar.js"], true);
  assert.equal(okRes.required_modules["src/hair-studio/lock-curl.js"], true);

  const poisonDir = path.join(tmpRoot, "poisoned");
  fs.cpSync(cleanroomDir, poisonDir, { recursive: true });
  fs.mkdirSync(path.join(poisonDir, "src/posing"), { recursive: true });
  fs.writeFileSync(path.join(poisonDir, "src/posing/solver-data.js"), "export const bad = 1;\n");
  const badRes = inspectV11(poisonDir);
  assert.equal(badRes.valid, false);
  assert.ok(badRes.errors.some((e) => e.includes("QUARANTINE_PATH") || e.includes("TAINTED_MODULE_PRESENT")));
});

test("compact-glb converts dense morph targets into glTF 2.0 sparse accessors via src/rig/sparse.js", async (t) => {
  if (!cleanroomDir) return t.skip("Cloned azakhary/humanoit source not present");
  const { writeGlb } = await import(`file:///${path.join(cleanroomDir, "src/rig/sparse.js").replace(/\\/g, "/")}`);
  const inGlb = path.join(tmpRoot, "dense_morph.glb");
  const outGlb = path.join(tmpRoot, "compact_morph.glb");
  fs.writeFileSync(inGlb, buildDenseMorphGlb(writeGlb));

  const res = await compactGlbFile(cleanroomDir, inGlb, outGlb);
  assert.equal(res.ok, true);
  assert.equal(res.sparse_accessors, 1);
  assert.ok(res.out_bytes < res.in_bytes, `Expected compacted GLB (${res.out_bytes}) < input (${res.in_bytes})`);
  assert.ok(fs.existsSync(outGlb));
});

test("reduce-rig / collapse-lod-rig collapses canonical_56_plus_8 into lod1/lod2/lod3 with reparented attachments", async (t) => {
  if (!cleanroomDir) return t.skip("Cloned azakhary/humanoit source not present");
  const rigPath = path.join(tmpRoot, "canonical56.json");
  fs.writeFileSync(rigPath, JSON.stringify(buildCanonical56Rig(), null, 2));

  for (const [lod, budget] of [["lod1", 32], ["lod2", 20], ["lod3", 12]]) {
    const outPath = path.join(tmpRoot, `rig_${lod}.json`);
    const res = await reduceRigLod(cleanroomDir, rigPath, lod, outPath);
    assert.equal(res.ok, true);
    assert.equal(res.kept_bone_count, budget);
    assert.equal(res.collapsed_bone_count, 56 - budget);
    const ring = res.attachments.find((a) => a.name === "RingProp");
    assert.equal(ring.reparented, true);
    assert.equal(ring.preserve_world_transform, true);
    for (let v = 0; v < res.vertices.skinWeights.length; v += 4) {
      const sum = res.vertices.skinWeights.slice(v, v + 4).reduce((a, b) => a + b, 0);
      assert.ok(Math.abs(sum - 1) < 1e-4, `Expected normalized weights at vertex ${v / 4}, got ${sum}`);
    }
  }
});

test("solve-ik solves two-link limb IK with reach clamp and paired-joint mirror", async (t) => {
  if (!cleanroomDir) return t.skip("Cloned azakhary/humanoit source not present");
  const specPath = path.join(tmpRoot, "ik_spec.json");
  const outPath = path.join(tmpRoot, "ik_out.json");
  fs.writeFileSync(specPath, JSON.stringify({
    chains: [{
      chain_id: "left_leg",
      joints: ["thigh_l", "calf_l", "foot_l"],
      hip: [0.09, 0.92, 0.0],
      knee: [0.09, 0.49, 0.01],
      ankle: [0.09, 0.08, 0.0],
      target: [0.09, 0.24, 0.22],
      pole: [0, 0, 1],
      mirror: true,
    }],
  }, null, 2));

  const res = await solveIk(cleanroomDir, specPath, outPath);
  assert.equal(res.ok, true);
  assert.equal(res.solved_chains.length, 2);
  assert.ok(res.solved_chains[0].knee_bend_deg > 10);
  assert.ok(res.solved_chains[0].residual_m < 1e-4);
  assert.deepEqual(res.solved_chains[1].joints, ["thigh_r", "calf_r", "foot_r"]);
});

test("eval-soft-tissue executes clean-room plantar, toe-spring, and pressure evaluation", async (t) => {
  if (!cleanroomDir) return t.skip("Cloned azakhary/humanoit source not present");
  const specPath = path.join(tmpRoot, "dynamics_spec.json");
  const outPath = path.join(tmpRoot, "dynamics_out.json");
  fs.writeFileSync(specPath, JSON.stringify({
    load: 0.6,
    gap: 0.0002,
    band: { width_mm: 20, depth_mm: 5, compliance: 1.0, radius_m: 0.085 },
  }, null, 2));

  const res = await evalSoftTissue(cleanroomDir, specPath, outPath);
  assert.equal(res.ok, true);
  assert.ok(res.heel_sink_m > 0);
  assert.ok(res.band_peak_m > 0);
  assert.equal(res.toe_curls_deg.length, 5);
  assert.ok(res.toe_curls_deg.some((deg) => deg > 0));
});

test("bake-hair-game executes balance-pins and emits LOD hair rig with *_Tip bones", async (t) => {
  if (!cleanroomDir) return t.skip("Cloned azakhary/humanoit source not present");
  for (const [lod, dynBones, tipBones] of [["near", 15, 5], ["mid", 4, 2], ["crowd", 0, 0]]) {
    const hairPath = path.join(tmpRoot, `hair_${lod}.json`);
    const outPath = path.join(tmpRoot, `hair_${lod}_out.json`);
    fs.writeFileSync(hairPath, JSON.stringify({ lod, curl_preset: "ringlets", guide_count: 8 }, null, 2));
    const res = await bakeHairGame(cleanroomDir, hairPath, outPath);
    assert.equal(res.ok, true);
    assert.equal(res.dynamic_bone_count, dynBones);
    assert.equal(res.tip_bone_count, tipBones);
    assert.equal(res.tip_bones_compatible, true);
    assert.ok(res.pin_hits > 0);
  }
});
