class_name ModularCharacterAssembler
extends Node3D

const SCHEMA_VERSION := "1.0.0"
const SKELETON_PROFILE := "canonical_56_plus_8"
const NECK_SEAM_CONTRACT := "neck_seam_v1"
const ATLAS_RESOLUTION_PX := 4096
const MAX_GPU_SUB_BLIT_MS := 0.3
const MAX_SPRING_CHAINS_LOD0 := 16
const MAX_SPRING_CHAINS_LOD1 := 6
const MAX_DYNAMIC_JOINTS_LOD0 := 64
const LOD_CLEARANCE_MM: Array[float] = [0.0, 0.5, 1.2, 2.5]
const LOD_SPRING_BUDGET: Array[int] = [16, 6, 0, 0]
const CUT_VARIANTS: Array[String] = ["full", "crown_cut", "low_cap"]
const SCALP_ZONES: Array[String] = ["zone_crown_L", "zone_crown_R", "zone_top", "zone_occiput_back", "zone_temples"]
const FORBIDDEN_OUTLINE_CHANNEL := "COLOR_0"

const CANONICAL_56_BONES: Array[String] = [
	"Root", "Hips", "Spine", "Chest", "UpperChest", "Neck", "Head", "Jaw", "LeftEye", "RightEye",
	"LeftShoulder", "LeftUpperArm", "LeftLowerArm", "LeftHand",
	"LeftThumbMetacarpal", "LeftThumbProximal", "LeftThumbDistal",
	"LeftIndexProximal", "LeftIndexIntermediate", "LeftIndexDistal",
	"LeftMiddleProximal", "LeftMiddleIntermediate", "LeftMiddleDistal",
	"LeftRingProximal", "LeftRingIntermediate", "LeftRingDistal",
	"LeftLittleProximal", "LeftLittleIntermediate", "LeftLittleDistal",
	"RightShoulder", "RightUpperArm", "RightLowerArm", "RightHand",
	"RightThumbMetacarpal", "RightThumbProximal", "RightThumbDistal",
	"RightIndexProximal", "RightIndexIntermediate", "RightIndexDistal",
	"RightMiddleProximal", "RightMiddleIntermediate", "RightMiddleDistal",
	"RightRingProximal", "RightRingIntermediate", "RightRingDistal",
	"RightLittleProximal", "RightLittleIntermediate", "RightLittleDistal",
	"LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "LeftToes",
	"RightUpperLeg", "RightLowerLeg", "RightFoot", "RightToes",
]

const SIBLING_TWIST_8_BONES: Array[String] = [
	"LeftUpperArmTwist", "LeftLowerArmTwist", "RightUpperArmTwist", "RightLowerArmTwist",
	"LeftUpperLegTwist", "LeftLowerLegTwist", "RightUpperLegTwist", "RightLowerLegTwist",
]

const UV_QUADRANTS_4K: Dictionary = {
	"Q0_head_face": {"px_rect": Rect2i(0, 2048, 2048, 2048), "uv_offset": Vector2(0.0, 0.5), "uv_scale": Vector2(0.5, 0.5)},
	"Q1_torso_body": {"px_rect": Rect2i(2048, 2048, 2048, 2048), "uv_offset": Vector2(0.5, 0.5), "uv_scale": Vector2(0.5, 0.5)},
	"Q2_limbs_hands": {"px_rect": Rect2i(0, 0, 2048, 2048), "uv_offset": Vector2(0.0, 0.0), "uv_scale": Vector2(0.5, 0.5)},
	"Q3_garment_acc": {"px_rect": Rect2i(2048, 0, 2048, 2048), "uv_offset": Vector2(0.5, 0.0), "uv_scale": Vector2(0.5, 0.5)},
}

const INTERACTION_ZONES: Dictionary = {
	"waist_hem": ["untucked", "tucked", "half_tuck"],
	"ankle_cuff": ["over_pants", "under_pants"],
	"wrist_cuff": ["over_gloves", "under_gloves", "rolled"],
	"collar_neck": ["open", "closed", "folded"],
	"front_placket": ["open", "closed"],
	"thigh_pocket": ["flush", "cargo_expanded", "under_skirt"],
}

const ZONE_MORPH_RULES: Dictionary = {
	"waist_hem:tucked": {"top": {"waist_hem_tuck_shrink": 1.0}, "bottom": {"waistband_tuck_flare": 0.35}},
	"waist_hem:half_tuck": {"top": {"waist_hem_half_tuck_shrink": 0.6}, "bottom": {"waistband_tuck_flare": 0.2}},
	"waist_hem:untucked": {"top": {"waist_hem_untuck_flare": 1.0}, "bottom": {"waistband_under_top_shrink": 0.7}},
	"ankle_cuff:over_pants": {"bottom": {"ankle_cuff_under_boot_shrink": 1.0}, "footwear": {"boot_cuff_over_pants_flare": 0.35}},
	"ankle_cuff:under_pants": {"footwear": {"boot_shaft_under_pants_shrink": 1.0}, "bottom": {"hem_over_boot_flare": 0.8}},
	"wrist_cuff:over_gloves": {"gloves": {"glove_wrist_under_sleeve_shrink": 1.0}, "top": {"sleeve_cuff_over_glove_flare": 0.45}},
	"wrist_cuff:under_gloves": {"top": {"sleeve_cuff_under_glove_shrink": 1.0}, "gloves": {"glove_gauntlet_flare": 0.4}},
	"wrist_cuff:rolled": {"top": {"sleeve_cuff_rolled": 1.0}, "outerwear": {"sleeve_cuff_rolled": 1.0}},
	"collar_neck:closed": {"top": {"collar_closed": 1.0}, "outerwear": {"collar_closed": 1.0}},
	"collar_neck:folded": {"top": {"collar_folded": 1.0}, "outerwear": {"collar_folded": 1.0}},
	"front_placket:open": {"outerwear": {"placket_open_spread": 1.0}, "top": {"chest_under_jacket_shrink": 0.15}},
	"front_placket:closed": {"outerwear": {"placket_closed": 1.0}, "top": {"chest_under_jacket_shrink": 0.85}},
	"thigh_pocket:under_skirt": {"bottom": {"thigh_pocket_flatten": 1.0}},
	"thigh_pocket:cargo_expanded": {"bottom": {"thigh_pocket_expand": 1.0}},
}

const STENCIL_PASSES_4: Array[Dictionary] = [
	{"pass_index": 1, "name": "Face", "stencil_ref": 1, "op": "replace", "write_mask": 255},
	{"pass_index": 2, "name": "BrowsLashesIris", "stencil_ref": 2, "op": "replace", "write_mask": 255},
	{"pass_index": 3, "name": "FrontBangs", "stencil_ref": 3, "compare_ref": 2, "eye_reveal_alpha": 0.35},
	{"pass_index": 4, "name": "HairVolumeAndOutline", "stencil_ref": 0, "cull_mode": "back"},
]

const ARCHETYPE_PROFILES: Dictionary = {
	"stylized_anime_vrm": {
		"shader_profile": "mtoon_stylized", "geometry_mode": "opaque_ribbon_tubes",
		"outline_channel": "texcoord2_octahedral", "neck_seam_vertices": 24,
		"face_sdf_enabled": true, "bang_stencil_enabled": true,
		"alpha_to_coverage": false, "blue_noise_dither_taa": false, "anyhair_lod_cards": 0,
	},
	"realistic_mhr": {
		"shader_profile": "pbr_realistic", "geometry_mode": "anyhair_3lod_cards",
		"outline_channel": "none", "neck_seam_vertices": 32,
		"face_sdf_enabled": false, "bang_stencil_enabled": false,
		"alpha_to_coverage": true, "blue_noise_dither_taa": true, "anyhair_lod_cards": 3,
	},
}

const OCTAHEDRAL_OUTLINE_NEXT_PASS_CODE := """shader_type spatial;
render_mode cull_front, unshaded;
uniform float u_outline_width_m = 0.0018;
uniform float u_lod_clearance_mm = 0.0;
uniform vec4 u_outline_color : source_color = vec4(0.14, 0.10, 0.12, 1.0);
uniform sampler2D u_outline_width_mask : hint_default_white;
vec3 oct_decode_ts(vec2 e) {
	vec3 v = vec3(e.x, e.y, 1.0 - abs(e.x) - abs(e.y));
	if (v.z < 0.0) {
		v.xy = (1.0 - abs(v.yx)) * vec2(v.x >= 0.0 ? 1.0 : -1.0, v.y >= 0.0 ? 1.0 : -1.0);
	}
	return normalize(v);
}
void vertex() {
	vec3 n_ts = oct_decode_ts(UV2);
	vec3 n_geo = normalize(NORMAL);
	vec3 t_geo = normalize(TANGENT - n_geo * dot(n_geo, TANGENT));
	vec3 smooth_n = normalize(t_geo * n_ts.x + normalize(BINORMAL) * n_ts.y + n_geo * n_ts.z);
	VERTEX += smooth_n * (u_outline_width_m * texture(u_outline_width_mask, UV).r + u_lod_clearance_mm * 0.001);
}
void fragment() { ALBEDO = u_outline_color.rgb; }
"""

const MODULAR_SURFACE_SHADER_CODE := """shader_type spatial;
render_mode depth_prepass_alpha;
uniform sampler2D u_atlas_albedo : source_color;
uniform sampler2DArray u_slice_albedo : source_color;
uniform int u_use_texture_array = 0;
uniform int u_tex_array_slice = 0;
uniform sampler2D u_body_cull_mask : hint_default_black;
uniform int u_body_cull_bitmask_32 = 0;
uniform int u_body_cull_erode_px = 3;
uniform mat4 u_hat_cavity_inv = mat4(1.0);
uniform vec3 u_hat_cavity_radii = vec3(0.11, 0.12, 0.12);
uniform float u_hat_falloff_mm = 12.0;
uniform float u_hat_inset_mm = 2.5;
uniform float u_hat_rim_y_m = 0.0;
uniform int u_hat_cavity_active = 0;
uniform float u_lod_clearance_mm = 0.0;
uniform sampler2D u_face_sdf_map : hint_default_white;
uniform int u_archetype_stylized = 1;
uniform int u_hair_a2c_mode = 0;
uniform int u_hair_dither_taa = 0;
uniform float u_eye_reveal_alpha = 0.35;
void vertex() {
	VERTEX += normalize(NORMAL) * (u_lod_clearance_mm * 0.001);
	if (u_hat_cavity_active == 1) {
		vec3 h = (u_hat_cavity_inv * vec4(VERTEX, 1.0)).xyz;
		float w_brim = smoothstep(u_hat_rim_y_m - max(u_hat_falloff_mm * 0.001, 0.0001), u_hat_rim_y_m, h.y);
		float d = length(h / max(u_hat_cavity_radii - vec3(u_hat_inset_mm * 0.001), vec3(0.0001)));
		if (w_brim > 0.0 && d > 1.0) {
			VERTEX = (inverse(u_hat_cavity_inv) * vec4(mix(h, h / d, w_brim), 1.0)).xyz;
		}
	}
}
void fragment() {
	if (texture(u_body_cull_mask, UV).r > 0.5) { discard; }
	vec4 tex = u_use_texture_array == 1
		? texture(u_slice_albedo, vec3(UV, float(u_tex_array_slice)))
		: texture(u_atlas_albedo, UV);
	ALBEDO = tex.rgb;
	if (u_hair_a2c_mode == 1) {
		ALPHA = tex.a;
		ALPHA_SCISSOR_THRESHOLD = u_hair_dither_taa == 1 ? 0.25 : 0.5;
	}
}
"""

@export var archetype: String = "stylized_anime_vrm"
@export var master_skeleton_path: NodePath
@export var spring_simulator_path: NodePath

var skeleton: Skeleton3D
var humanoid_profile: SkeletonProfileHumanoid
var spring_simulator: SpringBoneSimulator3D
var atlas_image: Image
var atlas_texture: ImageTexture
var texture_array: Texture2DArray
var active_lod: int = 0
var active_cut_variant: String = "full"
var equipped_slots: Dictionary = {}
var slot_lod_meshes: Dictionary = {}
var hair_cut_meshes: Dictionary = {}
var registered_spring_chains: Array[Dictionary] = []
var current_zone_states: Dictionary = {}
var current_hat_cavity: Dictionary = {}
var _outline_shader: Shader
var _surface_shader: Shader

func _ready() -> void:
	humanoid_profile = SkeletonProfileHumanoid.new()
	skeleton = get_node_or_null(master_skeleton_path) as Skeleton3D if not master_skeleton_path.is_empty() else null
	if skeleton == null:
		skeleton = Skeleton3D.new()
		skeleton.name = "MasterSkeleton3D"
		add_child(skeleton)
	spring_simulator = get_node_or_null(spring_simulator_path) as SpringBoneSimulator3D if not spring_simulator_path.is_empty() else null
	if spring_simulator == null:
		spring_simulator = SpringBoneSimulator3D.new()
		spring_simulator.name = "SpringBoneSimulator3D"
		skeleton.add_child(spring_simulator)
	atlas_image = Image.create(ATLAS_RESOLUTION_PX, ATLAS_RESOLUTION_PX, false, Image.FORMAT_RGBA8)
	atlas_texture = ImageTexture.create_from_image(atlas_image)
	_outline_shader = Shader.new()
	_outline_shader.code = OCTAHEDRAL_OUTLINE_NEXT_PASS_CODE
	_surface_shader = Shader.new()
	_surface_shader.code = MODULAR_SURFACE_SHADER_CODE

func verify_canonical_skeleton(target_skeleton: Skeleton3D = null) -> Dictionary:
	var skel := target_skeleton if target_skeleton != null else skeleton
	var present: Dictionary = {}
	var end_leaks: Array[String] = []
	for idx in range(skel.get_bone_count()):
		var bname := skel.get_bone_name(idx)
		present[bname] = idx
		if bname.to_lower().ends_with("_end"):
			end_leaks.append(bname)
	var missing: Array[String] = []
	for bname in CANONICAL_56_BONES + SIBLING_TWIST_8_BONES:
		if not present.has(bname):
			missing.append(bname)
	return {
		"valid": missing.is_empty() and end_leaks.is_empty(), "profile": SKELETON_PROFILE,
		"core_count": CANONICAL_56_BONES.size(), "twist_count": SIBLING_TWIST_8_BONES.size(),
		"missing_bones": missing, "end_leaks": end_leaks,
	}

func attach_modular_part(slot_id: String, lod_meshes: Array[Mesh], part_meta: Dictionary) -> MeshInstance3D:
	var outline_channel := String(part_meta.get("outline_channel", "texcoord2_octahedral"))
	assert(outline_channel.to_upper() != FORBIDDEN_OUTLINE_CHANNEL, "COLOR_0 outline channel is forbidden; use TEXCOORD_2")
	var part_node := equipped_slots.get(slot_id, null) as MeshInstance3D
	if part_node == null:
		part_node = MeshInstance3D.new()
		part_node.name = "Slot_%s" % slot_id
		skeleton.add_child(part_node)
		part_node.skeleton = NodePath("..")
		equipped_slots[slot_id] = part_node
	slot_lod_meshes[slot_id] = lod_meshes
	if lod_meshes.size() > 0:
		part_node.mesh = lod_meshes[clampi(active_lod, 0, lod_meshes.size() - 1)]
	part_node.material_override = _build_archetype_material(slot_id, part_meta)
	if part_meta.has("cut_variant_meshes"):
		hair_cut_meshes[slot_id] = part_meta["cut_variant_meshes"]
	return part_node

func _build_archetype_material(slot_id: String, part_meta: Dictionary) -> ShaderMaterial:
	var profile: Dictionary = ARCHETYPE_PROFILES.get(archetype, ARCHETYPE_PROFILES["stylized_anime_vrm"])
	var mat := ShaderMaterial.new()
	mat.shader = _surface_shader
	mat.set_shader_parameter("u_atlas_albedo", atlas_texture)
	mat.set_shader_parameter("u_use_texture_array", 1 if part_meta.get("use_texture_array", false) else 0)
	mat.set_shader_parameter("u_tex_array_slice", int(part_meta.get("texture_array_slice", 0)))
	mat.set_shader_parameter("u_archetype_stylized", 1 if archetype == "stylized_anime_vrm" else 0)
	mat.set_shader_parameter("u_lod_clearance_mm", LOD_CLEARANCE_MM[active_lod])
	if archetype == "stylized_anime_vrm":
		if part_meta.has("face_sdf_map"):
			mat.set_shader_parameter("u_face_sdf_map", part_meta["face_sdf_map"])
		var outline_pass := ShaderMaterial.new()
		outline_pass.shader = _outline_shader
		outline_pass.set_shader_parameter("u_lod_clearance_mm", LOD_CLEARANCE_MM[active_lod])
		mat.next_pass = outline_pass
		mat.set_meta("stencil_pipeline", STENCIL_PASSES_4)
		mat.set_meta("outline_channel", "texcoord2_octahedral")
		mat.set_meta("bang_stencil_slot", slot_id == "hair_bangs")
	else:
		var is_hair := slot_id.begins_with("hair_")
		mat.set_shader_parameter("u_hair_a2c_mode", 1 if is_hair else 0)
		mat.set_shader_parameter("u_hair_dither_taa", 1 if (is_hair and profile["blue_noise_dither_taa"]) else 0)
		mat.set_meta("anyhair_lod_cards", 3)
	return mat

func bind_quadrant_texture(quadrant_key: String, sub_image: Image) -> void:
	assert(UV_QUADRANTS_4K.has(quadrant_key), "Unknown 4096 quadrant: %s" % quadrant_key)
	var rect: Rect2i = UV_QUADRANTS_4K[quadrant_key]["px_rect"]
	var src_rect := Rect2i(Vector2i.ZERO, Vector2i(mini(sub_image.get_width(), rect.size.x), mini(sub_image.get_height(), rect.size.y)))
	atlas_image.blit_rect(sub_image, src_rect, rect.position)
	atlas_texture.update(atlas_image)

func bind_texture_array_slice(slot_id: String, tex_array: Texture2DArray, slice_index: int) -> void:
	texture_array = tex_array
	var part_node := equipped_slots.get(slot_id, null) as MeshInstance3D
	if part_node != null and part_node.material_override is ShaderMaterial:
		var mat := part_node.material_override as ShaderMaterial
		mat.set_shader_parameter("u_slice_albedo", texture_array)
		mat.set_shader_parameter("u_use_texture_array", 1)
		mat.set_shader_parameter("u_tex_array_slice", slice_index)

func apply_interaction_states(requested_states: Dictionary, body_cull_mask: Texture2D, bitmask_32: int, erode_px: int = 3) -> Dictionary:
	var resolved: Dictionary = {}
	for zone in INTERACTION_ZONES.keys():
		var allowed: Array = INTERACTION_ZONES[zone]
		var state := String(requested_states.get(zone, allowed[0]))
		resolved[zone] = state if allowed.has(state) else String(allowed[0])
		var active: Dictionary = ZONE_MORPH_RULES.get("%s:%s" % [zone, resolved[zone]], {})
		for candidate in allowed:
			var owned: Dictionary = ZONE_MORPH_RULES.get("%s:%s" % [zone, candidate], {})
			for slot_id in owned:
				var weights: Dictionary = {}
				for morph in owned[slot_id]:
					weights[morph] = active.get(slot_id, {}).get(morph, 0.0)
				_apply_slot_blend_shapes(slot_id, weights)
	current_zone_states = resolved
	var body_node := equipped_slots.get("body", null) as MeshInstance3D
	if body_node != null and body_node.material_override is ShaderMaterial:
		var mat := body_node.material_override as ShaderMaterial
		mat.set_shader_parameter("u_body_cull_mask", body_cull_mask)
		mat.set_shader_parameter("u_body_cull_bitmask_32", bitmask_32)
		mat.set_shader_parameter("u_body_cull_erode_px", clampi(erode_px, 2, 4))
	return resolved

func _apply_slot_blend_shapes(slot_id: String, morph_weights: Dictionary) -> void:
	var part_node := equipped_slots.get(slot_id, null) as MeshInstance3D
	if part_node == null:
		return
	for morph_name in morph_weights.keys():
		var bs_idx := part_node.find_blend_shape_by_name(String(morph_name))
		if bs_idx >= 0:
			part_node.set_blend_shape_value(bs_idx, float(morph_weights[morph_name]))

func apply_hat_suppression(cut_variant: String, cavity_inv: Transform3D, radii_m: Vector3, falloff_mm: float = 12.0, inset_mm: float = 2.5, rim_y_m: float = 0.0) -> void:
	active_cut_variant = cut_variant if CUT_VARIANTS.has(cut_variant) else "full"
	current_hat_cavity = {"cut_variant": active_cut_variant, "radii_m": radii_m, "falloff_mm": falloff_mm, "inset_mm": inset_mm}
	for slot_id in equipped_slots.keys():
		if not String(slot_id).begins_with("hair_"):
			continue
		var part_node := equipped_slots[slot_id] as MeshInstance3D
		if hair_cut_meshes.has(slot_id) and hair_cut_meshes[slot_id].has(active_cut_variant):
			part_node.mesh = hair_cut_meshes[slot_id][active_cut_variant]
		if part_node.material_override is ShaderMaterial:
			var mat := part_node.material_override as ShaderMaterial
			mat.set_shader_parameter("u_hat_cavity_inv", cavity_inv)
			mat.set_shader_parameter("u_hat_cavity_radii", radii_m)
			mat.set_shader_parameter("u_hat_falloff_mm", falloff_mm)
			mat.set_shader_parameter("u_hat_inset_mm", inset_mm)
			mat.set_shader_parameter("u_hat_rim_y_m", rim_y_m)
			mat.set_shader_parameter("u_hat_cavity_active", 1 if active_cut_variant != "full" else 0)

func register_spring_chain(chain_spec: Dictionary) -> bool:
	var root_bone := String(chain_spec.get("root_bone", ""))
	var leaf_bone := String(chain_spec.get("leaf_bone", ""))
	if root_bone.to_lower().ends_with("_end") or leaf_bone.to_lower().ends_with("_end") or not leaf_bone.ends_with("_Tip"):
		return false
	if registered_spring_chains.size() >= MAX_SPRING_CHAINS_LOD0:
		return false
	registered_spring_chains.append(chain_spec.duplicate(true))
	_sync_spring_budget_for_lod(active_lod)
	return true

func set_master_lod(lod_level: int) -> void:
	active_lod = clampi(lod_level, 0, LOD_CLEARANCE_MM.size() - 1)
	var clearance_mm := LOD_CLEARANCE_MM[active_lod]
	for slot_id in equipped_slots.keys():
		var part_node := equipped_slots[slot_id] as MeshInstance3D
		var meshes: Array = slot_lod_meshes.get(slot_id, [])
		if meshes.size() > 0:
			part_node.mesh = meshes[clampi(active_lod, 0, meshes.size() - 1)]
		if part_node.material_override is ShaderMaterial:
			var mat := part_node.material_override as ShaderMaterial
			mat.set_shader_parameter("u_lod_clearance_mm", clearance_mm)
			if mat.next_pass is ShaderMaterial:
				(mat.next_pass as ShaderMaterial).set_shader_parameter("u_lod_clearance_mm", clearance_mm)
	_sync_spring_budget_for_lod(active_lod)

func _sync_spring_budget_for_lod(lod_level: int) -> void:
	if spring_simulator == null:
		return
	var cap := LOD_SPRING_BUDGET[clampi(lod_level, 0, LOD_SPRING_BUDGET.size() - 1)]
	spring_simulator.active = cap > 0
	var active_count := mini(registered_spring_chains.size(), cap)
	spring_simulator.setting_count = active_count
	for idx in range(active_count):
		var spec := registered_spring_chains[idx]
		spring_simulator.set_root_bone_name(idx, String(spec.get("root_bone", "")))
		spring_simulator.set_end_bone_name(idx, String(spec.get("leaf_bone", "")))

func reset_dynamics() -> void:
	if spring_simulator != null:
		spring_simulator.reset()
