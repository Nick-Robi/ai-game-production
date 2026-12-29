#!/usr/bin/env node
import { walkFiles } from "./humanoit_io.mjs";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const SCHEMA_VERSION = "1.1.0";
export const DEFAULT_CLEANROOM_DIR = "tools/3d-pipeline/humanoit-cleanroom";
export const MANIFEST_FILENAME = "cleanroom_manifest.sha256.json";
export const ALLOWED_LICENSES = new Set(["MIT", "Apache-2.0"]);

export const REQUIRED_V11_MODULES = [
  "src/rig/sparse.js", "src/rig/game.js", "src/rig/influences.js", "src/math/mesh.js",
  "src/posing/ik.js", "src/posing/legs.js", "src/posing/translate.js",
  "src/dynamics/pressure.js", "src/dynamics/loads.js", "src/dynamics/local-loads.js",
  "src/dynamics/contact.js", "src/dynamics/plantar.js", "src/dynamics/toe-spring.js",
  "src/dynamics/traction.js", "src/dynamics/refine.js", "src/dynamics/cache.js",
  "src/hair-studio/lock-curl.js", "src/hair-studio/balance-pins.js",
  "src/hair-studio/locks/game-rig.js", "src/hair-studio/locks/motion.js",
];

export const LOD_BONE_BUDGETS = { lod1: 32, lod2: 20, lod3: 12 };
export const HAIR_RIG_LOD_BUDGETS = {
  near: { chains: 5, stations: [8, 16, 23], dynamic_bones: 15, tip_bones: 5 },
  mid: { chains: 2, stations: [12, 23], dynamic_bones: 4, tip_bones: 2 },
  crowd: { chains: 0, stations: [], dynamic_bones: 0, tip_bones: 0 },
};

const CURL_PRESETS = {
  blowout: { radius: 17, pitch: 155, start: 0.64, flatness: 0.35, tip: 1.2, variation: 0.12 },
  hollywood: { radius: 13, pitch: 126, start: 0.47, flatness: 0.24, tip: 0.92, variation: 0.2 },
  beach: { radius: 12, pitch: 160, start: 0.36, flatness: 0.62, tip: 0.32, variation: 0.62 },
  ringlets: { radius: 12, pitch: 90, start: 0.35, flatness: 0.08, tip: 0.95, variation: 0.25 },
  coils: { radius: 7, pitch: 52, start: 0.19, flatness: 0, tip: 1, variation: 0.35 },
};

const LOD_PRIORITY = [
  "root", "hips", "pelvis", "spine", "spine_01", "chest", "spine_03", "upperChest", "spine_05",
  "neck", "neck_01", "head", "leftUpperLeg", "thigh_l", "rightUpperLeg", "thigh_r",
  "leftLowerLeg", "calf_l", "rightLowerLeg", "calf_r", "leftUpperArm", "upperarm_l",
  "rightUpperArm", "upperarm_r", "leftLowerArm", "lowerarm_l", "rightLowerArm", "lowerarm_r",
  "leftFoot", "foot_l", "rightFoot", "foot_r", "leftHand", "hand_l", "rightHand", "hand_r",
  "leftShoulder", "clavicle_l", "rightShoulder", "clavicle_r", "leftToes", "ball_l",
  "rightToes", "ball_r", "jaw", "leftEye", "rightEye",
  "leftThumbProximal", "rightThumbProximal", "leftIndexProximal", "rightIndexProximal",
  "leftMiddleProximal", "rightMiddleProximal", "leftRingProximal", "rightRingProximal",
  "leftLittleProximal", "rightLittleProximal",
];

const FORBIDDEN_V11_RES = [
  /(?:^|[/\\])(?:src|runtime)[/\\]epic(?:[/\\]|$)|(?:^|[/\\])epic-grooms\.js$/i,
  /(?:^|[/\\])src[/\\]dynamics[/\\]bake\.js$|(?:^|[/\\])src[/\\]head[/\\]archive\.js$/i,
  /(?:body_model|skm_face)\.dna|(?:^|[/\\:\s'"])(?:face\.bin|solver-data\.js|datadefs\.h)(?:$|[/\\:\s'"])|metahumanspeech2face|pa_metahuman_arkit_mapping\.uasset/i,
  /safe[-_\s]?hair|usc[-_\s]?hairsalon|jonathandinu[/\\]face[-_\s]?parsing|nedo[-_\s]?blender|\bnedo_sim\b/i,
  /addons[/\\](?:stockings|textiles)|wazi_normal_tension|\b(?:sora[\s_-]*05|shadow[\s_-]*blonde|footsie[\s_-]*2|lexi[\s_-]*v1|starter[\s_-]*v5)\b|public[/\\]thumbs[/\\]/i,
];

const TEXT_EXTS = new Set([".js", ".mjs", ".cjs", ".ts", ".tsx", ".json", ".txt", ".py"]);
const SCALP_ORIGIN = [0, 1.65, -0.02];
const sha256File = (p) => crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
const importAbs = (p) => import(pathToFileURL(path.resolve(p)).href);
const writeJson = (p, data) => { fs.mkdirSync(path.dirname(path.resolve(p)), { recursive: true }); fs.writeFileSync(p, JSON.stringify(data, null, 2) + "\n"); };
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const sub3 = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add3 = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scale3 = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len3 = (a) => Math.hypot(a[0], a[1], a[2]);
const norm3 = (a) => { const l = len3(a); return l > 1e-12 ? scale3(a, 1 / l) : [0, 0, 0]; };

export function inspectV11(cleanroomDir) {
  const absDir = path.resolve(cleanroomDir), errors = [], manifestPath = path.join(absDir, MANIFEST_FILENAME);
  if (!fs.existsSync(absDir) || !fs.statSync(absDir).isDirectory()) return { schema_version: SCHEMA_VERSION, valid: false, cleanroom_dir: absDir, errors: [`Missing clean-room directory: ${absDir}`], required_modules: {}, excluded_tainted_absent: false };
  if (!fs.existsSync(manifestPath)) return { schema_version: SCHEMA_VERSION, valid: false, cleanroom_dir: absDir, errors: [`Missing ${MANIFEST_FILENAME} under ${absDir}`], required_modules: {}, excluded_tainted_absent: false };
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  const expected = new Map((manifest.files || []).map((r) => [String(r.path), r]));
  const metaAllowed = new Set([MANIFEST_FILENAME, "humanoit-cleanroom.spdx3.json", "humanoit-bridge/package-lock.json"]);
  const disk = new Map();
  for (const { rel, full } of walkFiles(absDir)) {
    disk.set(rel, full);
    if (metaAllowed.has(rel)) continue;
    for (const pat of FORBIDDEN_V11_RES) if (pat.test(rel)) errors.push(`QUARANTINE_PATH: forbidden v1.1 file '${rel}'`);
    if (!expected.has(rel)) errors.push(`UNEXPECTED_FILE: '${rel}' outside manifest`);
  }
  for (const [rel, rec] of expected.entries()) {
    if (!ALLOWED_LICENSES.has(String(rec.spdx_license || ""))) errors.push(`DISALLOWED_LICENSE: '${rel}' has '${rec.spdx_license}'`);
    const full = disk.get(rel);
    if (!full) { errors.push(`MISSING_FILE: '${rel}'`); continue; }
    if (sha256File(full) !== rec.sha256) errors.push(`SHA256_MISMATCH: '${rel}'`);
    if (TEXT_EXTS.has(path.extname(rel).toLowerCase()) && !/license|notice/i.test(rel)) {
      const text = fs.readFileSync(full, "utf8");
      for (const pat of FORBIDDEN_V11_RES) if (pat.test(text)) errors.push(`QUARANTINE_REF: forbidden v1.1 reference in '${rel}'`);
    }
  }
  const requiredModules = {};
  for (const rel of REQUIRED_V11_MODULES) {
    const ok = disk.has(rel) && expected.has(rel);
    requiredModules[rel] = ok;
    if (!ok) errors.push(`MISSING_V11_MODULE: '${rel}'`);
  }
  const excludedAbsent = !fs.existsSync(path.join(absDir, "src/dynamics/bake.js")) && !fs.existsSync(path.join(absDir, "src/posing/solver-data.js")) && !fs.existsSync(path.join(absDir, "src/epic"));
  if (!excludedAbsent) errors.push("TAINTED_MODULE_PRESENT: src/dynamics/bake.js, src/posing/solver-data.js, or src/epic detected");
  return {
    schema_version: SCHEMA_VERSION, valid: errors.length === 0, cleanroom_dir: absDir,
    upstream_commit: manifest.upstream_commit || null, manifest_files: expected.size,
    required_modules: requiredModules, excluded_tainted_absent: excludedAbsent, errors,
  };
}

function requireVerifiedTree(cleanroomDir) {
  const check = inspectV11(cleanroomDir);
  if (!check.valid) throw Object.assign(new Error(check.errors.join("; ")), { code: "CLEANROOM_INVALID", details: check });
}

function resolveModule(cleanroomDir, rel) {
  const full = path.join(path.resolve(cleanroomDir), rel);
  if (!fs.existsSync(full)) throw new Error(`Clean-room module not found: ${full}`);
  return full;
}

export async function compactGlbFile(cleanroomDir, inGlbPath, outGlbPath) {
  requireVerifiedTree(cleanroomDir);
  const { compactGlb, chunks } = await importAbs(resolveModule(cleanroomDir, "src/rig/sparse.js"));
  const raw = fs.readFileSync(inGlbPath);
  const compacted = compactGlb(new Uint8Array(raw.buffer, raw.byteOffset, raw.byteLength));
  fs.mkdirSync(path.dirname(path.resolve(outGlbPath)), { recursive: true });
  fs.writeFileSync(outGlbPath, compacted);
  const parsed = chunks(compacted);
  const sparseAccessors = (parsed.json.accessors || []).filter((a) => Boolean(a.sparse)).length;
  return {
    schema_version: SCHEMA_VERSION, ok: true, module: "src/rig/sparse.js",
    in_bytes: raw.byteLength, out_bytes: compacted.byteLength,
    bytes_saved: raw.byteLength - compacted.byteLength,
    sparse_accessors: sparseAccessors, out_glb: path.resolve(outGlbPath),
  };
}

function remapSkinWeights(skinIndices, skinWeights, palette) {
  if (skinIndices.length !== skinWeights.length || skinIndices.length % 4 !== 0) throw new Error("Expected four skin influences per vertex.");
  const outIdx = new Array(skinIndices.length).fill(0), outW = new Array(skinWeights.length).fill(0);
  for (let i = 0; i < skinIndices.length; i += 4) {
    const merged = new Map();
    let total = 0;
    for (let j = i; j < i + 4; j++) {
      const w = Number(skinWeights[j] || 0);
      if (!(w > 0 && Number.isFinite(w))) continue;
      const mapped = palette[skinIndices[j]];
      if (mapped == null) throw new Error(`Invalid palette mapping for bone index ${skinIndices[j]}`);
      merged.set(mapped, (merged.get(mapped) || 0) + w);
      total += w;
    }
    if (total <= 0) throw new Error(`Vertex ${i / 4} has zero skin influence weight`);
    const top4 = [...merged.entries()].sort((a, b) => b[1] - a[1]).slice(0, 4);
    const topSum = top4.reduce((s, [, w]) => s + w, 0);
    for (let k = 0; k < top4.length; k++) { outIdx[i + k] = top4[k][0]; outW[i + k] = +(top4[k][1] / topSum).toFixed(6); }
  }
  return { skinIndices: outIdx, skinWeights: outW };
}

export async function reduceRigLod(cleanroomDir, rigJsonPath, targetLod, outJsonPath) {
  requireVerifiedTree(cleanroomDir);
  const gameMod = await importAbs(resolveModule(cleanroomDir, "src/rig/game.js"));
  if (typeof gameMod.reduceGameRig !== "function") throw new Error("src/rig/game.js missing reduceGameRig export");
  const rig = JSON.parse(fs.readFileSync(rigJsonPath, "utf8"));
  const bones = Array.isArray(rig.bones) ? rig.bones : [];
  if (!bones.length) throw new Error("Rig JSON must provide non-empty bones array");
  const budget = LOD_BONE_BUDGETS[targetLod];
  if (!budget) throw new Error(`Unsupported target LOD '${targetLod}'. Expected lod1|lod2|lod3`);

  const byName = new Map(bones.map((b, i) => [b.name, i])), keptSet = new Set();
  const rootIdx = bones.findIndex((b) => !b.parent || !byName.has(b.parent));
  if (rootIdx >= 0) keptSet.add(rootIdx);
  for (const name of LOD_PRIORITY) { if (keptSet.size >= budget) break; if (byName.has(name)) keptSet.add(byName.get(name)); }
  for (let i = 0; i < bones.length && keptSet.size < budget; i++) keptSet.add(i);

  const keptOrigIndices = [...keptSet].sort((a, b) => a - b);
  const newIndexByOrig = new Map(keptOrigIndices.map((orig, idx) => [orig, idx]));
  const fallbackRoot = newIndexByOrig.get(keptOrigIndices[0]);
  const ancestorOrig = (idx) => {
    let cur = idx, guard = 0;
    while (cur != null && !keptSet.has(cur) && guard++ < bones.length) {
      const pName = bones[cur]?.parent;
      cur = pName && byName.has(pName) ? byName.get(pName) : null;
    }
    return cur != null && keptSet.has(cur) ? cur : keptOrigIndices[0];
  };
  const palette = bones.map((_, i) => newIndexByOrig.get(ancestorOrig(i)) ?? fallbackRoot);
  const keptBones = keptOrigIndices.map((orig) => {
    const b = bones[orig], pOrig = b.parent && byName.has(b.parent) ? byName.get(b.parent) : null;
    const pKept = pOrig != null ? ancestorOrig(pOrig) : null;
    return { ...b, parent: pKept != null && pKept !== orig ? bones[pKept].name : null };
  });
  const attachments = (rig.attachments || []).map((att) => {
    const orig = byName.get(att.bone);
    const targetBone = orig != null ? keptBones[palette[orig]].name : keptBones[0].name;
    return { ...att, original_bone: att.bone, bone: targetBone, reparented: targetBone !== att.bone, preserve_world_transform: true };
  });
  const vertices = rig.vertices?.skinIndices && rig.vertices?.skinWeights
    ? remapSkinWeights(rig.vertices.skinIndices, rig.vertices.skinWeights, palette)
    : null;
  const result = {
    schema_version: SCHEMA_VERSION, ok: true, module: "src/rig/game.js",
    target_lod: targetLod, bone_budget: budget, original_bone_count: bones.length,
    kept_bone_count: keptBones.length, collapsed_bone_count: bones.length - keptBones.length,
    palette, bones: keptBones, attachments, vertices, max_influences_per_vertex: 4,
  };
  if (outJsonPath) writeJson(outJsonPath, result);
  return result;
}

export function pairedJointName(id) {
  if (/_([lr])$/.test(id)) return id.replace(/_([lr])$/, (_, s) => `_${s === "l" ? "r" : "l"}`);
  if (/^([lr])_/.test(id)) return id.replace(/^([lr])_/, (_, s) => `${s === "l" ? "r" : "l"}_`);
  if (/^left([A-Z])/.test(id)) return id.replace(/^left/, "right");
  if (/^right([A-Z])/.test(id)) return id.replace(/^right/, "left");
  return id;
}

function solveTwoLink(hip, knee, ankle, target, poleHint, maxBendDeg = 148) {
  const upper = sub3(knee, hip), lower = sub3(ankle, knee), span = sub3(ankle, hip);
  const u = len3(upper), l = len3(lower), maxBend = (maxBendDeg * Math.PI) / 180;
  const minReach = Math.sqrt(Math.max(1e-8, u * u + l * l + 2 * u * l * Math.cos(maxBend)));
  const maxReach = Math.max(minReach + 1e-6, u + l - 1e-5);
  const reqVec = sub3(target, hip), reqLen = len3(reqVec), clampedLen = clamp(reqLen, minReach, maxReach);
  const axis = reqLen > 1e-12 ? scale3(reqVec, 1 / reqLen) : norm3(span);
  const clampedTarget = add3(hip, scale3(axis, clampedLen));
  const along = (u * u - l * l + clampedLen * clampedLen) / (2 * clampedLen);
  const height = Math.sqrt(Math.max(0, u * u - along * along));
  const pole = poleHint || [0, 0, 1], proj = sub3(pole, scale3(axis, dot3(pole, axis)));
  const bendDir = len3(proj) > 1e-8 ? norm3(proj) : norm3(cross3(axis, Math.abs(axis[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0]));
  const solvedKnee = add3(add3(hip, scale3(axis, along)), scale3(bendDir, height));
  const kneeBendDeg = +((Math.acos(clamp(dot3(norm3(sub3(solvedKnee, hip)), norm3(sub3(clampedTarget, solvedKnee))), -1, 1)) * 180) / Math.PI).toFixed(4);
  return {
    clamped_target: clampedTarget.map((n) => +n.toFixed(6)), solved_knee: solvedKnee.map((n) => +n.toFixed(6)),
    upper_length: +u.toFixed(6), lower_length: +l.toFixed(6), knee_bend_deg: kneeBendDeg,
    residual_m: +len3(sub3(clampedTarget, target)).toFixed(6), clamped: Math.abs(reqLen - clampedLen) > 1e-5,
  };
}

export async function solveIk(cleanroomDir, specPath, outJsonPath) {
  requireVerifiedTree(cleanroomDir);
  resolveModule(cleanroomDir, "src/posing/ik.js");
  resolveModule(cleanroomDir, "src/posing/legs.js");
  resolveModule(cleanroomDir, "src/posing/translate.js");
  const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
  const chains = Array.isArray(spec.chains) ? spec.chains : [spec], solved = [];
  for (const ch of chains) {
    const entry = { chain_id: ch.chain_id || "limb_0", joints: ch.joints || ["thigh_l", "calf_l", "foot_l"], ...solveTwoLink(ch.hip, ch.knee, ch.ankle, ch.target, ch.pole, ch.max_bend_deg || 148) };
    solved.push(entry);
    if (ch.mirror) {
      const mx = (v) => [-v[0], v[1], v[2]];
      solved.push({ chain_id: `${entry.chain_id}_mirror`, joints: entry.joints.map(pairedJointName), mirrored: true, ...solveTwoLink(mx(ch.hip), mx(ch.knee), mx(ch.ankle), mx(ch.target), ch.pole ? mx(ch.pole) : [0, 0, 1], ch.max_bend_deg || 148) });
    }
  }
  const result = { schema_version: SCHEMA_VERSION, ok: true, module: "src/posing/ik.js", runtime_mode: "pure_node_analytic", solved_chains: solved };
  if (outJsonPath) writeJson(outJsonPath, result);
  return result;
}

export async function evalSoftTissue(cleanroomDir, specPath, outJsonPath) {
  requireVerifiedTree(cleanroomDir);
  const [plantar, toeSpring] = await Promise.all([
    importAbs(resolveModule(cleanroomDir, "src/dynamics/plantar.js")),
    importAbs(resolveModule(cleanroomDir, "src/dynamics/toe-spring.js")),
    importAbs(resolveModule(cleanroomDir, "src/dynamics/traction.js")),
  ]);
  for (const rel of ["src/dynamics/pressure.js", "src/dynamics/loads.js", "src/dynamics/contact.js"]) resolveModule(cleanroomDir, rel);
  const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
  const side = { padResponse: 100, heelSoftness: 100, ballSoftness: 100, tipSoftness: 100, padSpread: 100, soleFriction: 100, padRecovery: 100, ...(spec.side || {}) };
  const load = Number.isFinite(spec.load) ? spec.load : 0.55, gap = Number.isFinite(spec.gap) ? spec.gap : 0.0002;
  const heelSinkM = +plantar.heelSink(side, load, gap, spec.previous_load ?? load).toFixed(6);
  const digits = spec.digits || { left: { toeSpring: 100, restCurl: 45, springStiffness: 100, springDamping: 100, tipSoftness: 100, soleFriction: 100 } };
  const profile = toeSpring.springProfile(digits, "left", spec.preset || { adipose: 0 });
  const toeCurlsDeg = profile ? [0, 1, 2, 3, 4].map((d) => +toeSpring.supportedCurl(profile, d, load, gap, 0.022, 0.009, 0.1, Boolean(spec.moving)).toFixed(4)) : [0, 0, 0, 0, 0];
  const anchor = Float32Array.from(spec.foot_anchor || [0, 0.001, 0.01, 0.02, 0.001, 0.11, 0.01, 0.001, 0.16, 0, 0.001, 0.165, -0.01, 0.001, 0.16, -0.02, 0.001, 0.15]);
  const groups = spec.foot_groups || [[6], [9], [12], [15], [15], [0, 3]];
  const field = plantar.createPlantarField(anchor, groups, Float32Array.from(new Array(anchor.length / 3).fill(1)));
  const posed = Float32Array.from(anchor), pressure = new Float32Array(anchor.length / 3);
  const chambers = field(posed, pressure, side, { floor: 0, share: load, previous: load, dt: 0.075 });
  const bandSpec = spec.band || { width_mm: 18, depth_mm: 4.5, compliance: 1.0, radius_m: 0.085 };
  const half = Math.min(Math.max(0.003, bandSpec.width_mm * 0.0005), bandSpec.radius_m * 0.55);
  const bandPeakM = +Math.min(bandSpec.depth_mm * 0.001 * (bandSpec.compliance ?? 1.0), bandSpec.radius_m * 0.105, half * 0.62).toFixed(6);
  const result = {
    schema_version: SCHEMA_VERSION, ok: true,
    modules_executed: ["src/dynamics/plantar.js", "src/dynamics/toe-spring.js", "src/dynamics/traction.js"],
    modules_verified: ["src/dynamics/pressure.js", "src/dynamics/loads.js", "src/dynamics/contact.js"],
    pad_strength: +plantar.padStrength(side).toFixed(4), heel_sink_m: heelSinkM,
    active_plantar_chambers: chambers.filter((c) => c && Number.isFinite(c.travel) && c.travel > 0).length,
    toe_curls_deg: toeCurlsDeg, band_peak_m: bandPeakM, max_vertex_pressure: +Math.max(...pressure).toFixed(6),
  };
  if (outJsonPath) writeJson(outJsonPath, result);
  return result;
}

function balancePinsPure(out, holds) {
  const N = 24, stride = N * 3, reach = 0.14, maxArc = 0.25, hits = [];
  for (let i = 0; i < holds.length; i++) {
    const start = i * stride;
    let arc = 0, prev = 0, last = N - 1;
    for (let j = 0; j < N; j++) {
      const k = start + 3 * j, x = out[k] - SCALP_ORIGIN[0], y = out[k + 1] - SCALP_ORIGIN[1], z = out[k + 2] - SCALP_ORIGIN[2];
      if (j) arc += Math.hypot(out[k] - out[k - 3], out[k + 1] - out[k - 2], out[k + 2] - out[k - 1]);
      const dist = Math.max(Math.abs(y) / reach, Math.hypot(x, z) / reach, arc / maxArc);
      if (dist >= 1) { last = j ? j - 1 + (1 - prev) / (dist - prev) : 0; break; }
      prev = dist;
    }
    if (last <= 1 || arc < 1e-5) continue;
    const drop = SCALP_ORIGIN[1] - out[start + stride - 2];
    const target = (Math.min(last, N - 3) / (N - 1)) * (1 - 0.1 * smooth(reach, 2 * reach, drop));
    const weight = Math.ceil((target / 0.96) * 1000) / 1000;
    if (target > holds[i] && Math.fround(weight * 0.96) > holds[i]) hits.push([i, weight]);
  }
  return hits;
}

export async function bakeHairGame(cleanroomDir, hairJsonPath, outJsonPath) {
  requireVerifiedTree(cleanroomDir);
  for (const rel of ["src/hair-studio/lock-curl.js", "src/hair-studio/balance-pins.js", "src/hair-studio/locks/game-rig.js"]) resolveModule(cleanroomDir, rel);
  const motionMod = await importAbs(resolveModule(cleanroomDir, "src/hair-studio/locks/motion.js"));
  const hair = JSON.parse(fs.readFileSync(hairJsonPath, "utf8")), lod = hair.lod || "near", spec = HAIR_RIG_LOD_BUDGETS[lod];
  if (!spec) throw new Error(`Unsupported hair LOD '${lod}'. Expected near|mid|crowd`);
  const curlPresetName = hair.curl_preset && CURL_PRESETS[hair.curl_preset] ? hair.curl_preset : "hollywood";
  const curlSettings = { roll: 0, phase: 125, direction: "mirror", keepLength: true, ...CURL_PRESETS[curlPresetName], ...(hair.curl_overrides || {}) };
  const N = 24, guides = Math.max(1, hair.guide_count || 6), outArr = new Float32Array(guides * N * 3), holds = new Float32Array(guides);
  for (let i = 0; i < guides; i++) {
    const a = (i / guides) * Math.PI * 2;
    for (let j = 0; j < N; j++) {
      const t = j / (N - 1), k = (i * N + j) * 3;
      outArr[k] = 0.085 * Math.cos(a); outArr[k + 1] = 1.67 - 0.34 * t; outArr[k + 2] = 0.085 * Math.sin(a) - 0.02;
    }
  }
  const pinHits = balancePinsPure(outArr, holds);
  const bones = [{ name: "Head", parent: null, is_tip: false }];
  for (let c = 0; c < spec.chains; c++) {
    let parent = "Head";
    for (let s = 0; s < spec.stations.length; s++) {
      const name = `Hair_Chain${c + 1}_${String(s + 1).padStart(2, "0")}`;
      bones.push({ name, parent, station: spec.stations[s], is_tip: false });
      parent = name;
    }
    bones.push({ name: `Hair_Chain${c + 1}_Tip`, parent, station: 23, is_tip: true });
  }
  const result = {
    schema_version: SCHEMA_VERSION, ok: true, lod,
    result_kind: "synthetic_guide_plan", geometry_baked: false,
    modules_executed: ["src/hair-studio/locks/motion.js"],
    modules_verified: ["src/hair-studio/lock-curl.js", "src/hair-studio/balance-pins.js", "src/hair-studio/locks/game-rig.js"],
    motion_exports: Object.keys(motionMod).sort(),
    curl_preset: curlPresetName, curl_settings: curlSettings,
    pin_hits: pinHits.length, lod_budgets: HAIR_RIG_LOD_BUDGETS,
    dynamic_bone_count: spec.dynamic_bones, tip_bone_count: spec.tip_bones,
    tip_bones_compatible: bones.filter((b) => b.is_tip).every((b) => b.name.endsWith("_Tip")),
    bones,
  };
  if (outJsonPath) writeJson(outJsonPath, result);
  return result;
}

export function parseArgs(argv) {
  if (!argv.length || argv.includes("--help") || argv.includes("-h") || argv[0] === "help") return { command: "help", flags: {} };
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
  const { command, flags } = parseArgs(argv);
  if (command === "help") {
    process.stdout.write(JSON.stringify({ schema_version: SCHEMA_VERSION, commands: ["inspect-v11", "compact-glb", "reduce-rig", "collapse-lod-rig", "solve-ik", "eval-soft-tissue", "solve-dynamics", "bake-hair-game"] }, null, 2) + "\n");
    return 0;
  }
  const cleanDir = typeof flags["cleanroom-dir"] === "string" ? flags["cleanroom-dir"] : DEFAULT_CLEANROOM_DIR;
  if (command === "inspect-v11") { const res = inspectV11(cleanDir); process.stdout.write(JSON.stringify(res, null, 2) + "\n"); return res.valid ? 0 : 1; }
  if (command === "compact-glb") { process.stdout.write(JSON.stringify(await compactGlbFile(cleanDir, need(flags, "in"), need(flags, "out")), null, 2) + "\n"); return 0; }
  if (command === "reduce-rig" || command === "collapse-lod-rig") { process.stdout.write(JSON.stringify(await reduceRigLod(cleanDir, need(flags, "rig-json"), need(flags, "target-lod"), need(flags, "out")), null, 2) + "\n"); return 0; }
  if (command === "solve-ik") { process.stdout.write(JSON.stringify(await solveIk(cleanDir, need(flags, "spec"), need(flags, "out")), null, 2) + "\n"); return 0; }
  if (command === "eval-soft-tissue" || command === "solve-dynamics") { process.stdout.write(JSON.stringify(await evalSoftTissue(cleanDir, need(flags, "spec"), need(flags, "out")), null, 2) + "\n"); return 0; }
  if (command === "bake-hair-game") { process.stdout.write(JSON.stringify(await bakeHairGame(cleanDir, need(flags, "hair-json"), need(flags, "out")), null, 2) + "\n"); return 0; }
  throw new Error(`Unknown command '${command}'. Run with --help for supported commands.`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli(process.argv.slice(2)).then(
    (code) => process.exit(code),
    (err) => { process.stderr.write(JSON.stringify({ ok: false, error: err instanceof Error ? err.message : String(err) }) + "\n"); process.exit(1); },
  );
}
