#!/usr/bin/env node
import crypto from "node:crypto";
import fs from "node:fs";
import { createRequire, registerHooks } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const SCHEMA_VERSION = "1.0.0";
export const DEFAULT_CLEANROOM_DIR = "tools/3d-pipeline/humanoit-cleanroom";
export const MANIFEST_FILENAME = "cleanroom_manifest.sha256.json";
export const GAUGES_VERTEX_OFFSET = 24049;
export const ALLOWED_LICENSES = new Set(["MIT", "Apache-2.0"]);
export const OPTIONAL_PACKAGES = ["three", "three-mesh-bvh", "fflate", "meshoptimizer"];
export const HAIR_LOD_SPECS = [
  { id: "near", minHeadPixels: 180, budget: 3000, textureSize: 1024 },
  { id: "mid", minHeadPixels: 65, budget: 1500, textureSize: 512 },
  { id: "crowd", minHeadPixels: 0, budget: 500, textureSize: 128 },
];
export const HUMANOIT_JOINTS_28 = [
  "root", "pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "neck_02", "head",
  "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l", "thigh_l", "calf_l", "calf_twist_01_l", "foot_l", "ball_l",
  "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r", "thigh_r", "calf_r", "calf_twist_01_r", "foot_r", "ball_r",
];

const FORBIDDEN_RES = [
  /(?:^|[/\\])(?:src|runtime)[/\\]epic(?:[/\\]|$)|(?:^|[/\\])epic-grooms\.js$/i,
  /(?:body_model|skm_face)\.dna|pa_metahuman_arkit_mapping\.uasset|(?:^|[^a-z0-9])(?:oodle|oo2core)(?:$|[^a-z0-9])/i,
  /safe[-_\s]?hair|usc[-_\s]?hairsalon|jonathandinu[/\\]face[-_\s]?parsing|nedo[-_\s]?blender/i,
  /addons[/\\](?:stockings|textiles)|wazi_normal_tension|stocking-pack\.js|textile-pack\.js|sora[\s_-]*05|shadow[\s_-]*blonde|footsie[\s_-]*2|lexi[\s_-]*v1|public[/\\]thumbs[/\\]/i,
];
const TEXT_EXTS = new Set([".js", ".mjs", ".cjs", ".ts", ".tsx", ".json", ".html", ".css", ".txt"]);
const hookedDirs = new Set();
const sha256File = (p) => crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
const importAbs = (p) => import(pathToFileURL(p).href);
const writeJson = (p, data, pretty = true) => { fs.mkdirSync(path.dirname(path.resolve(p)), { recursive: true }); fs.writeFileSync(p, JSON.stringify(data, null, pretty ? 2 : 0) + "\n"); };

function walkFiles(rootDir, baseDir = rootDir, out = []) {
  for (const e of fs.readdirSync(rootDir, { withFileTypes: true })) {
    const full = path.join(rootDir, e.name), rel = path.relative(baseDir, full).replace(/\\/g, "/");
    if (e.isDirectory() && !(e.name === "node_modules" && (rel === "node_modules" || rel === "humanoit-bridge/node_modules"))) walkFiles(full, baseDir, out);
    else if (e.isFile()) out.push({ rel, full });
  }
  return out;
}

export function verifyCleanroomTree(cleanroomDir) {
  const absDir = path.resolve(cleanroomDir), errors = [], manifestPath = path.join(absDir, MANIFEST_FILENAME);
  if (!fs.existsSync(absDir) || !fs.statSync(absDir).isDirectory()) return { valid: false, cleanroom_dir: absDir, errors: [`Missing clean-room directory: ${absDir}`], manifest_files: 0, upstream_commit: null };
  if (!fs.existsSync(manifestPath)) return { valid: false, cleanroom_dir: absDir, errors: [`Missing ${MANIFEST_FILENAME} under ${absDir}`], manifest_files: 0, upstream_commit: null };
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  const expected = new Map((manifest.files || []).map((r) => [String(r.path), r]));
  const metaAllowed = new Set([MANIFEST_FILENAME, "humanoit-cleanroom.spdx3.json", "humanoit-bridge/package-lock.json"]);
  const disk = new Map();
  for (const { rel, full } of walkFiles(absDir)) {
    disk.set(rel, full);
    if (metaAllowed.has(rel)) continue;
    for (const pat of FORBIDDEN_RES) if (pat.test(rel)) errors.push(`QUARANTINE_PATH: forbidden file '${rel}'`);
    if (!expected.has(rel)) errors.push(`UNEXPECTED_FILE: '${rel}' is outside clean-room manifest`);
  }
  for (const [rel, rec] of expected.entries()) {
    if (!ALLOWED_LICENSES.has(String(rec.spdx_license || ""))) errors.push(`DISALLOWED_LICENSE: '${rel}' has '${rec.spdx_license}'`);
    const full = disk.get(rel);
    if (!full) { errors.push(`MISSING_FILE: '${rel}'`); continue; }
    const actualSha = sha256File(full);
    if (actualSha !== rec.sha256) errors.push(`SHA256_MISMATCH: '${rel}' expected ${rec.sha256} got ${actualSha}`);
    if (TEXT_EXTS.has(path.extname(rel).toLowerCase()) && !/license|notice/i.test(rel)) {
      const text = fs.readFileSync(full, "utf8");
      for (const pat of FORBIDDEN_RES) if (pat.test(text)) errors.push(`QUARANTINE_REF: forbidden reference in '${rel}'`);
    }
  }
  const termsPath = path.join(absDir, "src/hair-studio/export-terms.js");
  if (!fs.existsSync(termsPath)) errors.push("MISSING_SHIM: src/hair-studio/export-terms.js");
  else if (/epic|dialog/i.test(fs.readFileSync(termsPath, "utf8"))) errors.push("INVALID_SHIM: src/hair-studio/export-terms.js contains epic or dialog");
  return { valid: errors.length === 0, cleanroom_dir: absDir, errors, manifest_files: expected.size, upstream_commit: manifest.upstream_commit || null };
}

export function probeCleanroomDeps(cleanroomDir) {
  const absDir = path.resolve(cleanroomDir), anchors = [path.join(absDir, "humanoit-bridge/package.json"), path.join(absDir, "package.json")], deps = {};
  for (const pkg of OPTIONAL_PACKAGES) {
    deps[pkg] = anchors.some((a) => {
      if (!fs.existsSync(a)) return false;
      try { return path.resolve(createRequire(a).resolve(pkg)).toLowerCase().startsWith(absDir.toLowerCase()); } catch { return false; }
    });
  }
  return deps;
}

function registerCleanroomHook(cleanroomDir) {
  const absDir = path.resolve(cleanroomDir), anchor = path.join(absDir, "humanoit-bridge/package.json");
  if (hookedDirs.has(absDir) || !fs.existsSync(anchor)) return;
  const req = createRequire(anchor), pkgSet = new Set(OPTIONAL_PACKAGES);
  registerHooks({
    resolve(specifier, context, nextResolve) {
      const rootPkg = specifier.startsWith("@") ? specifier.split("/").slice(0, 2).join("/") : specifier.split("/")[0];
      if (pkgSet.has(rootPkg)) {
        try {
          const resolved = req.resolve(specifier);
          if (path.resolve(resolved).toLowerCase().startsWith(absDir.toLowerCase())) return { url: pathToFileURL(resolved).href, shortCircuit: true };
        } catch {}
      }
      return nextResolve(specifier, context);
    },
  });
  hookedDirs.add(absDir);
}

async function loadHairSolverWasm(cleanroomDir) {
  const solverDir = path.join(path.resolve(cleanroomDir), "public/hair-solver");
  const jsPath = path.join(solverDir, "mesh_to_groom.js"), wasmPath = path.join(solverDir, "mesh_to_groom.wasm");
  if (!fs.existsSync(jsPath) || !fs.existsSync(wasmPath)) return { present: false, loaded: false, has_mtg_wasm_solve: false, gpu_physics_layout: 0, module: null };
  const mod = await (await importAbs(jsPath)).default({ locateFile: (file) => path.join(solverDir, file) });
  return { present: true, loaded: true, has_mtg_wasm_solve: typeof mod?._mtg_wasm_solve === "function", gpu_physics_layout: typeof mod?._mtg_wasm_gpu_physics_layout === "function" ? mod._mtg_wasm_gpu_physics_layout() : 0, module: mod };
}

export function inspectCleanroom(cleanroomDir, options = {}) {
  return (async () => {
    const check = verifyCleanroomTree(cleanroomDir), deps = probeCleanroomDeps(cleanroomDir);
    let wasm = { present: false, loaded: false, has_mtg_wasm_solve: false, gpu_physics_layout: 0 };
    if (check.valid && options.probeWasm !== false) {
      try { const { present, loaded, has_mtg_wasm_solve, gpu_physics_layout } = await loadHairSolverWasm(cleanroomDir); wasm = { present, loaded, has_mtg_wasm_solve, gpu_physics_layout }; }
      catch (err) { check.errors.push(`WASM_PROBE_FAILED: ${err instanceof Error ? err.message : String(err)}`); }
    }
    const valid = check.valid && (options.probeWasm === false || wasm.has_mtg_wasm_solve);
    return { schema_version: SCHEMA_VERSION, valid, cleanroom_dir: check.cleanroom_dir, upstream_commit: check.upstream_commit, manifest_files: check.manifest_files, quarantine_clean: check.errors.length === 0, errors: check.errors, wasm_hair_solver: wasm, optional_deps: deps, hydrated: OPTIONAL_PACKAGES.every((k) => deps[k]), node_version: process.version };
  })();
}

function readGlbBasic(glbPath) {
  const buf = fs.readFileSync(glbPath), dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  if (dv.getUint32(0, true) !== 0x46546c67 || dv.getUint32(4, true) !== 2) throw new Error(`Invalid GLB: ${glbPath}`);
  const jsonLen = dv.getUint32(12, true), json = JSON.parse(new TextDecoder().decode(buf.subarray(20, 20 + jsonLen)));
  const binStart = 28 + jsonLen, bin = buf.subarray(binStart, binStart + dv.getUint32(20 + jsonLen, true));
  const readAcc = (idx) => {
    const a = json.accessors[idx], v = json.bufferViews[a.bufferView], off = bin.byteOffset + (v.byteOffset || 0) + (a.byteOffset || 0);
    const len = a.count * (a.type === "VEC3" ? 3 : a.type === "VEC2" ? 2 : a.type === "VEC4" ? 4 : 1);
    return a.componentType === 5126 ? new Float32Array(bin.buffer, off, len) : a.componentType === 5125 ? new Uint32Array(bin.buffer, off, len) : a.componentType === 5123 ? new Uint16Array(bin.buffer, off, len) : new Uint8Array(bin.buffer, off, len);
  };
  const prim = json.meshes[0].primitives[0];
  return {
    positions: Float32Array.from(readAcc(prim.attributes.POSITION)),
    normals: prim.attributes.NORMAL != null ? Float32Array.from(readAcc(prim.attributes.NORMAL)) : null,
    uvs: prim.attributes.TEXCOORD_0 != null ? Float32Array.from(readAcc(prim.attributes.TEXCOORD_0)) : null,
    indices: prim.indices != null ? Uint32Array.from(readAcc(prim.indices)) : Uint32Array.from({ length: json.accessors[prim.attributes.POSITION].count }, (_, i) => i),
  };
}

function packGlbWithWriter(positions, indices, extra, writeGlbFn) {
  const align4 = (n) => Math.ceil(n / 4) * 4, parts = [], bufferViews = [], accessors = [];
  let offset = 0;
  const pushBuf = (typed, componentType, type, target, withBounds = false) => {
    const bytes = new Uint8Array(typed.buffer, typed.byteOffset, typed.byteLength), bvIdx = bufferViews.length;
    bufferViews.push(target ? { buffer: 0, byteOffset: offset, byteLength: bytes.byteLength, target } : { buffer: 0, byteOffset: offset, byteLength: bytes.byteLength });
    parts.push({ offset, bytes }); offset += align4(bytes.byteLength);
    const comps = type === "VEC3" ? 3 : type === "VEC2" ? 2 : type === "VEC4" ? 4 : type === "MAT4" ? 16 : 1;
    const acc = { bufferView: bvIdx, componentType, count: typed.length / comps, type };
    if (withBounds && comps === 3) {
      const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
      for (let i = 0; i < typed.length; i += 3) for (let c = 0; c < 3; c++) { mn[c] = Math.min(mn[c], typed[i + c]); mx[c] = Math.max(mx[c], typed[i + c]); }
      acc.min = mn; acc.max = mx;
    }
    accessors.push(acc); return accessors.length - 1;
  };
  const attributes = { POSITION: pushBuf(Float32Array.from(positions), 5126, "VEC3", 34962, true) };
  const idxAcc = pushBuf(Uint32Array.from(indices), 5125, "SCALAR", 34963);
  if (extra.normals) attributes.NORMAL = pushBuf(Float32Array.from(extra.normals), 5126, "VEC3", 34962);
  if (extra.uvs) attributes.TEXCOORD_0 = pushBuf(Float32Array.from(extra.uvs), 5126, "VEC2", 34962);
  if (extra.joints0) attributes.JOINTS_0 = pushBuf(Uint16Array.from(extra.joints0), 5123, "VEC4", 34962);
  if (extra.weights0) attributes.WEIGHTS_0 = pushBuf(Float32Array.from(extra.weights0), 5126, "VEC4", 34962);
  const nodes = [{ name: extra.name || "Garment", mesh: 0 }];
  const json = { asset: { version: "2.0", generator: "humanoit_cleanroom_bridge" }, scene: 0, scenes: [{ nodes: [0] }], nodes, meshes: [{ name: extra.name || "Garment", primitives: [{ attributes, indices: idxAcc }] }], buffers: [{ byteLength: offset }], bufferViews, accessors };
  if (extra.jointNames && extra.jointPositions) {
    const ibm = new Float32Array(extra.jointNames.length * 16), jointNodeIds = [];
    for (let j = 0; j < extra.jointNames.length; j++) {
      const tx = extra.jointPositions[3 * j], ty = extra.jointPositions[3 * j + 1], tz = extra.jointPositions[3 * j + 2];
      ibm.set([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -tx, -ty, -tz, 1], 16 * j);
      jointNodeIds.push(nodes.length); nodes.push({ name: extra.jointNames[j], translation: [tx, ty, tz] });
    }
    json.skins = [{ name: "Humanoit28Skin", inverseBindMatrices: pushBuf(ibm, 5126, "MAT4"), joints: jointNodeIds }];
    json.buffers[0].byteLength = offset; nodes[0].skin = 0; json.scenes[0].nodes = [0, ...jointNodeIds];
  }
  const bin = new Uint8Array(offset);
  for (const p of parts) bin.set(p.bytes, p.offset);
  return writeGlbFn(json, bin);
}

function mapCanonicalJoints(domain) {
  const byName = new Map((domain.armature?.bones || []).map((b) => [b.name, b]));
  const pt = (name, tail = false) => { const v = byName.get(name)?.[tail ? "tail" : "head"] || [0, 0, 0]; return [v[0], v[2], -v[1]]; };
  const mid = (a, b) => [0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]), 0.5 * (a[2] + b[2])];
  const joints = [], rotations = [], push = (xyz) => { joints.push(+xyz[0].toFixed(5), +xyz[1].toFixed(5), +xyz[2].toFixed(5)); rotations.push(0, 0, 0, 1); };
  push(pt("root")); push(pt("hips")); push(pt("spine")); push(mid(pt("spine"), pt("chest"))); push(pt("chest"));
  push(mid(pt("chest"), pt("upperChest"))); push(pt("upperChest")); push(pt("neck")); push(mid(pt("neck"), pt("head"))); push(pt("head"));
  for (const s of ["left", "right"]) {
    push(pt(`${s}Shoulder`)); push(pt(`${s}UpperArm`)); push(pt(`${s}LowerArm`)); push(pt(`${s}Hand`));
    push(pt(`${s}UpperLeg`)); push(pt(`${s}LowerLeg`)); push(pt(`${s}LowerLegTwist`)); push(pt(`${s}Foot`)); push(pt(`${s}Toes`));
  }
  return { joints, rotations, headTopY: pt("head", true)[1] };
}

function buildGaugePrefix(headY, crownY) {
  const parkY = Math.max(1.62, crownY + 0.05), pins = new Array(GAUGES_VERTEX_OFFSET * 3);
  for (let i = 0; i < GAUGES_VERTEX_OFFSET; i++) { pins[3 * i] = 0; pins[3 * i + 1] = parkY; pins[3 * i + 2] = 0; }
  const set = (slot, x, y, z) => { pins[3 * slot] = +x.toFixed(5); pins[3 * slot + 1] = +(headY + y).toFixed(5); pins[3 * slot + 2] = +z.toFixed(5); };
  set(0, 0, Math.max(0.14, crownY - headY), 0);
  for (let i = 0; i < 96; i++) { const a = (i * Math.PI) / 48; set(1 + i, 0.078 * Math.sin(a), 0.084, 0.098 * Math.cos(a) - 0.004); }
  for (const [s, x, y, z] of [[9958, 0.068, 0.047, 0.014], [15954, -0.068, 0.047, 0.014], [2949, 0, 0.055, 0.086], [2970, 0, 0.024, 0.086], [3891, 0.031, 0.035, 0.084], [820, -0.031, 0.035, 0.084], [9921, 0.0665, 0.028, 0.044], [15919, -0.0665, 0.028, 0.044], [2935, 0, 0.034, 0.098], [8143, 0.076, 0.045, -0.008], [14121, -0.076, 0.045, -0.008], [22111, 0.072, 0.042, 0.009], [19098, -0.072, 0.042, 0.009]]) set(s, x, y, z);
  return pins;
}

function synthesizeProxyBody(h, waistY, sw) {
  const verts = [], tris = [], nSeg = 16;
  const rows = [[0.24 * h, 0.135, 0.085], [0.495 * h, 0.148, 0.092], [waistY, 0.118, 0.078], [0.68 * h, 0.142, 0.092], [0.79 * h, Math.min(0.18, sw * 0.92), 0.082], [0.84 * h, 0.055, 0.055]];
  let waistStart = 0;
  for (let r = 0; r < rows.length; r++) {
    const [y, rx, rz] = rows[r];
    if (r === 2) waistStart = verts.length / 3;
    for (let i = 0; i < nSeg; i++) { const a = (i * 2 * Math.PI) / nSeg; verts.push(+(rx * Math.sin(a)).toFixed(5), +y.toFixed(5), +(rz * Math.cos(a)).toFixed(5)); }
    if (r > 0) for (let i = 0; i < nSeg; i++) { const j = (i + 1) % nSeg, a = (r - 1) * nSeg + i, b = (r - 1) * nSeg + j, c = r * nSeg + j, d = r * nSeg + i; tris.push(a, b, c, a, c, d); }
  }
  return { verts, tris, waistLoop: Array.from({ length: nSeg }, (_, i) => waistStart + i) };
}

export function adaptCanonicalBody(domain, inputPath = null) {
  if (!domain?.archetype || !Array.isArray(domain?.armature?.bones) || !domain?.humanoit_adapter?.body) {
    throw new Error("Invalid canonical_domain_v1.json: missing archetype, armature.bones, or humanoit_adapter.body");
  }
  const { joints, rotations, headTopY } = mapCanonicalJoints(domain);
  const h = Math.max(1.2, domain.canonical_cage_v1?.bbox_max?.[2] || headTopY || (domain.archetype === "realistic_mhr" ? 1.75 : 1.62));
  const waistY = domain.humanoit_adapter.body.anchor?.waist_z || 0.595 * h, headY = joints[28], sw = Math.abs(joints[33]) || (domain.archetype === "realistic_mhr" ? 0.205 : 0.175);
  const siblingGlb = inputPath && domain.artifacts?.glb ? path.join(path.dirname(path.resolve(inputPath)), domain.artifacts.glb) : null;
  let rawVerts, rawTris, waistLocal;
  if (siblingGlb && fs.existsSync(siblingGlb)) {
    const glb = readGlbBasic(siblingGlb);
    rawVerts = Array.from(glb.positions); rawTris = Array.from(glb.indices); waistLocal = domain.humanoit_adapter.body.waist_loop_indices || [];
  } else {
    ({ verts: rawVerts, tris: rawTris, waistLoop: waistLocal } = synthesizeProxyBody(h, waistY, sw));
  }
  const bodyVertCount = rawVerts.length / 3, totalVerts = GAUGES_VERTEX_OFFSET + bodyVertCount;
  const positions = buildGaugePrefix(headY, h).concat(rawVerts), triangles = rawTris.map((idx) => idx + GAUGES_VERTEX_OFFSET);
  const regions = { bicep: new Array(totalVerts).fill(0), forearm: new Array(totalVerts).fill(0), hand: new Array(totalVerts).fill(0), arms: new Array(totalVerts).fill(0) };
  const skinIndices = new Array(totalVerts * 4).fill(0), skinWeights = new Array(totalVerts * 4).fill(0);
  for (let i = 0; i < GAUGES_VERTEX_OFFSET; i++) { skinIndices[4 * i] = 9; skinWeights[4 * i] = 1; }
  for (let i = 0; i < bodyVertCount; i++) {
    const vi = GAUGES_VERTEX_OFFSET + i, x = positions[3 * vi], y = positions[3 * vi + 1], z = positions[3 * vi + 2], ax = Math.abs(x);
    if (ax > sw * 0.92 && y >= 0.45 * h && y < 0.86 * h) {
      regions.arms[vi] = 1;
      if (ax < sw + 0.24) regions.bicep[vi] = 1;
      else if (ax < sw + 0.44) regions.forearm[vi] = 1;
      else regions.hand[vi] = 1;
    }
    const ranked = HUMANOIT_JOINTS_28.map((_, j) => { const dx = x - joints[3 * j], dy = y - joints[3 * j + 1], dz = z - joints[3 * j + 2]; return [dx * dx + dy * dy + dz * dz, j]; }).sort((a, b) => a[0] - b[0]).slice(0, 4);
    const inv = ranked.map(([d]) => 1 / (d + 1e-4)), sum = inv.reduce((a, b) => a + b, 0);
    for (let k = 0; k < 4; k++) { skinIndices[4 * vi + k] = ranked[k][1]; skinWeights[4 * vi + k] = +(inv[k] / sum).toFixed(6); }
  }
  const ruler = waistLocal.filter((id) => id >= 0 && id < bodyVertCount).map((id) => id + GAUGES_VERTEX_OFFSET);
  const samples = [null, null, null, null, ruler.map((id, i) => [id, ruler[(i + 1) % ruler.length], id, 0.5, 0.5, 0])];
  return {
    schema_version: SCHEMA_VERSION, archetype: domain.archetype, gauges_vertex_offset: GAUGES_VERTEX_OFFSET,
    body_vertex_count: bodyVertCount, total_vertex_count: totalVerts,
    body: { jointNames: [...HUMANOIT_JOINTS_28], triangles, anchor: positions.slice(), regions, skinIndices, skinWeights },
    frame: { positions, joints, rotations, stature: +(h * 100).toFixed(2), samples },
  };
}

const hydrateBodyAndFrame = (adapted) => ({
  body: {
    jointNames: adapted.body.jointNames, triangles: Uint32Array.from(adapted.body.triangles), anchor: Float32Array.from(adapted.body.anchor),
    regions: Object.fromEntries(Object.entries(adapted.body.regions).map(([k, v]) => [k, Float32Array.from(v)])),
    skinIndices: Uint16Array.from(adapted.body.skinIndices), skinWeights: Float32Array.from(adapted.body.skinWeights),
  },
  frame: {
    positions: Float32Array.from(adapted.frame.positions), joints: Float32Array.from(adapted.frame.joints),
    rotations: Float32Array.from(adapted.frame.rotations), stature: adapted.frame.stature, samples: adapted.frame.samples,
  },
});

function assertCleanAndHydrated(cleanroomDir, requiredDeps) {
  const check = verifyCleanroomTree(cleanroomDir);
  if (!check.valid) throw Object.assign(new Error(`Clean-room check failed: ${check.errors.join("; ")}`), { code: "CLEANROOM_INVALID", details: check });
  const deps = probeCleanroomDeps(cleanroomDir), missing = requiredDeps.filter((d) => !deps[d]);
  if (missing.length) throw Object.assign(new Error(`Missing hydrated deps in ${path.resolve(cleanroomDir)}/humanoit-bridge: ${missing.join(", ")}`), { code: "DEPS_NOT_HYDRATED", missing });
  registerCleanroomHook(cleanroomDir);
}

export async function fitPattern(cleanroomDir, bodyJsonPath, patternPath, outGlbPath) {
  const isZmod = patternPath.toLowerCase().endsWith(".zmod");
  assertCleanAndHydrated(cleanroomDir, isZmod ? ["three", "fflate"] : ["three"]);
  const absDir = path.resolve(cleanroomDir), { body, frame } = hydrateBodyAndFrame(JSON.parse(fs.readFileSync(bodyJsonPath, "utf8")));
  const [{ createPattern, normalizePattern }, { meshPattern }, { writeGlb }] = await Promise.all([
    importAbs(path.join(absDir, "src/clothing/pattern.js")), importAbs(path.join(absDir, "src/clothing/pattern-mesh.js")), importAbs(path.join(absDir, "src/rig/sparse.js")),
  ]);
  const pattern = isZmod
    ? (await importAbs(path.join(absDir, "src/clothing/wardrobe-zmod.js"))).readZmod(fs.readFileSync(patternPath)).pattern
    : ((raw) => (raw.panels ? normalizePattern(raw, raw.kind || "skirt", true) : createPattern(raw.preset || raw.kind || "skirt")))(JSON.parse(fs.readFileSync(patternPath, "utf8")));
  const mesh = meshPattern(pattern, { body, frame });
  fs.mkdirSync(path.dirname(path.resolve(outGlbPath)), { recursive: true });
  fs.writeFileSync(outGlbPath, packGlbWithWriter(mesh.positions, mesh.indices, { uvs: mesh.uv, name: `Garment_${pattern.kind}` }, writeGlb));
  const summary = { schema_version: SCHEMA_VERSION, ok: true, kind: pattern.kind, vertices: mesh.positions.length / 3, triangles: mesh.indices.length / 3, pins: mesh.pins.length, out_glb: path.resolve(outGlbPath) };
  writeJson(`${outGlbPath}.manifest.json`, summary);
  return summary;
}

export async function transferWeights(cleanroomDir, bodyJsonPath, garmentGlbPath, outGlbPath) {
  assertCleanAndHydrated(cleanroomDir, ["three", "three-mesh-bvh"]);
  const absDir = path.resolve(cleanroomDir), { body, frame } = hydrateBodyAndFrame(JSON.parse(fs.readFileSync(bodyJsonPath, "utf8")));
  const T = await importAbs(createRequire(path.join(absDir, "humanoit-bridge/package.json")).resolve("three"));
  // WHY(platform): Node.js lacks DOM canvas; import garmentBinder only and skip packMaps.
  const [{ garmentBinder }, { writeGlb }] = await Promise.all([importAbs(path.join(absDir, "src/clothing/export.js")), importAbs(path.join(absDir, "src/rig/sparse.js"))]);
  const bodyGeo = new T.BufferGeometry(), gar = readGlbBasic(garmentGlbPath), garGeo = new T.BufferGeometry();
  bodyGeo.setAttribute("position", new T.BufferAttribute(frame.positions, 3));
  bodyGeo.setAttribute("skinIndex", new T.BufferAttribute(body.skinIndices, 4));
  bodyGeo.setAttribute("skinWeight", new T.BufferAttribute(body.skinWeights, 4));
  bodyGeo.setIndex(new T.BufferAttribute(body.triangles, 1));
  garGeo.setAttribute("position", new T.BufferAttribute(gar.positions, 3));
  garGeo.setIndex(new T.BufferAttribute(gar.indices, 1));
  garmentBinder(bodyGeo)(garGeo);
  fs.mkdirSync(path.dirname(path.resolve(outGlbPath)), { recursive: true });
  fs.writeFileSync(outGlbPath, packGlbWithWriter(gar.positions, gar.indices, { normals: gar.normals, uvs: gar.uvs, joints0: garGeo.attributes.skinIndex.array, weights0: garGeo.attributes.skinWeight.array, jointNames: body.jointNames, jointPositions: frame.joints, name: "WeightedGarment" }, writeGlb));
  return { schema_version: SCHEMA_VERSION, ok: true, vertices: gar.positions.length / 3, triangles: gar.indices.length / 3, joint_count: body.jointNames.length, out_glb: path.resolve(outGlbPath) };
}

export async function solveHair(cleanroomDir, meshPath, outDir) {
  const check = verifyCleanroomTree(cleanroomDir);
  if (!check.valid) throw Object.assign(new Error(`Clean-room check failed: ${check.errors.join("; ")}`), { code: "CLEANROOM_INVALID", details: check });
  const absDir = path.resolve(cleanroomDir), meshData = meshPath.toLowerCase().endsWith(".glb") ? readGlbBasic(meshPath) : JSON.parse(fs.readFileSync(meshPath, "utf8"));
  const positions = Float32Array.from(meshData.positions), indices = Int32Array.from(meshData.indices), baseColor = meshData.baseColorLinear || [0.16, 0.08, 0.05];
  const p = { frontAxis: 4, partingMode: 0, seed: 317, strandCount: 256, pointsPerCurve: 24, flowPrecision: 1, threadCount: 1, rootRadiusMm: 0.108, tipRadiusMm: 0.028, volumeLoft: 1.0, headClearanceMm: 1.5, ...(meshData.params || {}) };
  const wasm = await loadHairSolverWasm(absDir);
  if (!wasm.has_mtg_wasm_solve || !wasm.module) throw new Error("Apache-2.0 mesh_to_groom.js WASM failed to expose _mtg_wasm_solve");
  const mod = wasm.module, allocs = [];
  let session = 0, solved = null;
  try {
    const pPos = mod._mtg_wasm_alloc(positions.byteLength); allocs.push(pPos); mod.HEAPF32.set(positions, pPos >>> 2);
    const pIdx = mod._mtg_wasm_alloc(indices.byteLength); allocs.push(pIdx); mod.HEAP32.set(indices, pIdx >>> 2);
    session = mod._mtg_wasm_solve(positions.length / 3, indices.length / 3, pPos, pIdx, 0, 0, 0, 0, 0, 0, 0, 0, 0, baseColor[0], baseColor[1], baseColor[2], 0, 0, 0, 0, p.frontAxis, p.partingMode, p.seed, p.strandCount, p.pointsPerCurve, p.flowPrecision, p.threadCount, p.rootRadiusMm, p.tipRadiusMm, p.volumeLoft, p.headClearanceMm);
    if (!session) throw new Error(mod.UTF8ToString(mod._mtg_wasm_last_error() >>> 0) || "WASM solve returned null session");
    solved = { guide_count: mod._mtg_wasm_guide_count(session), render_count: mod._mtg_wasm_render_count(session), elapsed_ms: mod._mtg_wasm_elapsed_ms(session), stats: JSON.parse(mod.UTF8ToString(mod._mtg_wasm_stats_json_ptr(session) >>> 0, mod._mtg_wasm_stats_json_len(session))) };
  } finally {
    for (const ptr of allocs) mod._mtg_wasm_free_buf(ptr);
    if (session) mod._mtg_wasm_destroy(session);
  }
  const deps = probeCleanroomDeps(absDir), locksGamePath = path.join(absDir, "src/hair-studio/locks/game.js");
  let locksGameVerified = fs.existsSync(locksGamePath);
  if (locksGameVerified && deps.fflate && deps.three) { registerCleanroomHook(absDir); locksGameVerified = typeof (await importAbs(locksGamePath)).gamePackage === "function"; }
  const summary = { schema_version: SCHEMA_VERSION, ok: true, wasm_solver: "public/hair-solver/mesh_to_groom.js", solved, locks_game_module: "src/hair-studio/locks/game.js", locks_game_verified: locksGameVerified, lod_budgets: HAIR_LOD_SPECS, optional_deps: deps };
  writeJson(path.join(outDir, "hair_solve_summary.json"), summary);
  return summary;
}

export async function sampleFaceMotion(cleanroomDir, options = {}) {
  assertCleanAndHydrated(cleanroomDir, ["three"]);
  const absDir = path.resolve(cleanroomDir), seed = Number.isFinite(+options.seed) ? +options.seed : 188, frames = Math.max(1, Math.trunc(+(options.frames || 144))), fps = Math.max(1, +(options.fps || 30)), irisPattern = Number.isFinite(+options.irisPattern) ? +options.irisPattern : 1;
  const [{ eyeMotion, eyeChannels }, { irisFibres, fibreSize }, { makeLipRelief }, { lipMapWidth, lipMapHeight }] = await Promise.all([
    importAbs(path.join(absDir, "src/portrait/eye-motion.js")), importAbs(path.join(absDir, "src/portrait/iris-fibres.js")),
    importAbs(path.join(absDir, "src/portrait/lip-relief.js")), importAbs(path.join(absDir, "src/lips/map.js")),
  ]);
  const names = ["L", "R"].flatMap((s) => ["LookLeft", "LookRight", "LookDown", "LookUp", "Blink", "Widen", "Relax", "LowerLidUp", "CheekRaise", "SquintInner", "UpperLidUp", "LowerLidDown"].map((k) => `eye${k}${s}`));
  const step = eyeMotion(seed), apply = eyeChannels(names, new Float32Array(names.length));
  const rows = Array.from({ length: frames }, (_, n) => { const motion = step(1 / fps); return { ...motion, channels: [...apply(motion)], time: (n + 1) / fps }; });
  const iris = await irisFibres(irisPattern), lip = makeLipRelief();
  const digest = (buf) => crypto.createHash("sha256").update(new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength)).digest("hex");
  const outJson = options.outPath ? path.resolve(options.outPath) : null;
  if (outJson) writeJson(outJson, { schema_version: SCHEMA_VERSION, seed, fps, frames, iris_pattern: irisPattern, fibre_size: fibreSize, lip_map_width: lipMapWidth, lip_map_height: lipMapHeight, names, rows });
  return { schema_version: SCHEMA_VERSION, ok: true, seed, fps, frames, channel_count: names.length, blink_peak: +Math.max(...rows.map((r) => r.blink)).toFixed(6), max_gaze_x: +Math.max(...rows.map((r) => Math.abs(r.x))).toFixed(6), iris_bytes: iris.byteLength, iris_sha256: digest(iris), lip_bytes: lip.byteLength, lip_sha256: digest(lip), out_json: outJson };
}

export function parseArgs(argv) {
  const [command, ...rest] = argv, flags = {};
  for (let i = 0; i < rest.length; i++) {
    const tok = rest[i];
    if (!tok.startsWith("--")) throw new Error(`Unexpected positional argument: ${tok}`);
    flags[tok.slice(2)] = rest[i + 1] && !rest[i + 1].startsWith("--") ? rest[++i] : true;
  }
  return { command, flags };
}
const need = (flags, key) => { const v = flags[key]; if (typeof v !== "string" || !v.trim()) throw new Error(`Missing required argument --${key}`); return v; };

export async function runCli(argv) {
  const { command, flags } = parseArgs(argv), cleanDir = typeof flags["cleanroom-dir"] === "string" ? flags["cleanroom-dir"] : DEFAULT_CLEANROOM_DIR;
  if (command === "inspect-cleanroom") { const res = await inspectCleanroom(cleanDir, { probeWasm: !flags["no-wasm-probe"] }); process.stdout.write(JSON.stringify(res, null, 2) + "\n"); return res.valid ? 0 : 1; }
  if (command === "adapt-body") {
    const inp = need(flags, "input"), out = need(flags, "out"), adapted = adaptCanonicalBody(JSON.parse(fs.readFileSync(inp, "utf8")), inp);
    writeJson(out, adapted, false);
    process.stdout.write(JSON.stringify({ ok: true, archetype: adapted.archetype, gauges_vertex_offset: adapted.gauges_vertex_offset, total_vertex_count: adapted.total_vertex_count, joint_count: adapted.body.jointNames.length, out: path.resolve(out) }, null, 2) + "\n");
    return 0;
  }
  if (command === "fit-pattern") { process.stdout.write(JSON.stringify(await fitPattern(cleanDir, need(flags, "body"), need(flags, "pattern"), need(flags, "out")), null, 2) + "\n"); return 0; }
  if (command === "transfer-weights") { process.stdout.write(JSON.stringify(await transferWeights(cleanDir, need(flags, "body"), need(flags, "garment"), need(flags, "out")), null, 2) + "\n"); return 0; }
  if (command === "solve-hair") { process.stdout.write(JSON.stringify(await solveHair(cleanDir, need(flags, "mesh"), need(flags, "out-dir")), null, 2) + "\n"); return 0; }
  if (command === "sample-face-motion") { process.stdout.write(JSON.stringify(await sampleFaceMotion(cleanDir, { seed: flags.seed, frames: flags.frames, fps: flags.fps, irisPattern: flags["iris-pattern"], outPath: typeof flags.out === "string" ? flags.out : null }), null, 2) + "\n"); return 0; }
  throw new Error(`Unknown command '${command || ""}'. Expected inspect-cleanroom|adapt-body|fit-pattern|transfer-weights|solve-hair|sample-face-motion`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli(process.argv.slice(2)).then(
    // WHY(platform): Explicit exit tears down Emscripten WASM pthread workers cleanly.
    (code) => process.exit(code),
    (err) => { process.stderr.write(JSON.stringify({ ok: false, code: err?.code || "CLI_ERROR", error: err instanceof Error ? err.message : String(err) }) + "\n"); process.exit(err?.code === "DEPS_NOT_HYDRATED" ? 2 : 1); },
  );
}
