import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

const stub = (source) => ({ url: "data:text/javascript," + encodeURIComponent(source), shortCircuit: true });
const hooks = registerHooks({
  resolve(name, context, next) {
    if (name === "@pixiv/three-vrm") {
      return stub("export class VRM {} export const VRMUtils = { combineSkeletons() {} };");
    }
    if (name === "three") {
      return stub(`
        export class Group { userData = {}; add(node) { node.parent = this; } }
        export class Texture { constructor(image) { this.image = image; } }
        export class Matrix4 {}
        export class Vector3 {}
        export class SkinnedMesh {}
        export class DataArrayTexture {}
      `);
    }
    return next(name, context);
  },
});
const THREE = await import("three");
const { WebModularVrmAssembler } = await import(
  "../.agents/skills/character-artist/resources/runtime/web_modular_vrm_assembler.ts"
);
hooks.deregister();

test("changing states updates every LOD and only the zone's morphs", () => {
  const assembler = new WebModularVrmAssembler();
  const slots = {
    top: ["waist_hem_tuck_shrink", "collar_closed", "chest_under_jacket_shrink", "sleeve_cuff_under_glove_shrink"],
    bottom: ["waistband_tuck_flare", "ankle_cuff_under_boot_shrink", "thigh_pocket_flatten"],
    footwear: ["boot_cuff_over_pants_flare"],
    outerwear: ["placket_closed"],
    gloves: ["glove_gauntlet_flare"],
  };
  const meshes = {};
  for (const [slotId, names] of Object.entries(slots)) {
    const lodMeshes = [0, 1].map(() => Object.assign(new THREE.SkinnedMesh(), {
      morphTargetDictionary: Object.fromEntries([...names, "smile"].map((name, i) => [name, i])),
      morphTargetInfluences: [...names.map(() => 0), 0.37],
    }));
    meshes[slotId] = lodMeshes;
    assembler.registerSlot({ slotId, lodMeshes });
  }
  const active = {
    waist_hem: "tucked", collar_neck: "closed", front_placket: "closed",
    wrist_cuff: "under_gloves", thigh_pocket: "under_skirt", ankle_cuff: "over_pants",
  };
  function check(slotId, ...weights) {
    for (const mesh of meshes[slotId]) assert.deepEqual(mesh.morphTargetInfluences, [...weights, 0.37]);
  }
  for (let i = 0; i < 2; ++i) {
    assert.deepEqual(assembler.applyInteractionStates(active, null, 0), active);
    check("top", 1, 1, 0.85, 1);
    check("bottom", 0.35, 1, 1);
    check("outerwear", 1);
    check("footwear", 0.35);
    check("gloves", 0.4);
    const resolved = assembler.applyInteractionStates({ waist_hem: i ? "invalid" : "untucked", ankle_cuff: "under_pants" }, null, 0);
    assert.equal(resolved.waist_hem, "untucked");
    for (const [id, names] of Object.entries(slots)) check(id, ...names.map(() => 0));
  }
});

test("first and repeated atlas uploads submit the actual source exactly once", () => {
  globalThis.document = { createElement: () => ({}) };
  const assembler = new WebModularVrmAssembler();
  delete globalThis.document;
  const props = {};
  const handle = {};
  const calls = [];
  const gl = {
    TEXTURE_2D: 3553, RGBA: 6408, UNSIGNED_BYTE: 5121,
    bindTexture(target, texture) { assert.equal(texture, handle); },
    texSubImage2D(...args) { calls.push(args); },
  };
  let initializations = 0;
  const renderer = {
    getContext: () => gl,
    properties: { get: () => props },
    initTexture(texture) {
      assert.equal(texture, assembler.atlas4K);
      assert.equal(texture.image.width, 4096);
      assert.ok(texture.needsUpdate || texture.version > 0);
      initializations++;
      props.__webglTexture = handle;
    },
  };
  const head = { id: "head" };
  const garment = { id: "garment" };
  assembler.subBlitAtlasQuadrant(renderer, "Q0_head_face", head);
  assert.deepEqual(calls, [[3553, 0, 0, 2048, 6408, 5121, head]]);
  assembler.subBlitAtlasQuadrant(renderer, "Q3_garment_acc", garment);
  assert.deepEqual(calls[1], [3553, 0, 2048, 0, 6408, 5121, garment]);
  assert.equal(initializations, 1);
  assert.equal(calls.length, 2);
  delete props.__webglTexture;
  renderer.initTexture = () => {};
  assert.throws(() => assembler.subBlitAtlasQuadrant(renderer, "Q0_head_face", head), /atlas/i);
  assert.equal(calls.length, 2);
});

test("LOD limits suspend and restore distinct authored joint settings", () => {
  const assembler = new WebModularVrmAssembler();
  const values = Array.from({ length: 26 }, (_, i) => [0, 0.1, 0.87, 1.25, 4][i % 5]);
  const joints = values.map(stiffness => ({ settings: { stiffness } }));
  assembler.bindVrm({ scene: new THREE.Group(), springBoneManager: { joints: new Set(joints) } });
  for (const lod of [0, 1, 2, 3, 1, 0]) {
    assembler.setMasterLod(lod);
    const active = [64, 24, 0, 0][lod];
    assert.deepEqual(joints.map(j => j.settings.stiffness), values.map((v, i) => i < active ? v : 0));
  }
  joints[0].settings.stiffness = 0.63;
  assembler.setMasterLod(2);
  assembler.setMasterLod(0);
  assert.equal(joints[0].settings.stiffness, 0.63);
});

test("replacing a texture array updates both the shader slice and public texture", () => {
  const assembler = new WebModularVrmAssembler();
  const mat = assembler.configureArchetypeMaterial({ userData: {} }, { slotId: "top" });
  const shader = { uniforms: {}, vertexShader: "" };
  mat.onBeforeCompile(shader);
  for (const index of [3, 0]) {
    const texture = new THREE.DataArrayTexture();
    assembler.bindWebGpuTextureArraySlice(texture, index);
    assert.equal(assembler.root.userData.texture2DArray, texture);
    assert.equal(shader.uniforms.u_tex_array_slice.value, index);
  }
});
