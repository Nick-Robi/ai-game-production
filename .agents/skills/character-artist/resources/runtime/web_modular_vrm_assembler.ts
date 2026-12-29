import * as THREE from "three";
import { VRM, VRMUtils } from "@pixiv/three-vrm";

export type CharacterArchetype = "stylized_anime_vrm" | "realistic_mhr";
export type HairCutVariant = "full" | "crown_cut" | "low_cap";
export type QuadrantKey = "Q0_head_face" | "Q1_torso_body" | "Q2_limbs_hands" | "Q3_garment_acc";

export const SCHEMA_VERSION = "1.0.0";
export const SKELETON_PROFILE = "canonical_56_plus_8";
export const NECK_SEAM_CONTRACT = "neck_seam_v1";
export const MAX_WEBGL2_UNIFORM_BONES = 64;
export const MAX_SPRING_CHAINS_LOD0 = 16;
export const MAX_SPRING_CHAINS_LOD1 = 6;
export const MAX_DYNAMIC_JOINTS_LOD0 = 64;
export const ATLAS_RESOLUTION_PX = 4096;
export const MAX_GPU_SUB_BLIT_MS = 0.3;
export const FORBIDDEN_OUTLINE_CHANNEL = "COLOR_0";
export const LOD_CLEARANCE_MM = [0.0, 0.5, 1.2, 2.5] as const;
export const LOD_SPRING_BUDGET = [16, 6, 0, 0] as const;
export const CUT_VARIANTS: readonly HairCutVariant[] = ["full", "crown_cut", "low_cap"] as const;
export const SCALP_ZONES = ["zone_crown_L", "zone_crown_R", "zone_top", "zone_occiput_back", "zone_temples"] as const;

export const CANONICAL_56_BONES = [
  "root", "hips", "spine", "chest", "upperChest", "neck", "head", "jaw", "leftEye", "rightEye",
  "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand",
  "leftThumbMetacarpal", "leftThumbProximal", "leftThumbDistal",
  "leftIndexProximal", "leftIndexIntermediate", "leftIndexDistal",
  "leftMiddleProximal", "leftMiddleIntermediate", "leftMiddleDistal",
  "leftRingProximal", "leftRingIntermediate", "leftRingDistal",
  "leftLittleProximal", "leftLittleIntermediate", "leftLittleDistal",
  "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand",
  "rightThumbMetacarpal", "rightThumbProximal", "rightThumbDistal",
  "rightIndexProximal", "rightIndexIntermediate", "rightIndexDistal",
  "rightMiddleProximal", "rightMiddleIntermediate", "rightMiddleDistal",
  "rightRingProximal", "rightRingIntermediate", "rightRingDistal",
  "rightLittleProximal", "rightLittleIntermediate", "rightLittleDistal",
  "leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes",
  "rightUpperLeg", "rightLowerLeg", "rightFoot", "rightToes",
] as const;

export const SIBLING_TWIST_8_BONES = [
  "leftUpperArmTwist", "leftLowerArmTwist", "rightUpperArmTwist", "rightLowerArmTwist",
  "leftUpperLegTwist", "leftLowerLegTwist", "rightUpperLegTwist", "rightLowerLegTwist",
] as const;

export const UV_QUADRANTS_4K: Record<QuadrantKey, { x: number; y: number; width: number; height: number }> = {
  Q0_head_face: { x: 0, y: 2048, width: 2048, height: 2048 },
  Q1_torso_body: { x: 2048, y: 2048, width: 2048, height: 2048 },
  Q2_limbs_hands: { x: 0, y: 0, width: 2048, height: 2048 },
  Q3_garment_acc: { x: 2048, y: 0, width: 2048, height: 2048 },
};

export const INTERACTION_ZONE_STATES: Record<string, readonly string[]> = {
  waist_hem: ["untucked", "tucked", "half_tuck"],
  ankle_cuff: ["over_pants", "under_pants"],
  wrist_cuff: ["over_gloves", "under_gloves", "rolled"],
  collar_neck: ["open", "closed", "folded"],
  front_placket: ["open", "closed"],
  thigh_pocket: ["flush", "cargo_expanded", "under_skirt"],
};

const ZONE_MORPHS: Record<string, [state: string, targets: [slot: string, morph: string, weight: number][]]> = {
  waist_hem: ["tucked", [["top", "waist_hem_tuck_shrink", 1], ["bottom", "waistband_tuck_flare", 0.35]]],
  ankle_cuff: ["over_pants", [["bottom", "ankle_cuff_under_boot_shrink", 1], ["footwear", "boot_cuff_over_pants_flare", 0.35]]],
  wrist_cuff: ["under_gloves", [["top", "sleeve_cuff_under_glove_shrink", 1], ["gloves", "glove_gauntlet_flare", 0.4]]],
  collar_neck: ["closed", [["top", "collar_closed", 1]]],
  front_placket: ["closed", [["outerwear", "placket_closed", 1], ["top", "chest_under_jacket_shrink", 0.85]]],
  thigh_pocket: ["under_skirt", [["bottom", "thigh_pocket_flatten", 1]]],
};

export const STENCIL_PASSES_4 = [
  { passIndex: 1, name: "Face", stencilRef: 1, compareRef: 0, eyeRevealAlpha: 1.0 },
  { passIndex: 2, name: "BrowsLashesIris", stencilRef: 2, compareRef: 0, eyeRevealAlpha: 1.0 },
  { passIndex: 3, name: "FrontBangs", stencilRef: 3, compareRef: 2, eyeRevealAlpha: 0.35 },
  { passIndex: 4, name: "HairVolumeAndOutline", stencilRef: 0, compareRef: 0, eyeRevealAlpha: 1.0 },
] as const;

export const OCTAHEDRAL_OUTLINE_VERTEX_GLSL = `
attribute vec2 uv2;
uniform float u_outline_width_m;
uniform float u_lod_clearance_mm;
uniform mat4 u_hat_cavity_inv;
uniform vec3 u_hat_cavity_radii;
uniform float u_hat_falloff_mm;
uniform float u_hat_inset_mm;
uniform int u_hat_cavity_active;
vec3 oct_decode_ts(vec2 e) {
  vec3 v = vec3(e.x, e.y, 1.0 - abs(e.x) - abs(e.y));
  if (v.z < 0.0) {
    vec2 s = vec2(v.x >= 0.0 ? 1.0 : -1.0, v.y >= 0.0 ? 1.0 : -1.0);
    v.xy = (1.0 - abs(v.yx)) * s;
  }
  return normalize(v);
}
vec3 decode_texcoord2_outline_normal(vec3 geoNormal, vec4 geoTangent) {
  vec3 nTs = oct_decode_ts(uv2);
  vec3 n = normalize(geoNormal);
  vec3 t = normalize(geoTangent.xyz - n * dot(n, geoTangent.xyz));
  vec3 b = cross(n, t) * geoTangent.w;
  return normalize(t * nTs.x + b * nTs.y + n * nTs.z);
}
`;

export interface BoneBudgetReport {
  valid: boolean;
  boneCount: number;
  usesFloatBoneTexture: boolean;
  missingCanonical: string[];
  endLeaks: string[];
}

export interface ModularSlotEntry {
  slotId: string;
  lodMeshes: THREE.SkinnedMesh[];
  cutVariants?: Partial<Record<HairCutVariant, THREE.SkinnedMesh>>;
  outlineChannel?: string;
}

export interface ArchetypeMaterialOptions {
  slotId: string;
  outlineChannel?: string;
  faceSdfMap?: THREE.Texture | null;
  useWebGpuNodeMaterial?: boolean;
  useBlueNoiseDitherTaa?: boolean;
}

export function toNormalizedThreeVrmBone(canonicalBone: string): string {
  return `Normalized_${canonicalBone}`;
}

export class WebModularVrmAssembler {
  public readonly archetype: CharacterArchetype;
  public readonly root: THREE.Group;
  public readonly atlas4K: THREE.Texture;
  public activeLod = 0;
  public activeCutVariant: HairCutVariant = "full";
  public lastSubBlitMs = 0;

  private readonly _slots = new Map<string, ModularSlotEntry>();
  private readonly _sharedUniforms: Record<string, THREE.IUniform>;
  private _vrm: VRM | null = null;
  private readonly _suspendedStiffness = new WeakMap<object, number>();

  public constructor(archetype: CharacterArchetype = "stylized_anime_vrm", root?: THREE.Group) {
    this.archetype = archetype;
    this.root = root ?? new THREE.Group();
    const canvas = typeof document !== "undefined" ? document.createElement("canvas") : null;
    if (canvas) {
      canvas.width = ATLAS_RESOLUTION_PX;
      canvas.height = ATLAS_RESOLUTION_PX;
    }
    this.atlas4K = new THREE.Texture(canvas as TexImageSource | undefined);
    this.atlas4K.flipY = false;
    this._sharedUniforms = {
      u_body_cull_mask: { value: null },
      u_body_cull_bitmask_32: { value: 0 },
      u_body_cull_erode_px: { value: 3 },
      u_hat_cavity_inv: { value: new THREE.Matrix4() },
      u_hat_cavity_radii: { value: new THREE.Vector3(0.11, 0.12, 0.12) },
      u_hat_falloff_mm: { value: 12.0 },
      u_hat_inset_mm: { value: 2.5 },
      u_hat_cavity_active: { value: 0 },
      u_lod_clearance_mm: { value: 0.0 },
      u_tex_array_slice: { value: 0 },
      u_face_sdf_map: { value: null },
      u_hair_dither_taa: { value: archetype === "realistic_mhr" ? 1 : 0 },
      u_eye_reveal_alpha: { value: 0.35 },
    };
  }

  public bindVrm(vrm: VRM): void {
    if (this._vrm !== vrm) this._enforceSpringBoneLodCap(Infinity);
    this._vrm = vrm;
    this.root.add(vrm.scene);
    VRMUtils.combineSkeletons(this.root);
    this._enforceSpringBoneLodCap();
  }

  public registerSlot(entry: ModularSlotEntry): void {
    if ((entry.outlineChannel ?? "texcoord2_octahedral").toUpperCase() === FORBIDDEN_OUTLINE_CHANNEL) {
      throw new Error("COLOR_0 outline channel is forbidden; use TEXCOORD_2 texcoord2_octahedral");
    }
    this._slots.set(entry.slotId, entry);
    for (const mesh of entry.lodMeshes) {
      if (!mesh.parent) {
        this.root.add(mesh);
      }
    }
    VRMUtils.combineSkeletons(this.root);
    this.setMasterLod(this.activeLod);
  }

  public verifyBoneBudget(renderer: THREE.WebGLRenderer, skeleton: THREE.Skeleton): BoneBudgetReport {
    const floatTexCapable = Boolean(renderer.capabilities.floatVertexTextures);
    const boneNames = new Set<string>();
    const endLeaks: string[] = [];
    for (const bone of skeleton.bones) {
      boneNames.add(bone.name);
      if (bone.name.toLowerCase().endsWith("_end")) {
        endLeaks.push(bone.name);
      }
    }
    const missingCanonical: string[] = [];
    for (const name of [...CANONICAL_56_BONES, ...SIBLING_TWIST_8_BONES]) {
      if (!boneNames.has(name) && !boneNames.has(toNormalizedThreeVrmBone(name))) {
        missingCanonical.push(name);
      }
    }
    const boneCount = skeleton.bones.length;
    const usesFloatBoneTexture = floatTexCapable && boneCount > MAX_WEBGL2_UNIFORM_BONES;
    if (usesFloatBoneTexture) {
      skeleton.computeBoneTexture();
    }
    const uniformBudgetOk = floatTexCapable || boneCount <= MAX_WEBGL2_UNIFORM_BONES;
    return {
      valid: uniformBudgetOk && missingCanonical.length === 0 && endLeaks.length === 0,
      boneCount,
      usesFloatBoneTexture,
      missingCanonical,
      endLeaks,
    };
  }

  public subBlitAtlasQuadrant(renderer: THREE.WebGLRenderer, quadrantKey: QuadrantKey, source: TexImageSource): void {
    const rect = UV_QUADRANTS_4K[quadrantKey];
    const start = performance.now();
    const gl = renderer.getContext() as WebGL2RenderingContext;
    let props = renderer.properties.get(this.atlas4K) as { __webglTexture?: WebGLTexture };
    if (!props.__webglTexture) {
      this.atlas4K.needsUpdate = true;
      renderer.initTexture(this.atlas4K);
      props = renderer.properties.get(this.atlas4K);
      if (!props.__webglTexture) throw new Error("Could not initialize the atlas texture");
    }
    gl.bindTexture(gl.TEXTURE_2D, props.__webglTexture);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, rect.x, rect.y, gl.RGBA, gl.UNSIGNED_BYTE, source);
    this.lastSubBlitMs = performance.now() - start;
  }

  public bindWebGpuTextureArraySlice(arrayTexture: THREE.DataArrayTexture, sliceIndex: number): void {
    this._sharedUniforms.u_tex_array_slice.value = sliceIndex;
    this.root.userData.texture2DArray = arrayTexture;
  }

  public configureArchetypeMaterial(material: THREE.Material, options: ArchetypeMaterialOptions): THREE.Material {
    if ((options.outlineChannel ?? "texcoord2_octahedral").toUpperCase() === FORBIDDEN_OUTLINE_CHANNEL) {
      throw new Error("COLOR_0 outline channel is forbidden; use TEXCOORD_2 texcoord2_octahedral");
    }
    if (this.archetype === "stylized_anime_vrm") {
      material.userData.materialFamily = options.useWebGpuNodeMaterial ? "MToonNodeMaterial" : "MToonMaterial";
      material.userData.geometryMode = "opaque_ribbon_tubes";
      material.userData.outlineChannel = "texcoord2_octahedral";
      material.userData.neckSeamVertices = 24;
      if (options.faceSdfMap) {
        this._sharedUniforms.u_face_sdf_map.value = options.faceSdfMap;
      }
      this._applyBangStencilPass(material, options.slotId);
      material.onBeforeCompile = (shader) => {
        Object.assign(shader.uniforms, this._sharedUniforms);
        shader.vertexShader = OCTAHEDRAL_OUTLINE_VERTEX_GLSL + shader.vertexShader;
      };
    } else {
      const stdMat = material as THREE.MeshStandardMaterial;
      const isHair = options.slotId.startsWith("hair_");
      stdMat.userData.materialFamily = "MeshStandardMaterial_ORM";
      stdMat.userData.geometryMode = "anyhair_3lod_cards";
      stdMat.userData.anyhairLodCards = 3;
      stdMat.userData.neckSeamVertices = 32;
      if (isHair) {
        stdMat.alphaToCoverage = true;
        stdMat.depthWrite = true;
        this._sharedUniforms.u_hair_dither_taa.value = options.useBlueNoiseDitherTaa === false ? 0 : 1;
      }
      stdMat.onBeforeCompile = (shader) => {
        Object.assign(shader.uniforms, this._sharedUniforms);
      };
    }
    material.needsUpdate = true;
    return material;
  }

  private _applyBangStencilPass(material: THREE.Material, slotId: string): void {
    const pass = slotId === "head" ? STENCIL_PASSES_4[0]
      : slotId === "eyes" ? STENCIL_PASSES_4[1]
      : slotId === "hair_bangs" ? STENCIL_PASSES_4[2]
      : STENCIL_PASSES_4[3];
    material.stencilWrite = true;
    material.stencilRef = pass.stencilRef;
    material.stencilFunc = pass.compareRef > 0 ? THREE.EqualStencilFunc : THREE.AlwaysStencilFunc;
    material.stencilZPass = THREE.ReplaceStencilOp;
    if (slotId === "hair_bangs") {
      this._sharedUniforms.u_eye_reveal_alpha.value = pass.eyeRevealAlpha;
    }
  }

  public applyInteractionStates(
    requestedStates: Record<string, string>,
    bodyCullMask: THREE.Texture | null,
    bitmask32: number,
    erodePx = 3,
  ): Record<string, string> {
    const resolved: Record<string, string> = {};
    for (const [zone, allowed] of Object.entries(INTERACTION_ZONE_STATES)) {
      const candidate = requestedStates[zone] ?? allowed[0];
      resolved[zone] = allowed.includes(candidate) ? candidate : allowed[0];
      this._applyZoneMorphs(zone, resolved[zone]);
    }
    this._sharedUniforms.u_body_cull_mask.value = bodyCullMask;
    this._sharedUniforms.u_body_cull_bitmask_32.value = bitmask32 >>> 0;
    this._sharedUniforms.u_body_cull_erode_px.value = Math.min(4, Math.max(2, Math.round(erodePx)));
    return resolved;
  }

  private _applyZoneMorphs(zone: string, state: string): void {
    const rule = ZONE_MORPHS[zone];
    if (!rule) return;
    const [activeState, targets] = rule;
    for (const [slotId, morphName, weight] of targets) {
      const slot = this._slots.get(slotId);
      if (!slot) continue;
      for (const mesh of slot.lodMeshes) {
        const idx = mesh.morphTargetDictionary?.[morphName];
        if (idx !== undefined && mesh.morphTargetInfluences) {
          mesh.morphTargetInfluences[idx] = state === activeState ? weight : 0;
        }
      }
    }
  }

  public applyHatSuppression(
    cutVariant: HairCutVariant,
    cavityInv: THREE.Matrix4,
    radiiM: THREE.Vector3,
    falloffMm = 12.0,
    insetMm = 2.5,
  ): void {
    this.activeCutVariant = CUT_VARIANTS.includes(cutVariant) ? cutVariant : "full";
    (this._sharedUniforms.u_hat_cavity_inv.value as THREE.Matrix4).copy(cavityInv);
    (this._sharedUniforms.u_hat_cavity_radii.value as THREE.Vector3).copy(radiiM);
    this._sharedUniforms.u_hat_falloff_mm.value = falloffMm;
    this._sharedUniforms.u_hat_inset_mm.value = insetMm;
    this._sharedUniforms.u_hat_cavity_active.value = this.activeCutVariant === "full" ? 0 : 1;
    for (const [slotId, slot] of this._slots.entries()) {
      if (!slotId.startsWith("hair_") || !slot.cutVariants) continue;
      for (const variant of CUT_VARIANTS) {
        const variantMesh = slot.cutVariants[variant];
        if (variantMesh) {
          variantMesh.visible = variant === this.activeCutVariant;
        }
      }
    }
  }

  public setMasterLod(lodLevel: number): void {
    this.activeLod = Math.max(0, Math.min(LOD_CLEARANCE_MM.length - 1, Math.trunc(lodLevel)));
    this._sharedUniforms.u_lod_clearance_mm.value = LOD_CLEARANCE_MM[this.activeLod];
    for (const slot of this._slots.values()) {
      const targetIdx = Math.min(this.activeLod, Math.max(0, slot.lodMeshes.length - 1));
      slot.lodMeshes.forEach((mesh, idx) => {
        mesh.visible = idx === targetIdx;
      });
    }
    this._enforceSpringBoneLodCap();
  }

  private _enforceSpringBoneLodCap(limit = Math.min(LOD_SPRING_BUDGET[this.activeLod] * 4, MAX_DYNAMIC_JOINTS_LOD0)): void {
    const manager = this._vrm?.springBoneManager;
    if (!manager) return;
    let index = 0;
    for (const joint of manager.joints) {
      const saved = this._suspendedStiffness.get(joint);
      if (index++ >= limit) {
        if (saved === undefined) this._suspendedStiffness.set(joint, joint.settings.stiffness);
        joint.settings.stiffness = 0;
      } else if (saved !== undefined) {
        joint.settings.stiffness = saved;
        this._suspendedStiffness.delete(joint);
      }
    }
  }

  public resetDynamics(): void {
    this._vrm?.springBoneManager?.reset();
  }
}
