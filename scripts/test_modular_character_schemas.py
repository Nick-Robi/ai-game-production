import copy
import json
import math
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES_DIR = ROOT / ".agents" / "skills" / "character-artist" / "resources"
MODULAR_SCHEMA_PATH = RES_DIR / "modular_character.schema.json"
CALIBRATION_SCHEMA_PATH = RES_DIR / "eight_view_calibration.schema.json"
NECK_SEAM_PATH = RES_DIR / "neck_seam_v1.json"

REQUIRED_VIEWS = [
    ("head_front", "head", "front"),
    ("head_left", "head", "left"),
    ("head_right", "head", "right"),
    ("head_back", "head", "back"),
    ("body_front", "body", "front"),
    ("body_left", "body", "left"),
    ("body_right", "body", "right"),
    ("body_back", "body", "back"),
]
DATUM_ORDER = ("sole", "ankle", "knee", "hip", "belt", "waist", "bust", "shoulder", "chin", "eye", "crown")
TYPE_CHECKS = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "null": lambda v: v is None,
}


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_ref(ref: str, root: dict) -> dict:
    node = root
    for token in ref.lstrip("#/").split("/"):
        node = node[token]
    return node


def validate_schema(instance: object, schema: dict, root: dict | None = None, path: str = "$") -> list[str]:
    root = schema if root is None else root
    errors: list[str] = []
    if "$ref" in schema:
        errors.extend(validate_schema(instance, _resolve_ref(schema["$ref"], root), root, path))
    if "type" in schema:
        allowed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(TYPE_CHECKS[t](instance) for t in allowed if t in TYPE_CHECKS):
            errors.append(f"{path}: expected type {allowed}, got {type(instance).__name__}")
            return errors
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value {instance!r} not in enum {schema['enum']!r}")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            errors.append(f"{path}: {instance} <= exclusiveMinimum {schema['exclusiveMinimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: length {len(instance)} < minLength {schema['minLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            errors.append(f"{path}: {instance!r} does not match pattern {schema['pattern']!r}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: len {len(instance)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: len {len(instance)} > maxItems {schema['maxItems']}")
        if schema.get("uniqueItems"):
            seen = [json.dumps(item, sort_keys=True) for item in instance]
            if len(seen) != len(set(seen)):
                errors.append(f"{path}: duplicate items violate uniqueItems")
        if "items" in schema:
            for idx, item in enumerate(instance):
                errors.extend(validate_schema(item, schema["items"], root, f"{path}[{idx}]"))
    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: unexpected additional property {key!r}")
        for key, subschema in props.items():
            if key in instance:
                errors.extend(validate_schema(instance[key], subschema, root, f"{path}.{key}"))
    if "not" in schema and not validate_schema(instance, schema["not"], root, path):
        errors.append(f"{path}: matched forbidden 'not' subschema")
    if "allOf" in schema:
        for idx, sub in enumerate(schema["allOf"]):
            errors.extend(validate_schema(instance, sub, root, f"{path}.allOf[{idx}]"))
    if "oneOf" in schema:
        passed = sum(1 for sub in schema["oneOf"] if not validate_schema(instance, sub, root, path))
        if passed != 1:
            errors.append(f"{path}: expected exactly 1 oneOf match, got {passed}")
    if "if" in schema and not validate_schema(instance, schema["if"], root, path) and "then" in schema:
        errors.extend(validate_schema(instance, schema["then"], root, f"{path}.then"))
    return errors


def validate_modular_semantics(doc: dict) -> list[str]:
    errors: list[str] = []
    lod = doc["lod_clearance_mm"]
    if not (lod["lod0"] <= lod["lod1"] <= lod["lod2"] <= lod["lod3"]):
        errors.append("lod_clearance_mm must be monotonically non-decreasing from lod0 to lod3")
    if "barycentric_rivet" in doc:
        uvw = doc["barycentric_rivet"]["barycentric_uvw"]
        if abs(sum(uvw) - 1.0) > 1e-5:
            errors.append(f"barycentric_uvw sum must equal 1.0, got {sum(uvw)}")
    return errors


def validate_calibration_semantics(doc: dict) -> list[str]:
    errors: list[str] = []
    datums = doc["datum_heights_cm"]
    values = [datums[name] for name in DATUM_ORDER]
    for idx in range(len(values) - 1):
        left_name, right_name = DATUM_ORDER[idx], DATUM_ORDER[idx + 1]
        if left_name == "belt" and right_name == "waist":
            if values[idx] > values[idx + 1]:
                errors.append("datum belt must be <= waist")
        elif values[idx] >= values[idx + 1]:
            errors.append(f"datum {left_name} ({values[idx]}) must be < {right_name} ({values[idx + 1]})")
    observed_views = {(v["view_id"], v["scope"], v["angle"]) for v in doc["views_8"]}
    if observed_views != set(REQUIRED_VIEWS):
        errors.append("views_8 must contain exact 4 head + 4 body canonical views")
    return errors


def validate_neck_seam_contract(spec: dict) -> list[str]:
    errors: list[str] = []
    if spec.get("contract_id") != "neck_seam_v1" or spec.get("frozen") is not True:
        errors.append("neck seam contract must be frozen neck_seam_v1")
    tol = spec.get("tolerances", {})
    expected_tol = {
        "max_position_delta_m": 1e-5,
        "min_normal_dot": 0.99995,
        "max_weight_linf_delta": 1e-5,
        "min_uv_dilation_px": 16,
        "max_grazing_luminance_delta_pct": 1.5,
        "shared_skin_lut_required": True,
    }
    for key, expected in expected_tol.items():
        if tol.get(key) != expected:
            errors.append(f"tolerance {key} expected {expected!r}, got {tol.get(key)!r}")
    for archetype, expected_count in (("stylized_anime_vrm", 24), ("realistic_mhr", 32)):
        entry = spec.get("archetypes", {}).get(archetype)
        if not isinstance(entry, dict):
            errors.append(f"missing archetype {archetype}")
            continue
        ring = entry.get("nominal_ring", [])
        if entry.get("vertex_count") != expected_count or len(ring) != expected_count:
            errors.append(f"{archetype}: expected {expected_count} vertices, got {entry.get('vertex_count')}/{len(ring)}")
            continue
        if entry.get("clockwise_indices") != list(range(expected_count)):
            errors.append(f"{archetype}: clockwise_indices must be 0..{expected_count - 1}")
        for idx, vert in enumerate(ring):
            if vert["index"] != idx:
                errors.append(f"{archetype}[{idx}]: index mismatch {vert['index']}")
            nx, ny, nz = vert["normal_xyz"]
            if abs(math.sqrt(nx * nx + ny * ny + nz * nz) - 1.0) > 1e-4:
                errors.append(f"{archetype}[{idx}]: normal not unit length")
            x, _, z = vert["xyz_m"]
            if nx * x + nz * z <= 0.0:
                errors.append(f"{archetype}[{idx}]: normal must point outward")
            if abs(sum(vert["weights"].values()) - 1.0) > 1e-5:
                errors.append(f"{archetype}[{idx}]: weights must sum to 1.0")
            nxt = ring[(idx + 1) % expected_count]["xyz_m"]
            if x * nxt[2] - z * nxt[0] <= 0.0:
                errors.append(f"{archetype}[{idx}]: ring edge violates top-down clockwise winding")
    return errors


def _make_modular_fixture(archetype: str, slot_id: str = "top") -> dict:
    is_anime = archetype == "stylized_anime_vrm"
    texture_layout = {
        "outline_channel": "vrm_smooth_normal" if is_anime else "texcoord2_octahedral",
        "shader_profile": "mtoon_stylized" if is_anime else "pbr_realistic",
        "oklch_dual_materials": {
            "pbr_albedo_oklch": [0.72, 0.09, 240.0],
            "mtoon_lit_oklch": [0.78, 0.10, 240.0],
            "mtoon_shade_oklch": [0.54, 0.11, 255.0],
        },
    }
    if is_anime:
        texture_layout["atlas_quadrant"] = {
            "quadrant_index": 1,
            "uv_scale": [0.5, 0.5],
            "uv_offset": [0.5, 0.0],
            "resolution_px": 2048,
        }
        texture_layout["face_sdf_map"] = "textures/head_face_sdf.png"
        texture_layout["bang_stencil_enabled"] = True
        budget = {"character_min_tris": 11500, "character_max_tris": 28000, "part_tris": 4200}
    else:
        texture_layout["texture_array_slice"] = {"slice_index": 2, "array_layers": 16, "resolution_px": 2048}
        texture_layout["anyhair_lod_cards"] = 3
        budget = {"character_min_tris": 48000, "character_max_tris": 62000, "part_tris": 8600}
    fixture = {
        "schema_version": "1.0.0",
        "archetype": archetype,
        "base_mesh_version": "1.0.0",
        "skeleton_profile": "canonical_56_plus_8",
        "neck_seam_contract": "neck_seam_v1",
        "slot_id": slot_id,
        "rigidity_class": "deformable_fabric",
        "deformation_solver": "green_coordinates_cage",
        "interaction_zones": {
            "waist_hem": {
                "allowed_states": ["tucked", "untucked"],
                "shrink_morph_names": ["morph_waist_hem_tuck"],
                "cull_planes": [{"name": "waist_cut", "normal_xyz": [0.0, 1.0, 0.0], "offset_m": 0.98}],
            },
            "collar_neck": {"allowed_states": ["open", "closed"], "shrink_morph_names": [], "cull_planes": []},
        },
        "body_cull_mask": {"bitmask_32": 65535, "uv_mask_path": "masks/torso_cull_mask.png", "erode_px": 4},
        "lod_clearance_mm": {"lod0": 1.2, "lod1": 2.0, "lod2": 3.4, "lod3": 5.0},
        "spring_bone_chains": [
            {
                "chain_id": "hair_back_center",
                "root_bone": "Hair_Back_01",
                "bones": ["Hair_Back_01", "Hair_Back_02", "Hair_Back_Tip"],
                "leaf_bone": "Hair_Back_Tip",
                "stiffness": 1.2,
                "drag": 0.35,
                "gravity_power": 0.8,
                "hit_radius_m": 0.025,
            }
        ],
        "texture_layout": texture_layout,
        "triangle_budget": budget,
        "provenance": {"spdx_license": "CC0-1.0", "clean_room_verified": True, "source_sha256": "a" * 64},
    }
    if slot_id == "headgear":
        fixture["hair_hat_suppression"] = {
            "cut_variants": ["full", "crown_cut", "low_cap"],
            "scalp_zones": ["zone_crown_L", "zone_crown_R", "zone_top"],
            "hat_cavity_sdf": {
                "matrix_inv_4x4": [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, -1.55, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0],
                "radii_xyz_m": [0.095, 0.11, 0.105],
                "falloff_mm": 6.0,
            },
        }
    return fixture


def _make_calibration_fixture(archetype: str) -> dict:
    is_anime = archetype == "stylized_anime_vrm"
    joint_count = 54 if is_anime else 55
    return {
        "schema_version": "1.0.0",
        "archetype": archetype,
        "height_cm": 162.0 if is_anime else 175.0,
        "head_ratio": 6.5 if is_anime else 7.5,
        "head_height_mm": 249.2 if is_anime else 233.3,
        "ipd_mm": 62.0 if is_anime else 64.0,
        "max_eyeline_error_mm": 1.4,
        "datum_heights_cm": {
            "sole": 0.0, "ankle": 8.5, "knee": 45.0, "hip": 82.0, "belt": 95.0, "waist": 99.0,
            "bust": 118.0, "shoulder": 132.0, "chin": 139.0, "eye": 150.5, "crown": 162.0 if is_anime else 175.0,
        },
        "joints_54_or_55": [
            {"joint_id": f"joint_{i:02d}", "position_m": [0.0, round(0.03 * i, 3), 0.0], "parent_id": None if i == 0 else f"joint_{i - 1:02d}"}
            for i in range(joint_count)
        ],
        "cross_sheet_discrepancies": [
            {"feature": "collar_pin", "authority_rule": "part_sheet_detail", "offset_px": 2.5},
            {"feature": "knee_line", "authority_rule": "full_body_proportions", "offset_px": 1.0},
        ],
        "palette_oklch_srgb": [
            {"name": f"swatch_{i}", "oklch": [round(0.2 + 0.07 * i, 2), 0.08, float(i * 35)], "srgb_hex": f"#{i + 1:02x}55aa"}
            for i in range(9)
        ],
        "asymmetry_rules": [
            {"feature": "hair_parting", "side": "left", "rule": "part remains on character left", "never_mirror": True}
        ],
        "detail_crops": [
            {"roi_id": f"roi_{i}", "source_view": "head_front" if i < 2 else "body_front", "bbox_norm_xywh": [0.1, 0.1, 0.3, 0.3], "purpose": f"detail_{i}"}
            for i in range(5)
        ],
        "views_8": [
            {
                "view_id": vid, "scope": scope, "angle": angle, "image_path": f"sheets/{archetype}/{vid}.png",
                "mirrored": False, "normal_prior_path": f"sheets/{archetype}/{vid}_normal.png",
                "depth_prior_path": f"sheets/{archetype}/{vid}_depth.png",
            }
            for vid, scope, angle in REQUIRED_VIEWS
        ],
    }


class ModularCharacterSchemasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.modular_schema = _load_json(MODULAR_SCHEMA_PATH)
        cls.calibration_schema = _load_json(CALIBRATION_SCHEMA_PATH)
        cls.neck_seam_spec = _load_json(NECK_SEAM_PATH)

    def test_schema_files_are_draft_2020_12(self) -> None:
        for schema in (self.modular_schema, self.calibration_schema):
            self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
            self.assertIn("$id", schema)

    def test_valid_stylized_anime_vrm_modular_and_headgear(self) -> None:
        for slot in ("top", "headgear"):
            fixture = _make_modular_fixture("stylized_anime_vrm", slot_id=slot)
            self.assertEqual(validate_schema(fixture, self.modular_schema), [])
            self.assertEqual(validate_modular_semantics(fixture), [])

    def test_valid_realistic_mhr_modular_and_rigid_rivet(self) -> None:
        fixture = _make_modular_fixture("realistic_mhr", slot_id="accessory_left")
        fixture["rigidity_class"] = "rigid_hardware"
        fixture["deformation_solver"] = "rigid_rivet"
        fixture["barycentric_rivet"] = {
            "anchor_mesh": "body_base_v1",
            "triangle_index": 412,
            "barycentric_uvw": [0.25, 0.5, 0.25],
            "single_bone": "spine_02",
        }
        self.assertEqual(validate_schema(fixture, self.modular_schema), [])
        self.assertEqual(validate_modular_semantics(fixture), [])

    def test_valid_eight_view_calibration_both_archetypes(self) -> None:
        for archetype in ("stylized_anime_vrm", "realistic_mhr"):
            fixture = _make_calibration_fixture(archetype)
            self.assertEqual(validate_schema(fixture, self.calibration_schema), [])
            self.assertEqual(validate_calibration_semantics(fixture), [])

    def test_valid_neck_seam_v1_contract_both_archetypes(self) -> None:
        self.assertEqual(validate_neck_seam_contract(self.neck_seam_spec), [])

    def test_reject_invalid_rigidity_enum(self) -> None:
        fixture = _make_modular_fixture("stylized_anime_vrm")
        fixture["rigidity_class"] = "liquid_mesh"
        self.assertTrue(any("rigidity_class" in e for e in validate_schema(fixture, self.modular_schema)))

    def test_reject_missing_neck_seam_contract(self) -> None:
        fixture = _make_modular_fixture("realistic_mhr")
        del fixture["neck_seam_contract"]
        self.assertTrue(any("neck_seam_contract" in e for e in validate_schema(fixture, self.modular_schema)))

    def test_reject_spring_bone_end_suffix_and_chain_cap(self) -> None:
        fixture = _make_modular_fixture("stylized_anime_vrm")
        fixture["spring_bone_chains"][0]["leaf_bone"] = "Hair_Back_end"
        self.assertTrue(any("leaf_bone" in e for e in validate_schema(fixture, self.modular_schema)))
        overflow = _make_modular_fixture("stylized_anime_vrm")
        base_chain = overflow["spring_bone_chains"][0]
        overflow["spring_bone_chains"] = [{**base_chain, "chain_id": f"chain_{i}"} for i in range(17)]
        self.assertTrue(any("maxItems" in e for e in validate_schema(overflow, self.modular_schema)))

    def test_reject_missing_hat_cavity_sdf_on_headgear(self) -> None:
        fixture = _make_modular_fixture("stylized_anime_vrm", slot_id="headgear")
        del fixture["hair_hat_suppression"]["hat_cavity_sdf"]
        self.assertTrue(any("hat_cavity_sdf" in e for e in validate_schema(fixture, self.modular_schema)))

    def test_reject_eyeline_error_above_2_1_mm(self) -> None:
        fixture = _make_calibration_fixture("realistic_mhr")
        fixture["max_eyeline_error_mm"] = 2.15
        self.assertTrue(any("max_eyeline_error_mm" in e for e in validate_schema(fixture, self.calibration_schema)))

    def test_reject_mirrored_left_view(self) -> None:
        fixture = _make_calibration_fixture("stylized_anime_vrm")
        for view in fixture["views_8"]:
            if view["view_id"] == "body_left":
                view["mirrored"] = True
        self.assertTrue(any("mirrored" in e for e in validate_schema(fixture, self.calibration_schema)))

    def test_reject_wrong_neck_vertex_count(self) -> None:
        mutated_anime = copy.deepcopy(self.neck_seam_spec)
        mutated_anime["archetypes"]["stylized_anime_vrm"]["nominal_ring"].pop()
        self.assertTrue(any("stylized_anime_vrm" in e for e in validate_neck_seam_contract(mutated_anime)))
        mutated_mhr = copy.deepcopy(self.neck_seam_spec)
        mutated_mhr["archetypes"]["realistic_mhr"]["vertex_count"] = 24
        self.assertTrue(any("realistic_mhr" in e for e in validate_neck_seam_contract(mutated_mhr)))

    def test_reject_dual_texture_layout_and_non_monotonic_lod(self) -> None:
        fixture = _make_modular_fixture("stylized_anime_vrm")
        fixture["texture_layout"]["texture_array_slice"] = {"slice_index": 0, "array_layers": 8, "resolution_px": 1024}
        self.assertTrue(any("oneOf" in e for e in validate_schema(fixture, self.modular_schema)))
        bad_lod = _make_modular_fixture("realistic_mhr")
        bad_lod["lod_clearance_mm"] = {"lod0": 2.0, "lod1": 1.5, "lod2": 3.0, "lod3": 4.0}
        self.assertTrue(validate_modular_semantics(bad_lod))


if __name__ == "__main__":
    unittest.main()
