#!/usr/bin/env python3

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.check_repository import VENDORED_STUDIO_SKILLS
from scripts.visual_pipeline import (
    ALLOWED_VISUAL_MODELS,
    BLOCKED_VISUAL_MODELS,
    UNSAFE_CHECKPOINT_SUFFIXES,
    canonical_model_id,
)
from scripts.voice_audio_pipeline import ALLOWED_AUDIO_MODELS, BLOCKED_AUDIO_MODELS

SCHEMA_VERSION = "1.0.0"
ALL_BLOCKED_AI_MODELS = set(BLOCKED_VISUAL_MODELS.keys()) | set(BLOCKED_AUDIO_MODELS.keys())
ALL_ALLOWED_AI_MODELS = set(ALLOWED_VISUAL_MODELS.keys()) | set(ALLOWED_AUDIO_MODELS.keys())
STRONG_COPYLEFT_RE = re.compile(r"(?<![A-Z])A?GPL(?:[-V0-9.]|$)|CC-BY-NC|CC-BY-ND|CC-BY-SA")
GENERIC_FILLER_TAGS = frozenset({"indie", "action", "adventure", "casual", "singleplayer", "3d", "2d"})
CONSOLE_TARGET_ALIASES = frozenset({"console", "ps5", "ps4", "playstation", "xbox", "xsx", "xss", "switch", "switch2", "nintendo"})
EU_ART99_4_PENALTY = "EUR 15,000,000 or 3% of global annual turnover (EU AI Act Art. 99(4))"


def _normalize_sbom_target(raw_target: str | None) -> str:
    t = (raw_target or "pc").strip().lower()
    if t in CONSOLE_TARGET_ALIASES:
        return "console"
    return t


def _normalize_link_type(raw_link: Any) -> str:
    s = str(raw_link or "").strip().upper().replace("-", "_").replace(" ", "_")
    if s in ("STATIC", "STATIC_LINK", "STATICALLY_LINKED"):
        return "STATIC_LINK"
    if s in ("DYNAMIC", "DYNAMIC_LINK", "DYNAMICALLY_LINKED"):
        return "DYNAMIC_LINK"
    return s


def audit_sbom(sbom_path: Path, *, target: str | None = None) -> dict[str, Any]:
    doc = json.loads(sbom_path.read_text(encoding="utf-8"))
    eff_target = _normalize_sbom_target(target if target is not None else doc.get("target", "pc"))
    errors: list[str] = []
    warnings: list[str] = []

    components: list[dict[str, Any]] = []
    if "packages" in doc:
        rel_map: dict[str, set[str]] = {}
        for rel in doc.get("relationships", []):
            rtype = _normalize_link_type(rel.get("relationshipType", ""))
            target_id = str(rel.get("relatedSpdxElement", ""))
            if rtype:
                rel_map.setdefault(target_id, set()).add(rtype)
        for pkg in doc.get("packages", []):
            pid = str(pkg.get("SPDXID") or pkg.get("name", "unknown"))
            links = set(rel_map.get(pid, set()))
            inline_link = _normalize_link_type(pkg.get("link") or pkg.get("link_type"))
            if inline_link:
                links.add(inline_link)
            lic = str(
                pkg.get("licenseConcluded")
                or pkg.get("licenseDeclared")
                or pkg.get("spdx")
                or pkg.get("license")
                or "UNKNOWN"
            )
            components.append({
                "name": str(pkg.get("name", pid)),
                "license": lic,
                "link_types": sorted(links),
            })
    elif "components" in doc:
        for comp in doc.get("components", []):
            lic_list = comp.get("licenses") or []
            lic_id = str(comp.get("spdx") or comp.get("license") or "UNKNOWN")
            if lic_list and isinstance(lic_list[0], dict):
                lic_obj = lic_list[0].get("license") or {}
                lic_id = str(lic_obj.get("id") or lic_obj.get("name") or lic_list[0].get("expression") or lic_id)
            props = {p.get("name"): p.get("value") for p in comp.get("properties", []) if isinstance(p, dict)}
            link_type = _normalize_link_type(props.get("link_type") or comp.get("link") or comp.get("link_type"))
            components.append({
                "name": str(comp.get("name", "unknown")),
                "license": lic_id,
                "link_types": [link_type] if link_type else [],
            })
    else:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["Unrecognized SBOM JSON (expected SPDX 'packages' or CycloneDX 'components')"], "warnings": [], "summary": {}}

    for comp in components:
        name = comp["name"]
        lic = comp["license"].strip()
        upper = lic.upper()
        links = set(comp["link_types"])

        if upper in ("UNKNOWN", "NOASSERTION", ""):
            errors.append(f"{name}: missing/unverified SPDX license ({lic})")
            continue
        if STRONG_COPYLEFT_RE.search(upper):
            errors.append(f"{name}: blocked copyleft/non-commercial license '{lic}'")
        if "LGPL" in upper and eff_target == "console":
            if "STATIC_LINK" in links and "LINKING-EXCEPTION" not in upper:
                errors.append(
                    f"{name}: un-exempted '{lic}' STATIC_LINK hard-blocked on closed console DRM targets"
                )
        if "CC-BY-4.0" in upper and eff_target == "console":
            warnings.append(f"{name}: CC-BY-4.0 on console requires policy_analyst TPM/DRM waiver check")

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {"components_audited": len(components), "target": eff_target},
    }


def audit_ai_compliance(
    project_root: Path,
    *,
    studio_mode: str = "ai_first_autonomous",
    enforce_eu_art50: bool = True,
    enforce_usco_ledger: bool = True,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    pre_generated_models: set[str] = set()
    shipping_ai_assets = 0

    def check_model_str(label: str, model: str, weight_file: str = "") -> None:
        norm = canonical_model_id(model)
        if not norm:
            errors.append(f"{label}: missing/empty generator_model for shipping AI asset (commercial-safe allowlist provenance required)")
        else:
            blocked_hit = False
            for blocked in ALL_BLOCKED_AI_MODELS:
                if norm == blocked or re.search(r"(?:^|[^a-z0-9])" + re.escape(blocked) + r"(?:$|[^a-z0-9])", norm):
                    errors.append(f"{label}: blocked non-commercial/litigated/deprecated AI model '{model}'")
                    blocked_hit = True
                    break
            if not blocked_hit and norm not in ALL_ALLOWED_AI_MODELS:
                errors.append(f"{label}: unverified AI model '{model}' not on 2026 commercial-safe allowlist")
        if weight_file and weight_file.strip().lower().endswith(UNSAFE_CHECKPOINT_SUFFIXES):
            errors.append(f"{label}: unsafe pickle weight file '{weight_file}' (use .safetensors/.gguf)")

    vis_path = project_root / "game/assets/visual_provenance.json"
    vis_ids: set[str] = set()
    if vis_path.is_file():
        vis_doc = json.loads(vis_path.read_text(encoding="utf-8"))
        for rec in vis_doc.get("records", []):
            aid = str(rec.get("asset_id", "visual"))
            vis_ids.add(aid)
            shipping_ai_assets += 1
            model = str(rec.get("generator_model", ""))
            pre_generated_models.add(model)
            check_model_str(f"visual:{aid}", model, str(rec.get("weight_file", "")))
            if studio_mode == "human_only":
                errors.append(f"visual:{aid}: AI asset prohibited under studio_mode='human_only'")
            if enforce_eu_art50 and not rec.get("c2pa_signed", False):
                errors.append(f"visual:{aid}: missing EU AI Act Art. 50 (Aug 2026) C2PA provenance signature")

    spdx_path = project_root / "game/assets/manifest.spdx.json"
    if spdx_path.is_file():
        sdoc = json.loads(spdx_path.read_text(encoding="utf-8"))
        for ent in sdoc.get("assets", []):
            aid = str(ent.get("asset_id", "asset"))
            model = str(ent.get("generator_model", ""))
            is_ai = bool(ent.get("ai_generated")) or ent.get("spdx_license") == "LicenseRef-Studio-AI-Generated" or bool(model.strip())
            if not is_ai:
                continue
            if aid not in vis_ids:
                shipping_ai_assets += 1
            if model:
                pre_generated_models.add(model)
            check_model_str(f"asset:{aid}", model)
            if studio_mode == "human_only":
                errors.append(f"asset:{aid}: AI asset in manifest.spdx.json prohibited under studio_mode='human_only'")

    voice_path = project_root / "game/audio/voice_manifest.json"
    if voice_path.is_file():
        vdoc = json.loads(voice_path.read_text(encoding="utf-8"))
        for row in vdoc.get("lines", []):
            lid = str(row.get("line_id", "vo"))
            status = str(row.get("status", ""))
            if status == "scratch":
                errors.append(f"voice:{lid}: status='scratch' hard-blocked at release")
            if status == "approved_synthetic":
                shipping_ai_assets += 1
                ai_prov = row.get("ai_provenance") if isinstance(row.get("ai_provenance"), dict) else {}
                model = str(row.get("generator_model") or ai_prov.get("generator_model") or ai_prov.get("model") or "")
                weight_file = str(row.get("weight_file") or ai_prov.get("weight_file") or "")
                if model:
                    pre_generated_models.add(model)
                check_model_str(f"voice:{lid}", model, weight_file)
                if studio_mode == "human_only":
                    errors.append(f"voice:{lid}: synthetic voice prohibited under studio_mode='human_only'")
                unauth = row.get("unauthorized_likeness", ai_prov.get("unauthorized_likeness", False))
                if unauth is True:
                    errors.append(f"voice:{lid}: violates TN ELVIS / CA AB 2602 / NO FAKES voice-likeness ban")
                c2pa_ok = bool(
                    row.get("c2pa_signed", False)
                    or ai_prov.get("c2pa_signed", False)
                    or ai_prov.get("c2pa_manifest")
                )
                if enforce_eu_art50 and not c2pa_ok:
                    errors.append(f"voice:{lid}: missing EU AI Act Art. 50 C2PA provenance signature")

    ledger_path = project_root / "game/compliance/human_authorship_ledger.json"
    human_authored_count = 0
    if enforce_usco_ledger and shipping_ai_assets > 0:
        if not ledger_path.is_file():
            errors.append("Missing game/compliance/human_authorship_ledger.json (USCO Part 2 / Thaler authorship record)")
        else:
            ldoc = json.loads(ledger_path.read_text(encoding="utf-8"))
            entries = {str(e.get("asset_id", "")): e for e in ldoc.get("entries", [])}
            for aid in sorted(vis_ids):
                ent = entries.get(aid)
                if ent is None:
                    errors.append(f"human_authorship_ledger: missing entry for visual asset '{aid}'")
                elif not ent.get("human_authorship_actions"):
                    if ent.get("claim_copyright", False) is True:
                        errors.append(
                            f"human_authorship_ledger: '{aid}' claims copyright with 0 human authorship actions (blocked under USCO Part 2 / Thaler v. Perlmutter)"
                        )
                    else:
                        warnings.append(
                            f"human_authorship_ledger: '{aid}' has 0 recorded human selection/editing actions (non-copyrightable raw AI output under USCO Part 2 / Thaler)"
                        )
                else:
                    human_authored_count += 1

    steam_disclosure = {
        "policy_revision": "Valve Steam Generative AI Disclosure (Jan 16, 2026)",
        "requires_pre_generated_disclosure": shipping_ai_assets > 0,
        "requires_live_generated_disclosure": False,
        "shipping_ai_asset_count": shipping_ai_assets,
        "models_used": sorted(m for m in pre_generated_models if m),
        "eu_ai_act_art50_effective": "2026-08-02",
        "eu_art99_4_max_penalty": EU_ART99_4_PENALTY,
        "usco_human_authored_assets": human_authored_count,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "steam_disclosure_summary": steam_disclosure,
    }


def _bundle_get(doc: dict[str, Any], key: str, *sections: str, default: Any = None) -> Any:
    if key in doc:
        return doc[key]
    for sec in sections:
        sub = doc.get(sec)
        if isinstance(sub, dict) and key in sub:
            return sub[key]
    return default


def _bundle_has(doc: dict[str, Any], key: str, *sections: str) -> bool:
    if key in doc:
        return True
    return any(isinstance(doc.get(sec), dict) and key in doc[sec] for sec in sections)


def _bundle_values(doc: dict[str, Any], key: str, *sections: str) -> list[Any]:
    vals: list[Any] = []
    if key in doc:
        vals.append(doc[key])
    for sec in sections:
        sub = doc.get(sec)
        if isinstance(sub, dict) and key in sub:
            vals.append(sub[key])
    return vals


_NEGATIVE_AUTHORSHIP_TOKENS = frozenset(
    {"", "none", "n/a", "na", "false", "no", "0", "null", "tbd", "unknown"}
)
_PLACEHOLDER_RIDER_VALUES = frozenset(
    {"", "n/a", "na", "none", "tbd", "null", "unknown", "pending", "todo", "-"}
)
_BUNDLE_DICT_SECTIONS = (
    "steam",
    "eu_ai_act",
    "usco",
    "likeness",
    "voice_likeness",
    "mobile",
    "mobile_and_indie",
    "itch_io",
    "storefront",
    "security",
)


def _has_positive_authorship(val: Any) -> bool:
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return math.isfinite(val) and val > 0
    if isinstance(val, str):
        return val.strip().lower() not in _NEGATIVE_AUTHORSHIP_TOKENS
    if isinstance(val, (list, tuple)):
        return any(_has_positive_authorship(x) for x in val)
    if isinstance(val, dict):
        return any(_has_positive_authorship(v) for v in val.values())
    return False


def audit_compliance_bundle(bundle_path: Path) -> dict[str, Any]:
    if not bundle_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Compliance bundle not found: {bundle_path}"], "warnings": [], "summary": {}}
    try:
        doc = json.loads(bundle_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Invalid compliance bundle JSON: {exc}"], "warnings": [], "summary": {}}
    if not isinstance(doc, dict):
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["Compliance bundle root must be a JSON object"], "warnings": [], "summary": {}}

    errors: list[str] = []
    warnings: list[str] = []

    for sec in _BUNDLE_DICT_SECTIONS:
        if sec in doc and doc[sec] is not None and not isinstance(doc[sec], dict):
            errors.append(f"Compliance bundle section '{sec}' must be a JSON object")

    raw_platforms = _bundle_get(doc, "platforms", "targets", default=[])
    platforms = {str(p).strip().lower() for p in (raw_platforms if isinstance(raw_platforms, list) else [])}

    backend_vals = (
        _bundle_values(doc, "backend_code_only", "steam")
        + _bundle_values(doc, "backend_code_ai_only", "steam")
    )
    backend_code_only = bool(backend_vals) and all(v is True for v in backend_vals)
    pre_gen = any(v is True for v in _bundle_values(doc, "pre_generated_ai", "steam"))
    pre_gen_disclosed_vals = _bundle_values(doc, "pre_generated_disclosed", "steam")
    pre_gen_disclosed = bool(pre_gen_disclosed_vals) and all(v is True for v in pre_gen_disclosed_vals)
    live_gen = any(v is True for v in _bundle_values(doc, "live_generated_ai", "steam"))
    adult_only_live = any(v is True for v in _bundle_values(doc, "adult_only_live_gen", "steam"))

    if pre_gen and not backend_code_only and not pre_gen_disclosed:
        errors.append(
            "Steam Jan 16, 2026 AI policy violation: pre_generated_ai=true requires pre_generated_disclosed=true (backend efficiency/code tools only are exempt)"
        )
    if adult_only_live:
        errors.append(
            "Steam Jan 16, 2026 AI policy hard-block: adult_only_live_gen=true is outright prohibited on Steam"
        )
    if live_gen:
        guardrail_vals = (
            _bundle_values(doc, "live_gen_guardrails", "steam")
            + _bundle_values(doc, "runtime_guardrails", "steam")
        )
        has_guardrails = bool(guardrail_vals) and all(v is True for v in guardrail_vals)

        steam_reporting_vals = (
            _bundle_values(doc, "live_gen_reporting", "steam")
            + _bundle_values(doc, "live_gen_player_reporting", "steam")
            + _bundle_values(doc, "in_app_ai_reporting", "steam")
        )
        if steam_reporting_vals:
            has_reporting = all(v is True for v in steam_reporting_vals)
        else:
            gp_rep_vals = _bundle_values(doc, "google_play_in_app_ai_reporting", "mobile", "mobile_and_indie")
            has_reporting = bool(gp_rep_vals) and all(v is True for v in gp_rep_vals)

        if not has_guardrails:
            errors.append(
                "Steam Jan 16, 2026 AI policy violation: live_generated_ai=true requires runtime guardrails (live_gen_guardrails=true)"
            )
        if not has_reporting:
            errors.append(
                "Steam Jan 16, 2026 AI policy violation: live_generated_ai=true requires in-game player reporting mechanism (live_gen_reporting=true)"
            )
        live_disclosed_vals = _bundle_values(doc, "live_generated_disclosed", "steam")
        if live_disclosed_vals and any(v is not True for v in live_disclosed_vals):
            errors.append("Steam Jan 16, 2026 AI policy violation: live_generated_ai=true must be disclosed (live_generated_disclosed=true)")

    uses_shipping_ai = (pre_gen and not backend_code_only) or live_gen
    c2pa_vals = _bundle_values(doc, "c2pa_preserved", "eu_ai_act")
    if (uses_shipping_ai and not (c2pa_vals and all(v is True for v in c2pa_vals))) or (
        c2pa_vals and any(v is not True for v in c2pa_vals)
    ):
        errors.append(
            f"EU AI Act Art. 50 violation (in force Aug 2, 2026): c2pa_preserved must be true for machine-readable AI provenance; non-compliance risks {EU_ART99_4_PENALTY}"
        )

    undisclosed_marketing_deepfake = any(
        v is True for v in _bundle_values(doc, "undisclosed_real_human_marketing_deepfake", "eu_ai_act")
    )
    if undisclosed_marketing_deepfake:
        errors.append(
            f"EU AI Act Art. 50(4) violation: undisclosed_real_human_marketing_deepfake=true is hard-blocked (Art. 50(4) fictional/artistic carve-out excludes real-human marketing deepfakes; penalty up to {EU_ART99_4_PENALTY})"
        )

    # 3. USCO Part 2 / Thaler v. Perlmutter Human Authorship & Copyright Claim
    usco_scopes: list[tuple[str, dict[str, Any]]] = []
    if any(k in doc for k in ("prompt_only", "claim_copyright", "human_authorship_actions")):
        usco_scopes.append(("root", doc))
    if isinstance(doc.get("usco"), dict) and any(
        k in doc["usco"] for k in ("prompt_only", "claim_copyright", "human_authorship_actions")
    ):
        usco_scopes.append(("usco", doc["usco"]))

    for scope_name, scope_doc in usco_scopes:
        prompt_only = scope_doc.get("prompt_only") is True
        claim_copyright = scope_doc.get("claim_copyright") is True
        human_actions = scope_doc.get("human_authorship_actions")
        has_zero_human_actions = human_actions is not None and not _has_positive_authorship(human_actions)
        if claim_copyright and (prompt_only or has_zero_human_actions):
            errors.append(
                f"USCO Part 2 / Thaler v. Perlmutter hard-block ({scope_name}): cannot claim_copyright=true on prompt_only or zero-human-authorship AI outputs"
            )
        elif prompt_only and not claim_copyright:
            warnings.append(
                f"USCO Part 2 note ({scope_name}): prompt_only AI asset properly disclaimed from copyright registration (claim_copyright=false)"
            )

    ledger_sources: list[tuple[str, Any]] = []
    if "human_authorship_ledger" in doc:
        ledger_sources.append(("root", doc["human_authorship_ledger"]))
    if isinstance(doc.get("usco"), dict) and "human_authorship_ledger" in doc["usco"]:
        ledger_sources.append(("usco", doc["usco"]["human_authorship_ledger"]))

    for src_name, raw_ledger in ledger_sources:
        ledger_items: list[Any] = []
        if isinstance(raw_ledger, list):
            ledger_items = raw_ledger
        elif isinstance(raw_ledger, dict):
            if isinstance(raw_ledger.get("entries"), list):
                ledger_items = raw_ledger["entries"]
            else:
                errors.append(f"human_authorship_ledger ({src_name}) object must contain an 'entries' list")
        elif raw_ledger is not None:
            errors.append(f"human_authorship_ledger ({src_name}) must be a list of authorship entries")

        for idx, item in enumerate(ledger_items):
            if not isinstance(item, dict):
                errors.append(f"human_authorship_ledger[{idx}]: expected object")
                continue
            aid = str(item.get("asset_id") or f"entry_{idx}")
            item_claim = item.get("claim_copyright") is True
            item_prompt_only = item.get("prompt_only") is True
            has_edits = (
                _has_positive_authorship(item.get("perceptible_human_edits"))
                or _has_positive_authorship(item.get("human_authorship_actions"))
            )
            has_selection = _has_positive_authorship(item.get("human_selection_arrangement"))
            if item_claim and (item_prompt_only or (not has_edits and not has_selection)):
                errors.append(
                    f"USCO Part 2 / Thaler v. Perlmutter hard-block ({aid}): cannot claim_copyright=true on prompt_only or zero-human-authorship AI output"
                )
            elif item_prompt_only and not item_claim:
                warnings.append(
                    f"USCO Part 2 note ({aid}): prompt_only AI asset properly disclaimed from copyright registration (claim_copyright=false)"
                )

    likeness_sections = ("likeness", "voice_likeness")
    likeness_scopes: list[tuple[str, dict[str, Any]]] = []
    if any(k in doc for k in ("real_person_clone", "deceased_likeness_clone", "written_rider_id", "blanket_waiver")):
        likeness_scopes.append(("root", doc))
    for sec in likeness_sections:
        sub = doc.get(sec)
        if isinstance(sub, dict):
            likeness_scopes.append((sec, sub))

    for scope_name, scope_doc in likeness_scopes:
        scope_clone = (scope_doc.get("real_person_clone") is True) or (
            scope_doc.get("deceased_likeness_clone") is True
        )
        scope_blanket = scope_doc.get("blanket_waiver") is True
        if not scope_clone:
            if scope_blanket:
                errors.append(
                    f"CA AB 2602 hard-block ({scope_name}): blanket digital-replica waivers are unenforceable; require specific-use written rider"
                )
            continue
        if "written_rider_id" in scope_doc:
            raw_rider = scope_doc.get("written_rider_id")
        elif scope_name != "root" and "written_rider_id" in doc:
            raw_rider = doc.get("written_rider_id")
        else:
            raw_rider = ""
        written_rider_id = "" if raw_rider is None or isinstance(raw_rider, bool) else str(raw_rider).strip()
        rider_is_placeholder = written_rider_id.lower() in _PLACEHOLDER_RIDER_VALUES
        if scope_name != "root" and "blanket_waiver" not in scope_doc and doc.get("blanket_waiver") is True:
            scope_blanket = True
        if rider_is_placeholder:
            errors.append(
                f"TN ELVIS / CA AB 2602 & AB 1836 / NO FAKES hard-block ({scope_name}): real_person_clone=true requires a specific non-empty written_rider_id (placeholders like n/a/none/tbd rejected)"
            )
        if scope_blanket:
            errors.append(
                f"CA AB 2602 hard-block ({scope_name}): blanket digital-replica waivers are unenforceable; require specific-use written rider"
            )

    is_android = bool(platforms & {"android", "google_play", "google-play", "mobile"})
    is_ios = bool(platforms & {"ios", "apple", "app_store", "appstore", "mobile"})
    is_itch = bool(platforms & {"itch", "itch.io", "itchio"})

    mobile_sections = ("mobile", "mobile_and_indie")
    itch_sections = ("itch_io", "storefront", "mobile_and_indie")

    gp_vals = _bundle_values(doc, "google_play_in_app_ai_reporting", *mobile_sections)
    if (gp_vals and any(v is not True for v in gp_vals)) or (is_android and live_gen and not (gp_vals and all(v is True for v in gp_vals))):
        errors.append(
            "Google Play AI-Generated Content Policy violation: google_play_in_app_ai_reporting must be true (native in-app reporting & flagging required)"
        )

    a12_vals = _bundle_values(doc, "apple_section_1_2_ugc_reporting", *mobile_sections)
    if (a12_vals and any(v is not True for v in a12_vals)) or (is_ios and live_gen and not (a12_vals and all(v is True for v in a12_vals))):
        errors.append(
            "Apple App Review §1.2 violation: apple_section_1_2_ugc_reporting must be true (in-app filtering, reporting & user-blocking required for UGC/live-gen)"
        )

    a2519_vals = _bundle_values(doc, "apple_section_2_5_19_disclosed", *mobile_sections)
    if (a2519_vals and any(v is not True for v in a2519_vals)) or (is_ios and uses_shipping_ai and not (a2519_vals and all(v is True for v in a2519_vals))):
        errors.append(
            "Apple App Review §2.5.19 violation: apple_section_2_5_19_disclosed must be true (third-party AI data-sharing disclosure & consent required)"
        )

    apriv_vals = _bundle_values(doc, "apple_privacy_manifest_verified", *mobile_sections)
    if (apriv_vals and any(v is not True for v in apriv_vals)) or (is_ios and not (apriv_vals and all(v is True for v in apriv_vals))):
        errors.append(
            "Apple App Review Privacy Manifest violation: apple_privacy_manifest_verified must be true (PrivacyInfo.xcprivacy required)"
        )

    itch_vals = _bundle_values(doc, "itch_io_ai_disclosure", *itch_sections)
    if (itch_vals and any(v is not True for v in itch_vals)) or (is_itch and uses_shipping_ai and not (itch_vals and all(v is True for v in itch_vals))):
        errors.append(
            "itch.io generative AI anti-slop disclosure violation: itch_io_ai_disclosure must be true for projects shipping generative AI assets"
        )

    models = _bundle_get(doc, "models", "steam", default=[])
    if isinstance(models, list):
        for model in models:
            norm = canonical_model_id(str(model))
            blocked_hit = False
            for blocked in ALL_BLOCKED_AI_MODELS:
                if norm == blocked or re.search(r"(?:^|[^a-z0-9])" + re.escape(blocked) + r"(?:$|[^a-z0-9])", norm):
                    errors.append(f"Blocked red-list AI model '{model}' prohibited in shipping compliance bundle")
                    blocked_hit = True
                    break
            if not blocked_hit and norm and norm not in ALL_ALLOWED_AI_MODELS:
                errors.append(f"Unverified AI model '{model}' not on commercial-safe allowlist")
    weight_files = _bundle_get(doc, "weight_files", "security", default=[])
    if isinstance(weight_files, list):
        for wf in weight_files:
            wf_str = str(wf).strip()
            if wf_str.lower().endswith(UNSAFE_CHECKPOINT_SUFFIXES):
                errors.append(f"Unsafe pickle weight file '{wf_str}' prohibited in shipping compliance bundle (use .safetensors/.gguf)")

    fictional_art50_disclosed = any(
        v is True
        for v in (
            _bundle_values(doc, "fictional_work_disclosed", "eu_ai_act")
            + _bundle_values(doc, "fictional_art50_4_disclosed", "eu_ai_act")
        )
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "backend_code_only_exempt": backend_code_only,
            "uses_shipping_ai": uses_shipping_ai,
            "fictional_art50_4_disclosed": fictional_art50_disclosed,
            "eu_art99_4_max_penalty": EU_ART99_4_PENALTY,
        },
    }


def audit_steampipe_config(config_path: Path) -> dict[str, Any]:
    # WHY(platform): Steam SteamPipe delta patching needs 1 MB alignment and no outer compression or encryption.
    if not config_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"SteamPipe config not found: {config_path}"], "metrics": {}}
    doc = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["SteamPipe config root must be a JSON object"], "metrics": {}}

    errors: list[str] = []

    def _check_entry(label: str, cfg: dict[str, Any]) -> None:
        align = cfg.get("chunk_align_bytes")
        if isinstance(align, bool) or align != 1048576:
            errors.append(
                f"{label}: chunk_align_bytes={align!r} != required 1048576 (1 MB SteamPipe delta-chunk boundary)"
            )
        if cfg.get("outer_compression") is not False:
            errors.append(
                f"{label}: outer_compression={cfg.get('outer_compression')!r} must be false (outer zip/zstd defeats SteamPipe chunk deduplication)"
            )
        if cfg.get("outer_encryption") is not False:
            errors.append(
                f"{label}: outer_encryption={cfg.get('outer_encryption')!r} must be false (outer archive encryption randomizes chunks and causes full-archive redownloads)"
            )

    archives = doc.get("archives")
    if isinstance(archives, list) and archives:
        for idx, arc in enumerate(archives):
            if not isinstance(arc, dict):
                errors.append(f"archives[{idx}]: expected object")
                continue
            _check_entry(str(arc.get("name", f"archives[{idx}]")), arc)
    else:
        _check_entry("steampipe", doc)

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "archives_checked": len(archives) if isinstance(archives, list) and archives else 1,
            "chunk_align_bytes": doc.get("chunk_align_bytes"),
            "outer_compression": doc.get("outer_compression"),
            "outer_encryption": doc.get("outer_encryption"),
        },
    }


def audit_elf_16kb_alignment(so_path: Path) -> dict[str, Any]:
    # WHY(platform): Android 15+ 16 KB page devices load only ELF .so files whose PT_LOAD segments have p_align >= 16384.
    data = so_path.read_bytes()
    if len(data) < 64 or data[:4] != b"\x7fELF":
        return {"path": str(so_path), "valid": False, "errors": [f"{so_path.name}: not a valid ELF binary"], "segments": []}
    ei_class = data[4]
    ei_data = data[5]
    if ei_class != 2:
        return {"path": str(so_path), "valid": False, "errors": [f"{so_path.name}: expected 64-bit ELF (EI_CLASS=2, got {ei_class})"], "segments": []}
    if ei_data not in (1, 2):
        return {"path": str(so_path), "valid": False, "errors": [f"{so_path.name}: invalid ELF endianness EI_DATA={ei_data}"], "segments": []}
    endian = "<" if ei_data == 1 else ">"

    e_phoff = struct.unpack_from(f"{endian}Q", data, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from(f"{endian}HH", data, 54)
    if e_phentsize < 56 or e_phoff + e_phentsize * e_phnum > len(data):
        return {"path": str(so_path), "valid": False, "errors": [f"{so_path.name}: invalid ELF64 program header table"], "segments": []}

    errors: list[str] = []
    segments: list[dict[str, Any]] = []
    pt_load_found = 0
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type, _p_flags, p_offset, p_vaddr, _p_paddr, _p_filesz, _p_memsz, p_align = struct.unpack_from(
            f"{endian}IIQQQQQQ", data, off
        )
        if p_type == 1:
            pt_load_found += 1
            is_pow2 = p_align > 0 and (p_align & (p_align - 1)) == 0
            aligned = is_pow2 and (p_align >= 16384) and ((p_offset % 16384) == (p_vaddr % 16384))
            segments.append({"index": i, "p_align": p_align, "p_offset": p_offset, "p_vaddr": p_vaddr, "aligned_16kb": aligned})
            if not aligned:
                errors.append(
                    f"{so_path.name}: PT_LOAD[{i}] fails Android 15+ 16 KB alignment (p_align={p_align}, pow2={is_pow2}, offset%16K={p_offset % 16384}, vaddr%16K={p_vaddr % 16384})"
                )

    if pt_load_found == 0:
        errors.append(f"{so_path.name}: zero PT_LOAD segments found")

    return {"path": str(so_path), "valid": len(errors) == 0, "errors": errors, "segments": segments}


def audit_storefront_manifest(manifest_path: Path) -> dict[str, Any]:
    raw_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw_doc, dict):
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["Storefront manifest root must be a JSON object"], "summary": {}}
    doc: dict[str, Any] = dict(raw_doc)
    if isinstance(raw_doc.get("publishing"), dict):
        for k, v in raw_doc["publishing"].items():
            doc.setdefault(k, v)
    errors: list[str] = []

    short_descs = doc.get("short_description_by_locale", {})
    if not short_descs:
        errors.append("Missing short_description_by_locale")
    for loc, desc in short_descs.items():
        text = str(desc).strip()
        if not text:
            errors.append(f"short_description[{loc}] must be non-empty")
        elif len(str(desc)) > 300:
            errors.append(f"short_description[{loc}] length {len(str(desc))} exceeds Steam 300-char limit")

    tags: list[str] = list(doc.get("steam_tags", []))
    if not (5 <= len(tags) <= 15):
        errors.append(f"steam_tags count {len(tags)} outside recommended [5, 15] tag ordering")
    norm_tags = [t.strip().lower() for t in tags]
    if len(set(norm_tags)) != len(norm_tags):
        errors.append("steam_tags contains duplicate tag entries")
    top5_generic = [t for t in tags[:5] if t.strip().lower() in GENERIC_FILLER_TAGS]
    if top5_generic:
        errors.append(f"Top-5 Steam tags contain diluted generic tags {top5_generic} (degrades 'More Like This' targeting)")

    trailer_onset_s = doc.get("trailer_gameplay_onset_s")
    onset_val: float | None = None
    if trailer_onset_s is not None and not isinstance(trailer_onset_s, bool):
        try:
            cand_onset = float(trailer_onset_s)
            if cand_onset == cand_onset and abs(cand_onset) != float("inf"):
                onset_val = cand_onset
        except (TypeError, ValueError):
            onset_val = None
    if onset_val is None or not (0.0 <= onset_val <= 5.0):
        errors.append(f"Trailer gameplay onset {trailer_onset_s}s outside [0.0, 5.0]s Derek Lieu hook ceiling")

    if doc.get("base_capsule_contains_marketing_text", False):
        errors.append("Base Steam capsule contains prohibited marketing text/laurels/discount badges")

    if doc.get("uses_paid_virtual_currency", False) and not doc.get("eu_cpc_real_money_equivalent_displayed", False):
        errors.append("Paid virtual currency requires EU CPC (March 2025) unambiguous real-money equivalent display")

    if doc.get("creator_sponsored_campaign", False) and not doc.get("ftc_ad_disclosure_template", False):
        errors.append("Creator campaign requires FTC 16 CFR Part 255 #ad/#sponsored disclosure template")

    if "google_play_in_app_ai_reporting" in doc and doc["google_play_in_app_ai_reporting"] is not True:
        errors.append("Google Play storefront requires google_play_in_app_ai_reporting=true")
    if "apple_section_1_2_ugc_reporting" in doc and doc["apple_section_1_2_ugc_reporting"] is not True:
        errors.append("Apple App Store §1.2 requires apple_section_1_2_ugc_reporting=true")
    if "apple_section_2_5_19_disclosed" in doc and doc["apple_section_2_5_19_disclosed"] is not True:
        errors.append("Apple App Store §2.5.19 requires apple_section_2_5_19_disclosed=true")
    if "apple_privacy_manifest_verified" in doc and doc["apple_privacy_manifest_verified"] is not True:
        errors.append("Apple App Store requires apple_privacy_manifest_verified=true (PrivacyInfo.xcprivacy)")
    if "itch_io_ai_disclosure" in doc and doc["itch_io_ai_disclosure"] is not True:
        errors.append("itch.io storefront requires itch_io_ai_disclosure=true for generative AI projects")

    return {"schema_version": SCHEMA_VERSION, "valid": len(errors) == 0, "errors": errors, "summary": {"locales": len(short_descs), "tags": len(tags)}}


VALID_SUBCOMPONENT_RISK_CLASSES = frozenset({
    "copyleft_gpl",
    "weak_copyleft_lgpl",
    "weak_copyleft_mpl",
    "non_open_source",
    "share_alike",
    "non_commercial",
    "attribution_or_tpm",
    "proprietary_sdk",
})

VENDORED_LICENSE_SKILLS = tuple(sorted(("deep-research", "gemini-frontend-design", *VENDORED_STUDIO_SKILLS)))

AWESOME_GAMEDEV_VENDORED_MAP = {
    "godot-export": "godot/godot-export",
    "godot-gdscript-headless-testing": "godot/godot-gdscript-headless-testing",
    "godot-multiplayer": "godot/godot-multiplayer",
    "steam-publish": "workflows/steam-publish",
    "threejs-gltf-loading": "web-engines/threejs-gltf-loading",
    "unity-build-pipeline": "unity/unity-build-pipeline",
    "unity-csharp-scripting": "unity/unity-csharp-scripting",
    "unreal-cpp-gameplay": "unreal/unreal-cpp-gameplay",
    "unreal-niagara": "unreal/unreal-niagara",
    "unreal-packaging": "unreal/unreal-packaging",
}

ANTHROPIC_APACHE2_VENDORED_SKILLS = (
    "mcp-builder",
    "skill-creator",
    "webapp-testing",
)

IMPECCABLE_STUDIO_MARKERS_RE = re.compile(
    r"GEMINI\.md|PRODUCTION\.md|design-taste-frontend|visual_pipeline|engine_qa_pipeline|shoot\.mjs|consistency\.mjs|perf\.mjs|copy-lint\.mjs",
    re.IGNORECASE,
)

APACHE_MOD_NOTICE_RE = re.compile(r"modified\s+from", re.IGNORECASE)
GPL_LICENSE_TEXT_RE = re.compile(r"GNU\s+GENERAL\s+PUBLIC\s+LICENSE", re.IGNORECASE)
LGPL_LICENSE_TEXT_RE = re.compile(r"GNU\s+LESSER\s+GENERAL\s+PUBLIC\s+LICENSE", re.IGNORECASE)
HUNYUAN_COMM_TEXT_RE = re.compile(r"TENCENT\s+HUNYUAN\s+3D\s+2\.0\s+COMMUNITY\s+LICENSE", re.IGNORECASE)
KTX_CMAKE_REF_RE = re.compile(r"\b(?:KTX-Software|libktx|ktx_read)\b", re.IGNORECASE)
KTX_ETC_OPTOUT_RE = re.compile(r"LIBKTX_FEATURE_ETC_UNPACK\s*(?:=|\s+)['\"]?(?:NO|OFF|FALSE|0)['\"]?\b", re.IGNORECASE)
OPENCV_CMAKE_REF_RE = re.compile(r"find_package\s*\(\s*OpenCV\b|add_subdirectory\s*\([^)]*opencv", re.IGNORECASE)
OPENCV_FFMPEG_OPTOUT_RE = re.compile(r"WITH_FFMPEG\s*(?:=|\s+)['\"]?(?:OFF|NO|FALSE|0)['\"]?\b", re.IGNORECASE)
ALTTESTER_CODE_REF_RE = re.compile(r"\bAltTester\b")
ALTTESTER_GUARD_RE = re.compile(r"#\s*if[^\n]*(?:ALT_TESTER[^\n]*DEVELOPMENT_BUILD|DEVELOPMENT_BUILD[^\n]*ALT_TESTER)")

SPECIFIC_QUARANTINE_PREFIXES = frozenset({
    "external/etcdec",
    "pygarment/pattern/cairo_dlls",
    "3rdparty/ffmpeg",
    "vendor/github.com/hashicorp/golang-lru",
    "vendor/github.com/hashicorp/hcl",
    "manual/static/models/rigged-simple",
    "manual/static/img/textures",
})

ALWAYS_QUARANTINED_GAME_PATTERNS = (
    ("lib_quadwild.dll", "GPL-3.0 QRemeshify QuadWild binary"),
    ("lib_quadpatches.dll", "GPL-3.0 QRemeshify QuadWild binary"),
    ("lib_quadwild.so", "GPL-3.0 QRemeshify QuadWild binary"),
    ("lib_quadwild.dylib", "GPL-3.0 QRemeshify QuadWild binary"),
    ("AltTester*.dll", "GPL-3.0 AltTester Unity SDK assembly"),
    ("hy3dgen*", "Territorially restricted Hunyuan3D-2 runtime file"),
)


def _file_sha256_lf(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _has_license_file_in_dir(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    for child in directory.iterdir():
        low = child.name.lower()
        if child.is_file() and any(tok in low for tok in ("licen", "copying")):
            return True
    addons_dir = directory / "addons"
    if addons_dir.is_dir():
        for sub in addons_dir.rglob("*"):
            if sub.is_file() and any(tok in sub.name.lower() for tok in ("licen", "copying")):
                return True
    return False


def _parse_gitmodules_paths(gitmodules_path: Path) -> list[str]:
    if not gitmodules_path.is_file():
        return []
    paths: list[str] = []
    for raw in gitmodules_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.lower().startswith("path") and "=" in line:
            val = line.split("=", 1)[1].strip().strip('"').replace("\\", "/")
            if val:
                paths.append(val)
    return paths


def _collect_manifest_guards(project_root: Path, errors: list[str]) -> tuple[list[dict[str, Any]], int, set[str]]:
    guards: list[dict[str, Any]] = []
    manifest_repo_count = 0
    manifest_submodules: set[str] = set()
    for rel in ("tools/3d-pipeline/manifest.json", "tools/gamedev-ecosystem/manifest.json"):
        mpath = project_root / rel
        if not mpath.is_file():
            continue
        try:
            doc = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{rel}: invalid JSON ({exc})")
            continue
        for repo in doc.get("repositories", []):
            if not isinstance(repo, dict):
                continue
            manifest_repo_count += 1
            rid = str(repo.get("id", "unknown"))
            lp = repo.get("local_path")
            if isinstance(lp, str) and lp.strip() and repo.get("clone_mode") == "git_submodule":
                manifest_submodules.add(lp.replace("\\", "/").strip("/"))
            repo_guards = repo.get("embedded_subcomponent_guards")
            if repo_guards is None:
                continue
            if not isinstance(repo_guards, list):
                errors.append(f"{rel}: repository '{rid}' embedded_subcomponent_guards must be a list")
                continue
            for idx, g in enumerate(repo_guards):
                if not isinstance(g, dict):
                    errors.append(f"{rel}: repository '{rid}' embedded_subcomponent_guards[{idx}] must be an object")
                    continue
                gid = str(g.get("id", "")).strip()
                spdx = str(g.get("spdx_license", "")).strip()
                rclass = str(g.get("risk_class", "")).strip()
                rule = str(g.get("safe_staging_rule", "")).strip()
                if not gid:
                    errors.append(f"{rel}: repository '{rid}' guard[{idx}] missing id")
                if not spdx:
                    errors.append(f"{rel}: repository '{rid}' guard '{gid or idx}' missing spdx_license")
                if rclass not in VALID_SUBCOMPONENT_RISK_CLASSES:
                    errors.append(
                        f"{rel}: repository '{rid}' guard '{gid or idx}' invalid risk_class '{rclass}'"
                    )
                if not isinstance(g.get("allowed_in_game"), bool):
                    errors.append(f"{rel}: repository '{rid}' guard '{gid or idx}' missing boolean allowed_in_game")
                if not rule:
                    errors.append(f"{rel}: repository '{rid}' guard '{gid or idx}' missing safe_staging_rule")
                if not isinstance(g.get("path_globs"), list):
                    errors.append(f"{rel}: repository '{rid}' guard '{gid or idx}' path_globs must be a list")
                if not isinstance(g.get("blocked_filenames"), list):
                    errors.append(f"{rel}: repository '{rid}' guard '{gid or idx}' blocked_filenames must be a list")
                enriched = dict(g)
                enriched["_repo_id"] = rid
                enriched["_manifest"] = rel
                guards.append(enriched)
    return guards, manifest_repo_count, manifest_submodules


def audit_third_party_compliance(
    project_root: Path,
    *,
    target: str = "pc",
    strict_game_notices: bool = False,
    public_share: bool = False,
) -> dict[str, Any]:
    eff_target = _normalize_sbom_target(target)
    errors: list[str] = []
    warnings: list[str] = []

    skills_root = project_root / ".agents/skills"
    vendored_checked = 0
    if skills_root.is_dir():
        for skill_name in VENDORED_LICENSE_SKILLS:
            sdir = skills_root / skill_name
            if not sdir.is_dir():
                continue
            vendored_checked += 1
            if not ((sdir / "LICENSE").is_file() or (sdir / "LICENSE.txt").is_file()):
                errors.append(f".agents/skills/{skill_name}: missing LICENSE / LICENSE.txt file")

        upstream_awesome_root = project_root / "tools/gamedev-ecosystem/awesome-gamedev-agent-skills"
        for skill_name, upstream_sub in AWESOME_GAMEDEV_VENDORED_MAP.items():
            sdir = skills_root / skill_name
            if not sdir.is_dir():
                continue
            notice_path = sdir / "NOTICE.md"
            if not notice_path.is_file():
                errors.append(f".agents/skills/{skill_name}: missing Apache-2.0 NOTICE.md")
            else:
                ntxt = notice_path.read_text(encoding="utf-8", errors="replace")
                if "Copyright 2026 Abhishek Barali" not in ntxt:
                    errors.append(
                        f".agents/skills/{skill_name}/NOTICE.md: missing verbatim upstream NOTICE attribution (Apache-2.0 §4(d))"
                    )
            skill_md = sdir / "SKILL.md"
            if skill_md.is_file():
                stxt = skill_md.read_text(encoding="utf-8", errors="replace")
                if not APACHE_MOD_NOTICE_RE.search(stxt):
                    errors.append(
                        f".agents/skills/{skill_name}/SKILL.md: missing prominent modification notice (Apache-2.0 §4(b))"
                    )
            up_dir = upstream_awesome_root / "skills" / upstream_sub
            if up_dir.is_dir():
                for lf in sorted(sdir.rglob("*")):
                    if not lf.is_file():
                        continue
                    rel_f = lf.relative_to(sdir).as_posix()
                    if rel_f in ("LICENSE.txt", "NOTICE.md"):
                        continue
                    up_f = up_dir / rel_f
                    if up_f.is_file() and _file_sha256_lf(lf) != _file_sha256_lf(up_f):
                        ltxt = lf.read_text(encoding="utf-8", errors="replace")
                        if not APACHE_MOD_NOTICE_RE.search(ltxt):
                            errors.append(
                                f".agents/skills/{skill_name}/{rel_f}: modified vs upstream without prominent modification notice (Apache-2.0 §4(b))"
                            )

        for skill_name in ANTHROPIC_APACHE2_VENDORED_SKILLS:
            sdir = skills_root / skill_name
            if not sdir.is_dir():
                continue
            if not (sdir / "NOTICE.md").is_file():
                errors.append(f".agents/skills/{skill_name}: missing Apache-2.0 NOTICE.md")
            skill_md = sdir / "SKILL.md"
            if skill_md.is_file():
                stxt = skill_md.read_text(encoding="utf-8", errors="replace")
                if not APACHE_MOD_NOTICE_RE.search(stxt):
                    errors.append(
                        f".agents/skills/{skill_name}/SKILL.md: missing prominent modification notice (Apache-2.0 §4(b))"
                    )

        imp_dir = skills_root / "impeccable"
        if imp_dir.is_dir():
            if not (imp_dir / "NOTICE.md").is_file():
                errors.append(".agents/skills/impeccable: missing Apache-2.0 NOTICE.md")
            imp_skill = imp_dir / "SKILL.md"
            if imp_skill.is_file():
                itxt = imp_skill.read_text(encoding="utf-8", errors="replace")
                if not APACHE_MOD_NOTICE_RE.search(itxt):
                    errors.append(".agents/skills/impeccable/SKILL.md: missing prominent modification notice (Apache-2.0 §4(b))")
            imp_ref = imp_dir / "reference"
            if imp_ref.is_dir():
                for rf in sorted(imp_ref.rglob("*.md")):
                    rtxt = rf.read_text(encoding="utf-8", errors="replace")
                    if IMPECCABLE_STUDIO_MARKERS_RE.search(rtxt) and not APACHE_MOD_NOTICE_RE.search(rtxt):
                        rel_r = rf.relative_to(project_root).as_posix()
                        errors.append(
                            f"{rel_r}: studio-modified Apache-2.0 file missing prominent modification notice (Apache-2.0 §4(b))"
                        )

        root_notices = project_root / "THIRD_PARTY_NOTICES.md"
        if not root_notices.is_file():
            errors.append("Missing root THIRD_PARTY_NOTICES.md consolidated attribution & license boundary register")

    guards, manifest_repo_count, manifest_submodules = _collect_manifest_guards(project_root, errors)

    gitmodule_paths = _parse_gitmodules_paths(project_root / ".gitmodules")
    initialized_submodules = 0
    uninitialized_submodules = 0
    for gm_rel in gitmodule_paths:
        if manifest_submodules and gm_rel not in manifest_submodules:
            errors.append(f".gitmodules: submodule '{gm_rel}' missing from tools/*/manifest.json")
        sub_dir = project_root / gm_rel
        if sub_dir.is_dir() and any(sub_dir.iterdir()):
            initialized_submodules += 1
            if not _has_license_file_in_dir(sub_dir):
                errors.append(f"{gm_rel}: initialized submodule missing LICENSE/COPYING file")
        else:
            uninitialized_submodules += 1

    game_dir = project_root / "game"
    game_files_scanned = 0
    if game_dir.is_dir():
        quarantined_path_fragments: list[tuple[str, str, str, str]] = []
        blocked_name_rules: list[tuple[str, str, str, str, str]] = []
        for g in guards:
            if g.get("allowed_in_game") is not False:
                continue
            gid = str(g.get("id", "guard"))
            spdx = str(g.get("spdx_license", "restricted"))
            rclass = str(g.get("risk_class", ""))
            rule = str(g.get("safe_staging_rule", ""))
            for pat in g.get("blocked_filenames") or []:
                if isinstance(pat, str) and pat.strip():
                    blocked_name_rules.append((pat.strip(), gid, spdx, rclass, rule))
            repo_id_low = str(g.get("_repo_id", "")).strip().lower()
            for glob_pat in g.get("path_globs") or []:
                if isinstance(glob_pat, str) and glob_pat.endswith("/**") and not glob_pat.startswith("**"):
                    prefix = glob_pat.split("*", 1)[0].strip("/").lower()
                    if prefix:
                        if repo_id_low:
                            quarantined_path_fragments.append((f"{repo_id_low}/{prefix}", gid, spdx, rclass))
                        if prefix in SPECIFIC_QUARANTINE_PREFIXES:
                            quarantined_path_fragments.append((prefix, gid, spdx, rclass))

        has_third_party_game_area = False
        for gf in sorted(game_dir.rglob("*")):
            if not gf.is_file():
                continue
            game_files_scanned += 1
            rel_posix = gf.relative_to(project_root).as_posix()
            rel_low = rel_posix.lower()
            fname = gf.name

            if any(seg in rel_low for seg in ("/addons/", "/third_party/", "/vendor/", "/web/package.json")):
                has_third_party_game_area = True

            for pat, reason in ALWAYS_QUARANTINED_GAME_PATTERNS:
                if fnmatch.fnmatch(fname.lower(), pat.lower()):
                    errors.append(f"{rel_posix}: blocked quarantined artifact ({reason})")

            for pat, gid, spdx, rclass, rule in blocked_name_rules:
                if fnmatch.fnmatch(fname.lower(), pat.lower()):
                    msg = f"{rel_posix}: blocked embedded subcomponent file matching '{pat}' (guard={gid}, license={spdx}). {rule}"
                    if rclass == "proprietary_sdk" and not public_share and fname.lower() != "unity_lic.ulf":
                        warnings.append(msg)
                    else:
                        errors.append(msg)

            for frag, gid, spdx, rclass in quarantined_path_fragments:
                if f"/{frag}/" in f"/{rel_low}" or rel_low.endswith(f"/{frag}"):
                    msg = f"{rel_posix}: quarantined submodule path '{frag}' leaked into game/ (guard={gid}, license={spdx})"
                    if rclass == "proprietary_sdk" and not public_share:
                        warnings.append(msg)
                    else:
                        errors.append(msg)

            low_name = fname.lower()
            if any(tok in low_name for tok in ("licen", "copying")):
                txt = gf.read_text(encoding="utf-8", errors="replace")[:8000]
                if GPL_LICENSE_TEXT_RE.search(txt):
                    errors.append(f"{rel_posix}: GPL license file detected inside game/ shipping tree")
                if HUNYUAN_COMM_TEXT_RE.search(txt):
                    errors.append(f"{rel_posix}: territorially restricted Hunyuan3D-2 Community License detected inside game/")
                if eff_target == "console" and LGPL_LICENSE_TEXT_RE.search(txt) and "linking exception" not in txt.lower():
                    errors.append(f"{rel_posix}: un-exempted LGPL license file detected inside game/ for console target")

            if low_name == "cmakelists.txt" or low_name.endswith(".cmake"):
                cmake_txt = gf.read_text(encoding="utf-8", errors="replace")
                if KTX_CMAKE_REF_RE.search(cmake_txt) and not KTX_ETC_OPTOUT_RE.search(cmake_txt):
                    errors.append(
                        f"{rel_posix}: KTX-Software referenced without LIBKTX_FEATURE_ETC_UNPACK=NO/OFF (required to exclude non-open-source Ericsson external/etcdec/etcdec.cxx)"
                    )
                if OPENCV_CMAKE_REF_RE.search(cmake_txt) and not OPENCV_FFMPEG_OPTOUT_RE.search(cmake_txt):
                    msg = f"{rel_posix}: OpenCV referenced without WITH_FFMPEG=OFF (excludes LGPL/GPL bundled FFmpeg backend)"
                    if eff_target == "console":
                        errors.append(msg)
                    else:
                        warnings.append(msg)

            if low_name.endswith(".cs"):
                cs_txt = gf.read_text(encoding="utf-8", errors="replace")
                if ALTTESTER_CODE_REF_RE.search(cs_txt) and not ALTTESTER_GUARD_RE.search(cs_txt):
                    errors.append(
                        f"{rel_posix}: AltTester (GPL-3.0) reference missing mandatory '#if ALT_TESTER && DEVELOPMENT_BUILD' release-strip guard"
                    )

        has_game_notices = (game_dir / "THIRD_PARTY_NOTICES.txt").is_file() or (game_dir / "THIRD_PARTY_NOTICES.md").is_file()
        if has_third_party_game_area and not has_game_notices:
            msg = "game/ contains third-party addons/packages without game/THIRD_PARTY_NOTICES.txt (or .md)"
            if strict_game_notices:
                errors.append(msg)
            else:
                warnings.append(msg)

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "target": eff_target,
            "vendored_skills_checked": vendored_checked,
            "manifest_repositories": manifest_repo_count,
            "embedded_subcomponent_guards": len(guards),
            "initialized_submodules_checked": initialized_submodules,
            "uninitialized_submodules_skipped": uninitialized_submodules,
            "game_files_scanned": game_files_scanned,
        },
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="release_compliance_pipeline.py", description="SBOM, 2026 AI law, Android 16 KB ELF, SteamPipe & storefront gate CLI.")
    sub = p.add_subparsers(dest="command", required=True)

    sb = sub.add_parser("audit-sbom", help="Audit SPDX/CycloneDX SBOM for copyleft & console static-linking.")
    sb.add_argument("sbom_path", type=Path)
    sb.add_argument("--target", default=None, help="Target platform (pc|mobile|console|web|ps5|xbox|switch; defaults to doc.target or pc)")

    ai = sub.add_parser("audit-ai-compliance", help="Audit project-root Steam Jan 2026 AI, EU AI Act Art. 50 & USCO ledger.")
    ai.add_argument("--project-root", type=Path, default=Path("."))
    ai.add_argument("--mode", choices=("ai_first_autonomous", "hybrid_ai", "human_only"), default="ai_first_autonomous")
    ai.add_argument("--no-eu-art50", action="store_true")
    ai.add_argument("--no-usco-ledger", action="store_true")

    cb = sub.add_parser("audit-compliance", help="Audit standalone 2026 compliance bundle JSON (Steam, EU AI Act Art. 50, USCO, ELVIS/AB2602, Mobile, itch.io).")
    cb.add_argument("bundle_path", type=Path)

    sp = sub.add_parser("audit-steampipe", help="Audit SteamPipe delta-patch config JSON (1 MB alignment, no outer compression/encryption).")
    sp.add_argument("config_path", type=Path)

    el = sub.add_parser("audit-elf-alignment", help="Verify Android 15+ 16 KB PT_LOAD ELF alignment on .so binary.")
    el.add_argument("so_path", type=Path)

    sf = sub.add_parser("audit-storefront", help="Audit Steam/console/mobile/itch.io storefront manifest JSON.")
    sf.add_argument("manifest_path", type=Path)

    tp = sub.add_parser(
        "audit-third-party-compliance",
        help="Audit vendored Apache-2.0/MIT attributions, embedded non-permissive subcomponent guards, and game/ quarantine.",
    )
    tp.add_argument("--project-root", type=Path, default=Path("."))
    tp.add_argument("--target", default="pc", help="Target platform (pc|mobile|console|web|ps5|xbox|switch)")
    tp.add_argument("--strict-game-notices", action="store_true")
    tp.add_argument("--public-share", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "audit-sbom":
        res = audit_sbom(args.sbom_path, target=args.target)
    elif args.command == "audit-ai-compliance":
        res = audit_ai_compliance(
            args.project_root,
            studio_mode=args.mode,
            enforce_eu_art50=not args.no_eu_art50,
            enforce_usco_ledger=not args.no_usco_ledger,
        )
    elif args.command == "audit-compliance":
        res = audit_compliance_bundle(args.bundle_path)
    elif args.command == "audit-steampipe":
        res = audit_steampipe_config(args.config_path)
    elif args.command == "audit-elf-alignment":
        res = audit_elf_16kb_alignment(args.so_path)
    elif args.command == "audit-storefront":
        res = audit_storefront_manifest(args.manifest_path)
    elif args.command == "audit-third-party-compliance":
        res = audit_third_party_compliance(
            args.project_root,
            target=args.target,
            strict_game_notices=args.strict_game_notices,
            public_share=args.public_share,
        )
    else:
        return 2
    print(json.dumps(res, indent=2))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
