#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, math, re, sys, unicodedata
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.modular_character_guards import MODULAR_GRADING_HARD_CAPS
from scripts.option1_3d_guards import PROP_ENV_GRADING_ANCHOR

SCHEMA_VERSION = "1.0.0"
QA_AUDIT_SCHEMA_VERSION = "2.0.0"
DISCARD_THRESHOLD = 5.0
DEFAULT_PASS_THRESHOLD = 10.0
MIN_PASS_THRESHOLD = 8.5
MIN_RATIONALE_LEN = 25
MIN_PARITY_PROOF_LEN = 40
MIN_EVIDENCE_REF_LEN = 8

GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
VALID_DEFECT_SEVERITIES = frozenset({"critical", "high", "medium", "low"})
SEVERITY_HARD_CAPS: dict[str, float] = {
    "critical": 2.9,
    "high": 4.9,
}
ROLE_SEP_RE = re.compile(r"[\s\-]+")
WHOLE_ANGLE_PLACEHOLDER_RE = re.compile(r"^<[^<>]+>$")
SCAFFOLD_PLACEHOLDER_RE = re.compile(
    r"<(?:replace-|exact-|author|reviewer|enumerate|absolute\s+market|domain|artifact|"
    r"commit|command|path|file|url|todo|tbd|fill|what-was|insert|your-)[^<>]*>",
    re.IGNORECASE,
)
TRIVIAL_PLACEHOLDER_RE = re.compile(
    r"^(?:n/?a|none|tbd|todo|placeholder|example|unknown|wip|fixme|pending|\.\.\.|-+)\.?$",
    re.IGNORECASE,
)

ORACLE_EVIDENCE_TYPES = frozenset({
    "deterministic_oracle",
    "oracle",
    "cli",
    "cli_output",
    "test",
    "unit_test",
    "automated_test",
    "ci",
    "ci_log",
    "qa_check",
    "qa_check_json",
    "qa_json",
    "blender_qa",
    "lint",
    "linter",
    "benchmark",
    "axe",
    "lighthouse",
    "playwright",
    "wcag",
    "build",
    "metric",
    "schema_check",
    "script_output",
})
INSPECTION_EVIDENCE_TYPES = frozenset({
    "direct_inspection",
    "visual_inspection",
    "render_inspection",
    "visual",
    "render",
    "screenshot",
    "turntable",
    "playtest",
    "visual_diff",
    "manual_review",
    "manual_inspection",
    "code_review",
    "diff_review",
    "critique",
    "multimodal_review",
    "inspection",
})

RELATIVE_INFLATION_RE = re.compile(
    r"(?:"
    r"(?:(?:much|way|far|considerably|significantly|substantially|markedly|dramatically|vastly)\s+)?"
    r"(?:better|stronger|cleaner|more\s+polished|higher\s+quality)\s+(?:than|over|vs\.?|versus)\s+"
    r"(?:the\s+)?(?:previous|last|prior|earlier|before|v\d+|iteration|round|attempt|draft)|"
    r"improv(?:ed|ement|ing)\s+(?:over|from|since|vs\.?|versus|compared\s+to)|"
    r"(?:big|huge|major|massive|great|dramatic|significant)\s+(?:improvement|step\s+up|leap)|"
    r"step\s+up(?:\s+(?:from|over|compared))?|"
    r"(?:big|huge|major|massive)\s+leap|"
    r"(?:clear|big|major|huge)\s+leap\s+(?:over|beyond|from|past)\s+"
    r"(?:the\s+)?(?:prior|previous|last|earlier|draft|round|iteration|v\d+)|"
    r"(?:miles|far|way|significantly)\s+ahead\s+of\s+"
    r"(?:the\s+)?(?:prior|previous|last|earlier|initial|draft|round|iteration|v\d+)|"
    r"relative\s+to\s+(?:the\s+)?(?:prior|previous|last|earlier|initial|round|iteration|v\d+|draft)|"
    r"reflect(?:s|ing)?\s+(?:the\s+)?progress|"
    r"compared\s+to\s+(?:the\s+)?(?:previous|last|prior|earlier|v\d+|iteration|round|attempt|draft)|"
    r"(?:versus|vs\.?)\s+(?:the\s+)?(?:previous|last|prior|earlier|v\d+|iteration|round|attempt|draft)|"
    r"\bup\s+from\s+\d+(?:\.\d+)?\b|"
    r"(?:fixes|changes|work)\s+since\s+(?:the\s+)?(?:previous|last|prior|earlier|v\d+|iteration|round|attempt|draft)|"
    r"progress\s+(?:warrants|earns|deserves|justifies)"
    r")",
    re.IGNORECASE,
)

HARD_CAP_DEFECTS: dict[str, float] = {
    "improper_texture_mapping": 2.9,
    "uv_stretch_or_overlap": 2.9,
    "broken_face_uv_contract": 2.9,
    "inverted_or_broken_normals": 2.9,
    "z_fighting": 2.9,
    "floating_or_detached_parts": 2.9,
    "broken_skin_weights": 2.9,
    "layout_overflow_or_clipping": 2.9,
    "broken_responsive_viewport": 2.9,
    "broken_core_user_flow": 2.9,
    "a11y_blocker_wcag_fail": 2.9,
    "unverified_render": 2.9,
    "broken_build_or_tests": 2.9,
    "tautological_or_fake_tests": 2.9,
    "broken_invariant_or_security_vuln": 2.9,
    "canon_contradiction": 2.9,
    "hallucinated_path_or_api": 2.9,
    "non_actionable_vagueness": 2.9,
    "unverified_evidence": 2.9,
    "placeholder_or_stub_artifact": 2.9,
    "critical_contract_violation": 2.9,
    "retro_low_poly_sm64_tier": 3.9,
    "raw_ai_triangle_soup": 3.9,
    "non_manifold_or_open_holes": 3.9,
    "baked_lighting_in_albedo": 4.9,
    "silhouette_mismatch": 4.9,
    "generic_ai_slop_template": 4.9,
    "missing_error_empty_loading_states": 4.9,
    "cwv_budget_fail": 4.9,
    "ai_cliche_filler": 4.9,
    "dead_or_redundant_code": 6.9,
    **MODULAR_GRADING_HARD_CAPS,
}

DEFECT_HARD_CAPS = HARD_CAP_DEFECTS

_COMMON_3D_CRITICAL_CAP_FLAGS: tuple[str, ...] = (
    "improper_texture_mapping", "uv_stretch_or_overlap", "inverted_or_broken_normals",
    "z_fighting", "floating_or_detached_parts", "broken_skin_weights",
    "garment_poke_through_in_rom", "modular_seam_crack", "rigid_hardware_warp",
    "license_quarantine_violation", "unverified_evidence", "placeholder_or_stub_artifact",
    "critical_contract_violation",
)
_COMMON_3D_OTHER_CAP_FLAGS: tuple[str, ...] = (
    "retro_low_poly_sm64_tier", "raw_ai_triangle_soup", "non_manifold_or_open_holes",
    "outline_normal_crack", "marshmallow_fit_violation", "baked_lighting_in_albedo",
    "silhouette_mismatch", "unmerged_modular_drawcall_budget",
)

DOMAIN_ANCHORS: dict[str, dict[str, Any]] = {
    "realistic_3d_humanoid": {
        "label": "Realistic 3D Humanoid & Hero Character",
        "benchmark_10": (
            "Grand Theft Auto VI / flagship AAA hero character quality (anatomical proportion, "
            "pore/eye/hair fidelity, clean 3-loop deformation topology, spotless UV/PBR baking, "
            "natural extreme-pose rigging)"
        ),
        "discard_below_4": (
            "Super Mario 64 / crude low-poly blockout proportions, boxy/melted silhouette, "
            "unretouched AI triangle soup"
        ),
        "critical_cap_flags": list(_COMMON_3D_CRITICAL_CAP_FLAGS),
        "other_cap_flags": list(_COMMON_3D_OTHER_CAP_FLAGS),
    },
    "stylized_3d_character": {
        "label": "Stylized 3D Character & Modular Asset",
        "benchmark_10": (
            "Infinity Nikki / Genshin Impact / Pixar-grade stylized craft (crisp welded outlines, "
            "exact UV/material fidelity across complexions and trims, zero clipping/seams, expressive blendshapes)"
        ),
        "discard_below_4": (
            "Crude placeholder / early-3D look, melted AI hair or face, boxy silhouette, "
            "unretouched AI triangle soup"
        ),
        "critical_cap_flags": [
            *_COMMON_3D_CRITICAL_CAP_FLAGS[:2],
            "broken_face_uv_contract",
            *_COMMON_3D_CRITICAL_CAP_FLAGS[2:],
        ],
        "other_cap_flags": list(_COMMON_3D_OTHER_CAP_FLAGS),
    },
    "3d_prop_environment": PROP_ENV_GRADING_ANCHOR,
    "web_app_ui": {
        "label": "Web, Launcher, HUD & App UI",
        "benchmark_10": (
            "Linear / Stripe / Apple flagship craft (unmistakable product identity, zero AI slop, "
            "WCAG 2.2 AA+, CWV green, tactile responsive polish across viewports and themes)"
        ),
        "discard_below_4": (
            "Generic template / AI-slop cards, mismatched hierarchy, broken visual polish or layout clipping"
        ),
        "critical_cap_flags": [
            "layout_overflow_or_clipping",
            "broken_responsive_viewport",
            "broken_core_user_flow",
            "a11y_blocker_wcag_fail",
            "unverified_render",
            "unverified_evidence",
            "placeholder_or_stub_artifact",
            "critical_contract_violation",
        ],
        "other_cap_flags": [
            "generic_ai_slop_template",
            "missing_error_empty_loading_states",
            "cwv_budget_fail",
        ],
    },
    "engineering_code": {
        "label": "Gameplay, Engine, Tooling & Pipeline Engineering",
        "benchmark_10": (
            "Production staff-engineer bar (zero defects, real non-mocked verification, "
            "minimal clean diff, security-hardened, zero dead or redundant code)"
        ),
        "discard_below_4": (
            "Fragile/hacky implementation with missing error handling, tautological tests, or broken edge cases"
        ),
        "critical_cap_flags": [
            "broken_build_or_tests",
            "tautological_or_fake_tests",
            "broken_invariant_or_security_vuln",
            "unverified_evidence",
            "placeholder_or_stub_artifact",
            "critical_contract_violation",
        ],
        "other_cap_flags": [
            "dead_or_redundant_code",
        ],
    },
    "writing_narrative_spec": {
        "label": "Narrative, Localization, Governance & Technical Specs",
        "benchmark_10": (
            "Published / award-grade craft (zero contradictions, crisp concrete specificity, "
            "executable without guessing)"
        ),
        "discard_below_4": (
            "Generic prose, vague hand-waving, tonal mismatch, or hallucinated APIs/paths"
        ),
        "critical_cap_flags": [
            "canon_contradiction",
            "hallucinated_path_or_api",
            "non_actionable_vagueness",
            "unverified_evidence",
            "placeholder_or_stub_artifact",
            "critical_contract_violation",
        ],
        "other_cap_flags": [
            "ai_cliche_filler",
        ],
    },
}

VALID_DOMAINS = tuple(DOMAIN_ANCHORS.keys())
BLENDER_QA_DOMAINS = ("realistic_3d_humanoid", "stylized_3d_character", "3d_prop_environment")
UNCONDITIONAL_3D_MESH_EXTENSIONS = frozenset({
    ".glb",
    ".gltf",
    ".fbx",
    ".vrm",
    ".blend",
    ".usd",
    ".usdz",
})
VISUAL_ARTIFACT_EXTENSIONS = frozenset({
    ".glb",
    ".gltf",
    ".fbx",
    ".vrm",
    ".blend",
    ".obj",
    ".usd",
    ".usdz",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".exr",
    ".tga",
    ".ktx2",
    ".dds",
    ".tif",
    ".tiff",
    ".psd",
    ".svg",
    ".hdr",
    ".mp4",
    ".webm",
})
VISUAL_ARTIFACT_ROOT_SEGMENTS = frozenset({
    "assets",
    "public",
    "viewer",
    "models",
    "textures",
    "sprites",
    "renders",
    "art",
    "ui",
    "product",
})


def normalize_role(role: str | None) -> str:
    if not isinstance(role, str):
        return ""
    nfkc = unicodedata.normalize("NFKC", role.strip())
    return ROLE_SEP_RE.sub("_", nfkc.lower()).strip("_")


def _is_ascii_role(role: Any) -> bool:
    if not isinstance(role, str):
        return False
    nfkc = unicodedata.normalize("NFKC", role.strip())
    return bool(nfkc) and nfkc.isascii()


def normalize_artifact_path(path_str: str) -> str:
    cleaned = path_str.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.rstrip("/")


def has_visual_asset_artifacts(artifacts: list[str] | tuple[str, ...]) -> bool:
    for item in artifacts:
        if not isinstance(item, str) or not item.strip():
            continue
        norm = normalize_artifact_path(item).lower()
        p = Path(norm)
        if p.suffix in UNCONDITIONAL_3D_MESH_EXTENSIONS:
            return True
        if p.suffix in VISUAL_ARTIFACT_EXTENSIONS and bool(set(p.parts[:-1]) & VISUAL_ARTIFACT_ROOT_SEGMENTS):
            return True
    return False


def validate_grading_binding(
    grading_payload: Any,
    *,
    expected_author_role: str | None = None,
    expected_artifacts: list[str] | tuple[str, ...] | None = None,
    expected_commit_sha: str | None = None,
    allowed_domains: list[str] | tuple[str, ...] | set[str] | frozenset[str] | None = None,
    expected_reviewer_model: str | None = None,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(grading_payload, dict):
        return ["grading_report payload must be a JSON object"]

    if expected_author_role:
        exp_role = normalize_role(expected_author_role)
        got_role = normalize_role(grading_payload.get("author_role"))
        if not _is_ascii_role(grading_payload.get("author_role")):
            errors.append("grading_report.author_role must contain ASCII characters only")
        elif exp_role and got_role != exp_role:
            errors.append(
                f"grading_report.author_role ({grading_payload.get('author_role')!r}) "
                f"does not match expected author role ({expected_author_role!r})"
            )

    if expected_artifacts:
        raw_paths = grading_payload.get("artifact_paths")
        graded_norm = (
            {normalize_artifact_path(p) for p in raw_paths if isinstance(p, str) and p.strip()}
            if isinstance(raw_paths, list)
            else set()
        )
        for art in expected_artifacts:
            if not isinstance(art, str) or not art.strip():
                continue
            norm_a = normalize_artifact_path(art)
            if norm_a not in graded_norm:
                errors.append(
                    f"grading_report.artifact_paths does not cover expected artifact {art!r}"
                )

    if expected_commit_sha and isinstance(expected_commit_sha, str) and expected_commit_sha.strip():
        got_sha = grading_payload.get("commit_sha")
        if not isinstance(got_sha, str) or not got_sha.strip():
            errors.append(
                f"grading_report.commit_sha is required when handoff/gate specifies commit_sha ({expected_commit_sha!r})"
            )
        else:
            e_sha = expected_commit_sha.strip().lower()
            g_sha = got_sha.strip().lower()
            sha_ok = e_sha == g_sha or (
                len(e_sha) >= 7
                and len(g_sha) >= 7
                and (e_sha.startswith(g_sha) or g_sha.startswith(e_sha))
            )
            if not sha_ok:
                errors.append(
                    f"grading_report.commit_sha ({got_sha!r}) does not match handoff/gate commit_sha ({expected_commit_sha!r})"
                )

    if allowed_domains:
        got_dom = grading_payload.get("domain")
        if got_dom not in allowed_domains:
            errors.append(
                f"grading_report.domain ({got_dom!r}) is not allowed for this role/gate "
                f"(allowed: {sorted(allowed_domains)})"
            )

    if expected_reviewer_model and isinstance(expected_reviewer_model, str) and expected_reviewer_model.strip():
        got_rm = grading_payload.get("reviewer_model")
        if not isinstance(got_rm, str) or got_rm.strip().lower() != expected_reviewer_model.strip().lower():
            errors.append(
                f"grading_report.reviewer_model ({got_rm!r}) does not match expected runtime reviewer model "
                f"({expected_reviewer_model!r})"
            )

    return errors


def detect_model_family(model_id: str | None) -> str:
    if not isinstance(model_id, str) or not model_id.strip():
        return "unknown"
    low = model_id.strip().lower()
    if low.startswith("gemini"):
        return "gemini"
    if low.startswith("claude") or "anthropic" in low:
        return "claude"
    if low.startswith(("gpt-", "codex", "o1", "o3", "o4")) or "openai" in low:
        return "openai"
    if low.startswith("grok") or "xai" in low:
        return "xai"
    return "unknown"


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _is_placeholder_text(val: Any) -> bool:
    if not isinstance(val, str):
        return True
    stripped = val.strip()
    if not stripped:
        return True
    if WHOLE_ANGLE_PLACEHOLDER_RE.fullmatch(stripped):
        return True
    if SCAFFOLD_PLACEHOLDER_RE.search(stripped):
        return True
    if TRIVIAL_PLACEHOLDER_RE.fullmatch(stripped):
        return True
    return False


def evaluate_grading_report(
    payload: Any,
    *,
    pass_threshold: float | None = None,
    require_cross_family: bool = False,
    allow_single_family: bool = False,
    expected_reviewer_model: str | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(payload, dict):
        return {
            "schema_version": SCHEMA_VERSION,
            "grading_id": None,
            "domain": None,
            "benchmark_10_anchor": "",
            "valid": False,
            "verdict": "REJECT",
            "action": "REJECT",
            "raw_score": None,
            "final_score": None,
            "pass_threshold": DEFAULT_PASS_THRESHOLD,
            "discard_threshold": DISCARD_THRESHOLD,
            "previous_score": None,
            "delta_vs_previous": None,
            "effective_defect_flags": [],
            "applied_caps": [],
            "was_clamped": False,
            "relative_inflation_detected": False,
            "author_role_normalized": "",
            "reviewer_role_normalized": "",
            "author_model": None,
            "author_family": "unknown",
            "reviewer_model": None,
            "reviewer_family": "unknown",
            "cross_family_verified": False,
            "verified_evidence_count": 0,
            "gaps_to_10": [],
            "trigger_deep_research": False,
            "errors": ["Grading report payload must be a JSON object"],
            "warnings": [],
        }

    if "pass_threshold" in payload:
        errors.append(
            "Report payload cannot define or lower pass_threshold; pass threshold must be supplied by the caller/CLI"
        )

    effective_pass_threshold = DEFAULT_PASS_THRESHOLD
    if pass_threshold is not None:
        if not _is_number(pass_threshold):
            errors.append("Caller pass_threshold must be a finite number")
        else:
            effective_pass_threshold = round(float(pass_threshold), 2)
            if effective_pass_threshold < MIN_PASS_THRESHOLD or effective_pass_threshold > 10.0:
                errors.append(
                    f"Caller pass_threshold must be between {MIN_PASS_THRESHOLD} and 10.0 (got {effective_pass_threshold})"
                )

    if payload.get("schema_version") != SCHEMA_VERSION:
        errors.append(
            f"schema_version must be '{SCHEMA_VERSION}' (got {payload.get('schema_version')!r})"
        )

    grading_id = payload.get("grading_id")
    if not isinstance(grading_id, str) or _is_placeholder_text(grading_id):
        errors.append("grading_id must be a concrete non-placeholder string")

    domain = payload.get("domain")
    if not isinstance(domain, str) or domain not in DOMAIN_ANCHORS:
        errors.append(f"domain must be one of {list(VALID_DOMAINS)} (got {domain!r})")

    artifact_paths = payload.get("artifact_paths")
    if not isinstance(artifact_paths, list) or not artifact_paths:
        errors.append("artifact_paths must be a non-empty list of concrete artifact paths")
    else:
        for idx, path_item in enumerate(artifact_paths):
            if not isinstance(path_item, str) or _is_placeholder_text(path_item):
                errors.append(
                    f"artifact_paths[{idx}] must be a concrete non-placeholder path (got {path_item!r})"
                )

    author_role = payload.get("author_role")
    reviewer_role = payload.get("reviewer_role")
    author_role_norm = normalize_role(author_role)
    reviewer_role_norm = normalize_role(reviewer_role)
    if not author_role_norm or _is_placeholder_text(author_role):
        errors.append("author_role must be a concrete non-empty string")
    elif not _is_ascii_role(author_role):
        errors.append("author_role: Role identifier must contain ASCII characters only")
    if not reviewer_role_norm or _is_placeholder_text(reviewer_role):
        errors.append("reviewer_role must be a concrete non-empty string")
    elif not _is_ascii_role(reviewer_role):
        errors.append("reviewer_role: Role identifier must contain ASCII characters only")
    if author_role_norm and reviewer_role_norm and author_role_norm == reviewer_role_norm:
        errors.append(
            f"Self-review forbidden: author_role ({author_role!r}) and reviewer_role ({reviewer_role!r}) "
            f"normalize to the same role ({author_role_norm!r})"
        )

    commit_sha = payload.get("commit_sha")
    if commit_sha is not None:
        if not isinstance(commit_sha, str) or not GIT_SHA_RE.match(commit_sha.strip()):
            errors.append("commit_sha must be a 7-40 hex character git SHA when provided")

    raw_score_val = payload.get("raw_score")
    raw_score: float | None = None
    if not _is_number(raw_score_val):
        errors.append("raw_score must be a finite number in [0.0, 10.0]")
    else:
        raw_score = round(float(raw_score_val), 2)
        if raw_score < 0.0 or raw_score > 10.0:
            errors.append(f"raw_score must be in [0.0, 10.0] (got {raw_score})")

    previous_score_val = payload.get("previous_score")
    previous_score: float | None = None
    if previous_score_val is not None:
        if not _is_number(previous_score_val):
            errors.append("previous_score must be a finite number in [0.0, 10.0] when provided")
        else:
            previous_score = round(float(previous_score_val), 2)
            if previous_score < 0.0 or previous_score > 10.0:
                errors.append(f"previous_score must be in [0.0, 10.0] (got {previous_score})")

    author_model = payload.get("author_model")
    reviewer_model = payload.get("reviewer_model")
    if author_model is not None and (not isinstance(author_model, str) or _is_placeholder_text(author_model)):
        errors.append("author_model must be a concrete model ID when provided")
    if reviewer_model is not None and (not isinstance(reviewer_model, str) or _is_placeholder_text(reviewer_model)):
        errors.append("reviewer_model must be a concrete model ID when provided")
    if (
        expected_reviewer_model is not None
        and isinstance(expected_reviewer_model, str)
        and expected_reviewer_model.strip()
    ):
        if (
            not isinstance(reviewer_model, str)
            or reviewer_model.strip().lower() != expected_reviewer_model.strip().lower()
        ):
            errors.append(
                f"reviewer_model ({reviewer_model!r}) does not match expected runtime reviewer model "
                f"({expected_reviewer_model!r})"
            )
    author_family = detect_model_family(author_model if isinstance(author_model, str) else None)
    reviewer_family = detect_model_family(reviewer_model if isinstance(reviewer_model, str) else None)
    cross_family_verified = (
        author_family != "unknown"
        and reviewer_family != "unknown"
        and author_family != reviewer_family
    )

    evidence = payload.get("evidence")
    unique_verified_pairs: set[tuple[str, str]] = set()
    verified_oracle_pairs: set[tuple[str, str]] = set()
    verified_inspection_pairs: set[tuple[str, str]] = set()
    if not isinstance(evidence, list) or not evidence:
        errors.append("evidence must be a non-empty list of concrete evidence records")
    else:
        for idx, item in enumerate(evidence):
            if not isinstance(item, dict):
                errors.append(f"evidence[{idx}] must be an object")
                continue
            ev_type = item.get("type")
            ev_ref = item.get("ref")
            ev_verified = item.get("verified")
            ev_summary = item.get("summary")
            type_ok = isinstance(ev_type, str) and not _is_placeholder_text(ev_type)
            ref_ok = (
                isinstance(ev_ref, str)
                and not _is_placeholder_text(ev_ref)
                and len(ev_ref.strip()) >= MIN_EVIDENCE_REF_LEN
            )
            if not type_ok:
                errors.append(f"evidence[{idx}].type must be a concrete non-empty string")
            if not ref_ok:
                errors.append(
                    f"evidence[{idx}].ref must be a concrete non-placeholder reference "
                    f"(>= {MIN_EVIDENCE_REF_LEN} chars, got {ev_ref!r})"
                )
            if ev_summary is not None and (not isinstance(ev_summary, str) or _is_placeholder_text(ev_summary)):
                errors.append(f"evidence[{idx}].summary cannot be a placeholder string")
            if not isinstance(ev_verified, bool):
                errors.append(f"evidence[{idx}].verified must be a boolean")
            elif ev_verified and type_ok and ref_ok:
                ev_type_norm = ROLE_SEP_RE.sub("_", ev_type.strip().lower()).strip("_")
                pair = (ev_type_norm, ev_ref.strip())
                unique_verified_pairs.add(pair)
                if ev_type_norm in ORACLE_EVIDENCE_TYPES:
                    verified_oracle_pairs.add(pair)
                elif ev_type_norm in INSPECTION_EVIDENCE_TYPES:
                    verified_inspection_pairs.add(pair)

    verified_evidence_count = len(unique_verified_pairs)

    raw_defect_flags = payload.get("defect_flags")
    effective_flags: set[str] = set()
    if raw_defect_flags is None:
        raw_defect_flags = []
    if not isinstance(raw_defect_flags, list):
        errors.append("defect_flags must be a list of known defect flag names")
    else:
        for flag in raw_defect_flags:
            if not isinstance(flag, str) or flag not in HARD_CAP_DEFECTS:
                errors.append(f"Unknown defect_flag: {flag!r}")
            else:
                effective_flags.add(flag)

    defects_raw = payload.get("defects", [])
    if defects_raw is None:
        defects_raw = []
    defects_list: list[dict[str, Any]] = []
    severity_caps_triggered: set[str] = set()
    if not isinstance(defects_raw, list):
        errors.append("defects must be a list of defect objects when provided")
    else:
        for idx, defect in enumerate(defects_raw):
            if not isinstance(defect, dict):
                errors.append(f"defects[{idx}] must be an object")
                continue
            defects_list.append(defect)
            sev = defect.get("severity")
            if sev is not None and sev not in VALID_DEFECT_SEVERITIES:
                errors.append(
                    f"defects[{idx}].severity must be one of {sorted(VALID_DEFECT_SEVERITIES)} (got {sev!r})"
                )
            elif isinstance(sev, str) and sev in SEVERITY_HARD_CAPS:
                severity_caps_triggered.add(sev)
            d_flag = defect.get("flag")
            if d_flag is not None and (not isinstance(d_flag, str) or not d_flag.strip()):
                d_flag = None
            if d_flag is not None:
                if d_flag not in HARD_CAP_DEFECTS:
                    errors.append(f"defects[{idx}].flag unknown: {d_flag!r}")
                else:
                    effective_flags.add(d_flag)
            elif sev in ("critical", "high"):
                errors.append(
                    f"defects[{idx}]: critical/high defect entry must specify a canonical defect flag"
                )
                if sev == "critical":
                    effective_flags.add("critical_contract_violation")
            d_desc = defect.get("description")
            if d_desc is not None and (not isinstance(d_desc, str) or _is_placeholder_text(d_desc)):
                errors.append(f"defects[{idx}].description must be concrete text")

    if verified_evidence_count == 0:
        effective_flags.add("unverified_evidence")

    gaps_to_10_raw = payload.get("gaps_to_10")
    gaps_to_10: list[str] = []
    if not isinstance(gaps_to_10_raw, list):
        errors.append("gaps_to_10 must be a list of concrete strings")
    else:
        for idx, g in enumerate(gaps_to_10_raw):
            if not isinstance(g, str) or _is_placeholder_text(g):
                errors.append(f"gaps_to_10[{idx}] must be a concrete non-placeholder string")
            else:
                gaps_to_10.append(g.strip())

    rationale = payload.get("rationale")
    if not isinstance(rationale, str) or _is_placeholder_text(rationale):
        errors.append("rationale must be a concrete non-placeholder explanation")
        rationale_str = ""
    else:
        rationale_str = rationale.strip()
        if len(rationale_str) < MIN_RATIONALE_LEN:
            errors.append(
                f"rationale must be at least {MIN_RATIONALE_LEN} characters of concrete market-anchored critique "
                f"(got {len(rationale_str)})"
            )

    parity_proof_raw = payload.get("market_benchmark_parity_proof")
    parity_proof = ""
    if parity_proof_raw is not None:
        if not isinstance(parity_proof_raw, str):
            errors.append("market_benchmark_parity_proof must be a string when provided")
        elif parity_proof_raw.strip():
            if _is_placeholder_text(parity_proof_raw):
                errors.append("market_benchmark_parity_proof cannot be a placeholder or trivial string")
            else:
                parity_proof = parity_proof_raw.strip()

    applied_caps: list[dict[str, Any]] = [
        {"flag": flag, "cap": HARD_CAP_DEFECTS[flag]}
        for flag in sorted(effective_flags)
    ]
    for sev in sorted(severity_caps_triggered):
        applied_caps.append({"flag": f"severity:{sev}", "cap": SEVERITY_HARD_CAPS[sev]})

    final_score: float | None = None
    was_clamped = False
    if raw_score is not None and 0.0 <= raw_score <= 10.0:
        max_cap = min([10.0] + [c["cap"] for c in applied_caps])
        final_score = round(min(raw_score, max_cap), 2)
        was_clamped = final_score < raw_score

    relative_inflation_detected = False
    if (
        rationale_str
        and raw_score is not None
        and raw_score >= 7.0
        and RELATIVE_INFLATION_RE.search(rationale_str)
        and (previous_score is not None or len(effective_flags) > 0 or len(gaps_to_10) == 0)
    ):
        relative_inflation_detected = True
        errors.append(
            "Relative-improvement inflation detected: scores must be anchored strictly against absolute "
            "10/10 commercial market leaders, never justified by improvement over a previous iteration"
        )

    if previous_score is not None and raw_score is not None:
        if previous_score < DISCARD_THRESHOLD and raw_score >= 7.0:
            relative_inflation_detected = True
            errors.append(
                "Previous score was < 5.0 (DISCARD); rebuilt work must be graded fresh without carrying forward previous_score as an anchor"
            )
        elif final_score is not None and round(final_score - previous_score, 2) >= 3.0:
            oracle_refs = {ref.lower() for _, ref in verified_oracle_pairs}
            inspection_refs = {ref.lower() for _, ref in verified_inspection_pairs}
            distinct_refs = {ref.lower() for _, ref in unique_verified_pairs}
            has_distinct_pair = any(o != i for o in oracle_refs for i in inspection_refs)
            if not (
                cross_family_verified
                and len(distinct_refs) >= 3
                and has_distinct_pair
            ):
                relative_inflation_detected = True
                errors.append(
                    "Score jump >= +3.0 requires verified cross-family re-grade with at least 3 distinct verified evidence items (oracle + inspection)"
                )

    if final_score is not None:
        if final_score < 10.0 and len(gaps_to_10) == 0:
            errors.append(
                f"gaps_to_10 must be a non-empty list of concrete missing items whenever final_score < 10.0 "
                f"(final_score={final_score})"
            )
        if final_score >= 10.0:
            if len(gaps_to_10) > 0:
                errors.append(
                    f"10.0/10 score cannot have non-empty gaps_to_10 (got {len(gaps_to_10)} gaps)"
                )
            if len(defects_list) > 0:
                errors.append(
                    f"10.0/10 score cannot have non-empty defects list (got {len(defects_list)} defect(s))"
                )
            distinct_verified_refs = {ref.lower() for _, ref in unique_verified_pairs}
            oracle_refs = {ref.lower() for _, ref in verified_oracle_pairs}
            inspection_refs = {ref.lower() for _, ref in verified_inspection_pairs}
            has_distinct_oracle_and_inspection = any(
                o != i for o in oracle_refs for i in inspection_refs
            )
            if len(distinct_verified_refs) < 2:
                errors.append(
                    f"10.0/10 score requires at least 2 distinct verified evidence items with distinct refs "
                    f"(got {len(distinct_verified_refs)})"
                )
            if not has_distinct_oracle_and_inspection:
                errors.append(
                    "10.0/10 score requires at least one verified oracle-type evidence item and one verified "
                    "inspection/render-type evidence item with distinct ref strings"
                )
            if len(parity_proof) < MIN_PARITY_PROOF_LEN:
                errors.append(
                    f"10.0/10 score requires concrete non-placeholder market_benchmark_parity_proof "
                    f"(>= {MIN_PARITY_PROOF_LEN} chars) proving parity with the 10/10 commercial benchmark"
                )
            if effective_flags:
                errors.append("10.0/10 score cannot have any active defect flags")

        would_accept = final_score >= effective_pass_threshold
        needs_cross_family = (
            require_cross_family or would_accept or final_score >= 10.0
        ) and (not allow_single_family)
        if needs_cross_family and not cross_family_verified:
            if author_family == "unknown" or reviewer_family == "unknown":
                errors.append(
                    "Both author_model and reviewer_model must identify known model families for ACCEPT / 10.0 / "
                    "cross-family verification (pass --allow-single-family only when explicitly attested)"
                )
            else:
                errors.append(
                    f"Cross-family review required: author_model ({author_family}) and reviewer_model "
                    f"({reviewer_family}) belong to the same model family (pass --allow-single-family only when attested)"
                )
        elif not cross_family_verified:
            if author_family == "unknown" or reviewer_family == "unknown":
                warnings.append(
                    "Model family not verified for author_model and/or reviewer_model; cross-family verification incomplete"
                )
            else:
                warnings.append(
                    f"Same-family review detected ({author_family} -> {reviewer_family}); cross-family review required for ACCEPT"
                )
    elif require_cross_family and not allow_single_family and not cross_family_verified:
        errors.append("Cross-family verification failed: author_model and reviewer_model must be distinct known families")

    delta_vs_previous: float | None = None
    if final_score is not None and previous_score is not None:
        delta_vs_previous = round(final_score - previous_score, 2)

    valid = len(errors) == 0
    if not valid or final_score is None:
        verdict = "REJECT"
        action = "REJECT"
        trigger_deep_research = False
    elif final_score < DISCARD_THRESHOLD:
        verdict = "FAIL"
        action = "DISCARD"
        trigger_deep_research = True
    elif final_score >= effective_pass_threshold:
        verdict = "PASS"
        action = "ACCEPT"
        trigger_deep_research = False
    else:
        verdict = "FAIL"
        action = "ITERATE"
        trigger_deep_research = False

    anchor_info = DOMAIN_ANCHORS.get(domain, {}) if isinstance(domain, str) else {}
    return {
        "schema_version": SCHEMA_VERSION,
        "grading_id": grading_id,
        "domain": domain,
        "benchmark_10_anchor": anchor_info.get("benchmark_10", ""),
        "valid": valid,
        "verdict": verdict,
        "action": action,
        "raw_score": raw_score,
        "final_score": final_score,
        "pass_threshold": effective_pass_threshold,
        "discard_threshold": DISCARD_THRESHOLD,
        "previous_score": previous_score,
        "delta_vs_previous": delta_vs_previous,
        "effective_defect_flags": sorted(effective_flags),
        "applied_caps": applied_caps,
        "was_clamped": was_clamped,
        "relative_inflation_detected": relative_inflation_detected,
        "author_role_normalized": author_role_norm,
        "reviewer_role_normalized": reviewer_role_norm,
        "author_model": author_model,
        "author_family": author_family,
        "reviewer_model": reviewer_model,
        "reviewer_family": reviewer_family,
        "cross_family_verified": cross_family_verified,
        "verified_evidence_count": verified_evidence_count,
        "gaps_to_10": gaps_to_10,
        "trigger_deep_research": trigger_deep_research,
        "errors": errors,
        "warnings": warnings,
    }


def _scan_error_lines_for_flags(error_lines: list[str]) -> set[str]:
    flags: set[str] = set()
    for raw_line in error_lines:
        if not isinstance(raw_line, str):
            continue
        low = raw_line.lower()
        if "mesh has no faces" in low or "empty mesh" in low or "placeholder_or_stub_artifact" in low:
            flags.add("placeholder_or_stub_artifact")
        if (
            "far outside [0,1]" in low
            or "uv_stretch_or_overlap" in low
            or "severe uv stretch" in low
            or "uv island area distortion" in low
            or "zero-area uv" in low
            or "uv_far_oob" in low
        ):
            flags.add("improper_texture_mapping")
            flags.add("uv_stretch_or_overlap")
        if (
            "improper_texture_mapping" in low
            or "missing texture" in low
            or "empty material slot" in low
            or "is srgb" in low
            or "no uv map" in low
            or "uv_maps == 0" in low
        ):
            flags.add("improper_texture_mapping")
        if "zfighting" in low or "z-fighting" in low or "z_fighting" in low or "coplanar" in low:
            flags.add("z_fighting")
        if "floating_or_detached_parts" in low or "floating" in low or "detached" in low:
            flags.add("floating_or_detached_parts")
        if (
            "inverted_or_broken_normals" in low
            or "inside_out" in low
            or "inside-out" in low
            or "inverted normal" in low
            or "inconsistent normal" in low
            or "inconsistent_normals" in low
        ):
            flags.add("inverted_or_broken_normals")
        if "non_manifold_or_open_holes" in low or "nonmanifold" in low or "non-manifold" in low or "open hole" in low:
            flags.add("non_manifold_or_open_holes")
        if (
            "broken_skin_weights" in low
            or "unweighted" in low
            or "> 4 bone" in low
            or "> 4 influence" in low
            or "weight sum" in low
        ):
            flags.add("broken_skin_weights")
        if "unverified_evidence" in low:
            flags.add("unverified_evidence")
    return flags


def _scan_legacy_object_metrics(qa_payload: dict[str, Any]) -> set[str]:
    flags: set[str] = set()
    objects_val = qa_payload.get("objects")
    metric_dicts: list[dict[str, Any]] = []
    if isinstance(objects_val, dict):
        for val in objects_val.values():
            if isinstance(val, dict):
                metric_dicts.append(val)
    for metrics in metric_dicts:
        faces_val = metrics.get("faces")
        if _is_number(faces_val) and float(faces_val) <= 0:
            flags.add("placeholder_or_stub_artifact")
        uv_maps = metrics.get("uv_maps")
        if _is_number(uv_maps) and float(uv_maps) == 0:
            flags.add("improper_texture_mapping")
        inside_out = metrics.get("inside_out_islands")
        inconsistent = metrics.get("inconsistent_normals_edges")
        if (_is_number(inside_out) and float(inside_out) > 0) or (
            _is_number(inconsistent) and float(inconsistent) > 0
        ):
            flags.add("inverted_or_broken_normals")
        nonmanifold = metrics.get("nonmanifold_edges")
        if _is_number(nonmanifold) and float(nonmanifold) > 0:
            flags.add("non_manifold_or_open_holes")
        uv_stretch = metrics.get("uv_stretched_area_pct")
        if _is_number(uv_stretch) and float(uv_stretch) > 8.0:
            flags.add("improper_texture_mapping")
            flags.add("uv_stretch_or_overlap")
        uv_far_oob = metrics.get("uv_far_oob_pct")
        if _is_number(uv_far_oob) and float(uv_far_oob) > 1.0:
            flags.add("improper_texture_mapping")
            flags.add("uv_stretch_or_overlap")
        uv_overlap = metrics.get("uv_overlap_pct")
        if _is_number(uv_overlap) and float(uv_overlap) > 10.0:
            flags.add("uv_stretch_or_overlap")
    return flags


def map_blender_qa_to_defect_flags(
    qa_payload: dict[str, Any],
    *,
    legacy: bool = False,
) -> list[str]:
    if not isinstance(qa_payload, dict) or qa_payload.get("ok") is not True:
        return []

    flags: set[str] = set()
    skipped_raw = qa_payload.get("skipped_checks")
    skipped_checks = [str(s) for s in skipped_raw] if isinstance(skipped_raw, list) else []
    full_qa_verified = qa_payload.get("full_qa_verified")

    if "hard_cap_defects" in qa_payload:
        hcd = qa_payload.get("hard_cap_defects")
        if isinstance(hcd, list):
            for item in hcd:
                if isinstance(item, str) and item in HARD_CAP_DEFECTS:
                    flags.add(item)
        if full_qa_verified is not True or bool(skipped_checks):
            flags.add("unverified_evidence")
        err_list = qa_payload.get("errors")
        if isinstance(err_list, list):
            flags.update(_scan_error_lines_for_flags(err_list))
        zf = qa_payload.get("zfighting")
        if isinstance(zf, list) and len(zf) > 0:
            flags.add("z_fighting")
        fl = qa_payload.get("floating")
        if isinstance(fl, list) and len(fl) > 0:
            flags.add("floating_or_detached_parts")
        return sorted(flags)

    if not legacy:
        return []

    if full_qa_verified is False or bool(skipped_checks):
        flags.add("unverified_evidence")
    err_list = qa_payload.get("errors")
    if isinstance(err_list, list):
        flags.update(_scan_error_lines_for_flags(err_list))
    flags.update(_scan_legacy_object_metrics(qa_payload))
    zf = qa_payload.get("zfighting")
    if isinstance(zf, list) and len(zf) > 0:
        flags.add("z_fighting")
    fl = qa_payload.get("floating")
    if isinstance(fl, list) and len(fl) > 0:
        flags.add("floating_or_detached_parts")
    return sorted(flags)


def _reject_qa_audit(
    domain: str,
    anchor: str,
    errors: list[str],
    *,
    skipped_checks: list[str] | None = None,
    warnings: list[str] | None = None,
    qa_passed_raw: bool = False,
) -> dict[str, Any]:
    return {
        "schema_version": QA_AUDIT_SCHEMA_VERSION,
        "domain": domain,
        "benchmark_10_anchor": anchor,
        "valid": False,
        "verdict": "REJECT",
        "action": "REJECT",
        "full_qa_verified": False,
        "skipped_checks": [] if skipped_checks is None else skipped_checks,
        "mapped_defect_flags": [],
        "applied_caps": [],
        "max_allowed_score": 0.0,
        "trigger_deep_research": False,
        "errors": errors,
        "warnings": [] if warnings is None else warnings,
        "qa_passed_raw": qa_passed_raw,
    }


def audit_blender_qa_payload(
    qa_payload: Any,
    domain: str = "realistic_3d_humanoid",
    *,
    legacy: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if domain not in DOMAIN_ANCHORS:
        return _reject_qa_audit(
            domain,
            "",
            [f"Unknown domain: {domain!r} (valid: {list(VALID_DOMAINS)})"],
        )

    anchor = DOMAIN_ANCHORS[domain]["benchmark_10"]

    if not isinstance(qa_payload, dict):
        return _reject_qa_audit(
            domain,
            anchor,
            ["Blender qa_check payload must be a JSON object"],
        )

    qa_passed_raw = bool(qa_payload.get("pass") is True)
    skipped_raw = qa_payload.get("skipped_checks")
    skipped_checks = [str(s) for s in skipped_raw] if isinstance(skipped_raw, list) else []
    qa_warnings_raw = qa_payload.get("warnings")
    if isinstance(qa_warnings_raw, list):
        warnings.extend(str(w) for w in qa_warnings_raw)

    if qa_payload.get("ok") is not True:
        return _reject_qa_audit(
            domain,
            anchor,
            ["qa_check payload ok is not True; QA run did not complete cleanly"],
            skipped_checks=skipped_checks,
            warnings=warnings,
            qa_passed_raw=qa_passed_raw,
        )

    has_primary_contract = "hard_cap_defects" in qa_payload
    if not has_primary_contract and not legacy:
        return _reject_qa_audit(
            domain,
            anchor,
            [
                "qa_check payload is missing authoritative 'hard_cap_defects' field; "
                "re-run upgraded blender-asset-qa/scripts/qa_check.py or pass --legacy"
            ],
            skipped_checks=skipped_checks,
            warnings=warnings,
            qa_passed_raw=qa_passed_raw,
        )

    if has_primary_contract:
        hcd = qa_payload.get("hard_cap_defects")
        if not isinstance(hcd, list):
            errors.append("qa_check payload 'hard_cap_defects' must be a list of strings")
        else:
            for item in hcd:
                if not isinstance(item, str) or item not in HARD_CAP_DEFECTS:
                    errors.append(f"Unknown flag in qa_check 'hard_cap_defects': {item!r}")

    if skipped_raw is not None and not isinstance(skipped_raw, list):
        errors.append("qa_check payload 'skipped_checks' must be a list when provided")

    payload_cap = qa_payload.get("max_market_score_cap")
    if payload_cap is not None:
        if not _is_number(payload_cap):
            errors.append("qa_check payload 'max_market_score_cap' must be a finite number when provided")
        elif float(payload_cap) < 0.0 or float(payload_cap) > 10.0:
            errors.append(
                f"qa_check payload 'max_market_score_cap' must be in [0.0, 10.0] (got {payload_cap})"
            )

    if errors:
        return _reject_qa_audit(
            domain,
            anchor,
            errors,
            skipped_checks=skipped_checks,
            warnings=warnings,
            qa_passed_raw=qa_passed_raw,
        )

    if has_primary_contract:
        full_qa_verified = (qa_payload.get("full_qa_verified") is True) and (not skipped_checks)
    else:
        full_qa_verified = (qa_payload.get("full_qa_verified") is not False) and (not skipped_checks)

    mapped_flags = map_blender_qa_to_defect_flags(qa_payload, legacy=legacy)
    applied_caps = [{"flag": f, "cap": HARD_CAP_DEFECTS[f]} for f in mapped_flags]
    max_allowed = min([10.0] + [c["cap"] for c in applied_caps])
    if has_primary_contract and _is_number(payload_cap):
        max_allowed = min(max_allowed, round(float(payload_cap), 2))
    max_allowed = round(float(max_allowed), 2)

    qa_errors_raw = qa_payload.get("errors")
    qa_error_list = [str(e) for e in qa_errors_raw] if isinstance(qa_errors_raw, list) else []

    if (
        full_qa_verified
        and not mapped_flags
        and not skipped_checks
        and not qa_error_list
        and qa_passed_raw
        and max_allowed >= DEFAULT_PASS_THRESHOLD
    ):
        verdict = "PASS"
        action = "ACCEPT"
        trigger_deep_research = False
    elif max_allowed < DISCARD_THRESHOLD:
        verdict = "FAIL"
        action = "DISCARD"
        trigger_deep_research = True
    else:
        verdict = "FAIL"
        action = "ITERATE"
        trigger_deep_research = False

    return {
        "schema_version": QA_AUDIT_SCHEMA_VERSION,
        "domain": domain,
        "benchmark_10_anchor": anchor,
        "valid": True,
        "verdict": verdict,
        "action": action,
        "full_qa_verified": full_qa_verified,
        "skipped_checks": skipped_checks,
        "mapped_defect_flags": mapped_flags,
        "applied_caps": applied_caps,
        "max_allowed_score": max_allowed,
        "trigger_deep_research": trigger_deep_research,
        "errors": qa_error_list,
        "warnings": warnings,
        "qa_passed_raw": qa_passed_raw,
    }


audit_blender_qa_json = audit_blender_qa_payload


def build_scaffold(domain: str) -> dict[str, Any]:
    if domain not in DOMAIN_ANCHORS:
        raise ValueError(f"Unknown domain: {domain!r} (valid: {list(VALID_DOMAINS)})")
    anchor = DOMAIN_ANCHORS[domain]
    return {
        "schema_version": SCHEMA_VERSION,
        "grading_id": f"grade-{domain}-001",
        "domain": domain,
        "artifact_paths": ["<replace-with-concrete-artifact-path>"],
        "author_role": "<author_role>",
        "reviewer_role": "<independent_reviewer_role>",
        "author_model": "<author-model-id>",
        "reviewer_model": "<cross-family-reviewer-model-id>",
        "raw_score": 0.0,
        "previous_score": None,
        "evidence": [
            {
                "type": "oracle",
                "ref": "<exact-command-and-output-or-json-path>",
                "verified": False,
                "summary": "<what-was-measured>",
            }
        ],
        "defect_flags": [],
        "defects": [],
        "gaps_to_10": [
            f"<enumerate every concrete gap vs 10/10 commercial benchmark: {anchor['benchmark_10']}>"
        ],
        "market_benchmark_parity_proof": "",
        "rationale": (
            f"<absolute market-calibrated critique against 10/10 anchor ({anchor['benchmark_10']}) "
            f"and <4/10 discard bar ({anchor['discard_below_4']}); never inflate from relative progress>"
        ),
    }


scaffold_report = build_scaffold


def format_anchors_markdown(domain: str | None = None) -> str:
    keys = [domain] if domain else list(VALID_DOMAINS)
    lines = ["# Market-Calibrated 0-10 Grading Anchors", ""]
    lines.append(
        "Absolute commercial calibration: `10.0` = flagship commercial parity, "
        "`< 5.0` = `DISCARD` + mandatory `$deep-research`, `< 3.0` = hard-capped critical defect. "
        "Caller pass bar floor: `8.5` (default `10.0`)."
    )
    lines.append("")
    for key in keys:
        info = DOMAIN_ANCHORS[key]
        lines.append(f"## `{key}` - {info['label']}")
        lines.append(f"- **10/10 Commercial Benchmark:** {info['benchmark_10']}")
        lines.append(f"- **< 4/10 Discard Reference:** {info['discard_below_4']}")
        crit = ", ".join(f"`{f}` (<={HARD_CAP_DEFECTS[f]})" for f in info["critical_cap_flags"])
        other = ", ".join(f"`{f}` (<={HARD_CAP_DEFECTS[f]})" for f in info["other_cap_flags"])
        lines.append(f"- **Critical Hard Caps:** {crit}")
        lines.append(f"- **Additional Hard Caps:** {other}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def format_evaluation_markdown(res: dict[str, Any]) -> str:
    lines = [
        f"# Grading Verdict: {res.get('verdict')} ({res.get('action')})",
        "",
        f"- **Grading ID:** `{res.get('grading_id')}`",
        f"- **Domain:** `{res.get('domain')}`",
        f"- **10/10 Benchmark:** {res.get('benchmark_10_anchor')}",
        f"- **Raw Score:** `{res.get('raw_score')}` -> **Final Score:** `{res.get('final_score')}` "
        f"(Pass Bar: `{res.get('pass_threshold')}`, Discard Bar: `< {res.get('discard_threshold')}`)",
        f"- **Delta vs Previous:** `{res.get('delta_vs_previous')}`",
        f"- **Cross-Family Verified:** `{res.get('cross_family_verified')}` "
        f"(`{res.get('author_family')}` -> `{res.get('reviewer_family')}`)",
        f"- **Trigger `$deep-research`:** `{res.get('trigger_deep_research')}`",
    ]
    if res.get("applied_caps"):
        caps = ", ".join(f"`{c['flag']}` (<={c['cap']})" for c in res["applied_caps"])
        lines.append(f"- **Applied Hard Caps:** {caps}")
    if res.get("errors"):
        lines.append("")
        lines.append("## Validation Errors")
        for err in res["errors"]:
            lines.append(f"- {err}")
    if res.get("warnings"):
        lines.append("")
        lines.append("## Warnings")
        for warn in res["warnings"]:
            lines.append(f"- {warn}")
    return "\n".join(lines) + "\n"


def format_qa_audit_markdown(res: dict[str, Any]) -> str:
    lines = [
        f"# Blender QA Audit: {res.get('verdict')} ({res.get('action')})",
        "",
        f"- **Domain:** `{res.get('domain')}`",
        f"- **10/10 Benchmark:** {res.get('benchmark_10_anchor')}",
        f"- **Full QA Verified:** `{res.get('full_qa_verified')}`",
        f"- **Max Allowed Score:** `{res.get('max_allowed_score')}`",
        f"- **Trigger `$deep-research`:** `{res.get('trigger_deep_research')}`",
    ]
    if res.get("skipped_checks"):
        lines.append(f"- **Skipped Checks:** {', '.join(f'`{c}`' for c in res['skipped_checks'])}")
    if res.get("applied_caps"):
        caps = ", ".join(f"`{c['flag']}` (<={c['cap']})" for c in res["applied_caps"])
        lines.append(f"- **Mapped Hard Caps:** {caps}")
    if res.get("errors"):
        lines.append("")
        lines.append("## Errors")
        for err in res["errors"]:
            lines.append(f"- {err}")
    if res.get("warnings"):
        lines.append("")
        lines.append("## Warnings")
        for warn in res["warnings"]:
            lines.append(f"- {warn}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grading_rubric.py",
        description="Market-calibrated 0-10 grading evaluator, hard-cap enforcer, and Blender QA bridge.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_eval = sub.add_parser("evaluate", help="Evaluate and clamp a JSON grading report.")
    p_eval.add_argument("report", help="Path to grading report JSON file.")
    p_eval.add_argument(
        "--pass-threshold",
        type=float,
        default=None,
        help=f"Pass threshold override in [{MIN_PASS_THRESHOLD}, 10.0] (default: {DEFAULT_PASS_THRESHOLD}).",
    )
    p_eval.add_argument(
        "--require-cross-family",
        action="store_true",
        help="Require verified cross-family model review regardless of score band.",
    )
    p_eval.add_argument(
        "--allow-single-family",
        action="store_true",
        help="Explicitly allow single-family review for attested single-provider environments.",
    )
    p_eval.add_argument(
        "--expected-reviewer-model",
        default=None,
        help="Verify report reviewer_model matches actual runtime reviewer model identity.",
    )
    p_eval.add_argument("--format", choices=["json", "markdown"], default="json")

    p_anchors = sub.add_parser("anchors", help="Print market-calibrated domain anchors and hard caps.")
    p_anchors.add_argument("--domain", choices=list(VALID_DOMAINS), default=None)
    p_anchors.add_argument("--format", choices=["json", "markdown"], default="json")

    p_scaf = sub.add_parser("scaffold", help="Generate a strict grading report JSON template.")
    p_scaf.add_argument("--domain", choices=list(VALID_DOMAINS), required=True)
    p_scaf.add_argument("--out", default=None, help="Optional output file path.")

    p_qa = sub.add_parser("audit-qa-json", help="Audit a Blender qa_check.py JSON output for hard caps.")
    p_qa.add_argument("qa_json", help="Path to qa_check.py JSON report.")
    p_qa.add_argument(
        "--domain",
        choices=list(VALID_DOMAINS),
        default="realistic_3d_humanoid",
        help="Grading domain to anchor against.",
    )
    p_qa.add_argument(
        "--legacy",
        action="store_true",
        help="Allow legacy qa_check JSON missing hard_cap_defects using error-only fallback heuristics.",
    )
    p_qa.add_argument("--format", choices=["json", "markdown"], default="json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "anchors":
        if args.format == "markdown":
            print(format_anchors_markdown(args.domain), end="")
        else:
            domains = {args.domain: DOMAIN_ANCHORS[args.domain]} if args.domain else DOMAIN_ANCHORS
            print(
                json.dumps(
                    {
                        "schema_version": SCHEMA_VERSION,
                        "discard_threshold": DISCARD_THRESHOLD,
                        "default_pass_threshold": DEFAULT_PASS_THRESHOLD,
                        "min_pass_threshold": MIN_PASS_THRESHOLD,
                        "hard_cap_defects": HARD_CAP_DEFECTS,
                        "domains": domains,
                    },
                    indent=2,
                )
            )
        return 0

    if args.command == "scaffold":
        scaf = build_scaffold(args.domain)
        rendered = json.dumps(scaf, indent=2) + "\n"
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
        return 0

    if args.command == "evaluate":
        report_path = Path(args.report)
        try:
            payload = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            err = {
                "schema_version": SCHEMA_VERSION,
                "valid": False,
                "verdict": "REJECT",
                "action": "REJECT",
                "trigger_deep_research": False,
                "errors": [f"Failed to read grading report JSON: {exc}"],
                "warnings": [],
            }
            print(json.dumps(err, indent=2))
            return 1
        res = evaluate_grading_report(
            payload,
            pass_threshold=args.pass_threshold,
            require_cross_family=bool(args.require_cross_family),
            allow_single_family=bool(args.allow_single_family),
            expected_reviewer_model=args.expected_reviewer_model,
        )
        if args.format == "markdown":
            print(format_evaluation_markdown(res), end="")
        else:
            print(json.dumps(res, indent=2))
        return 0 if res.get("verdict") == "PASS" else 1

    if args.command == "audit-qa-json":
        qa_path = Path(args.qa_json)
        try:
            qa_payload = json.loads(qa_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            err = {
                "schema_version": QA_AUDIT_SCHEMA_VERSION,
                "domain": args.domain,
                "valid": False,
                "verdict": "REJECT",
                "action": "REJECT",
                "full_qa_verified": False,
                "skipped_checks": [],
                "mapped_defect_flags": [],
                "applied_caps": [],
                "max_allowed_score": 0.0,
                "trigger_deep_research": False,
                "errors": [f"Failed to read Blender QA JSON: {exc}"],
                "warnings": [],
                "qa_passed_raw": False,
            }
            print(json.dumps(err, indent=2))
            return 1
        res = audit_blender_qa_payload(qa_payload, args.domain, legacy=bool(args.legacy))
        if args.format == "markdown":
            print(format_qa_audit_markdown(res), end="")
        else:
            print(json.dumps(res, indent=2))
        return 0 if res.get("verdict") == "PASS" else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
