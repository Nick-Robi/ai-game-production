#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import struct
import sys
from typing import Any

SCHEMA_VERSION = "1.0.0"
PLACEHOLDER_RE = re.compile(r"\{([A-Za-z0-9_$.]+)(?:,[^}]+)?\}")
DLG_KEY_RE = re.compile(r"^dlg\.[a-z0-9_]+(?:\.[a-z0-9_]+){0,4}$")

RTL_LOCALES = ("ar", "he", "fa", "ur")
CLDR_REQUIRED_PLURALS: dict[str, frozenset[str]] = {
    "en": frozenset({"one", "other"}),
    "de": frozenset({"one", "other"}),
    "fr": frozenset({"one", "other"}),
    "ru": frozenset({"one", "few", "many", "other"}),
    "pl": frozenset({"one", "few", "many", "other"}),
    "uk": frozenset({"one", "few", "many", "other"}),
    "ar": frozenset({"zero", "one", "two", "few", "many", "other"}),
}
PLURAL_KEYWORDS = frozenset({"zero", "one", "two", "few", "many", "other"})
RFN_NAME_IDS = (1, 3, 4, 6, 16, 21)
KINSOKU_NO_START = frozenset("。、」』）！？ーっゃゅょぁぃぅぇぉッャュョァィゥェォ・：；")
KINSOKU_NO_END = frozenset("「『（【〈《〔")

PSEUDO_MAP = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "åƀčđēƒĝĥīĵķłɱñöƥɋřŝŧūṽŵẋÿžÅɃČĐĒƑĜĤĪĴĶŁMÑÖƤɊŘŜŦŪṼŴẊŸŽ",
)


def audit_dialogue_graph(doc: dict[str, Any], *, max_cpl: int = 42, max_cps: float = 20.0) -> dict[str, Any]:
    if not isinstance(doc, dict):
        return {"valid": False, "errors": ["Dialogue graph root must be a JSON object"], "warnings": [], "summary": {}}

    raw_nodes = doc.get("nodes", [])
    if not isinstance(raw_nodes, list) or not raw_nodes:
        return {"valid": False, "errors": ["Dialogue graph contains zero nodes"], "warnings": [], "summary": {}}

    errors: list[str] = []
    warnings: list[str] = []

    entry_ids: set[str] = set()
    has_explicit_entry = False
    for entry_key in ("entry_nodes", "start"):
        if entry_key in doc and doc[entry_key] is not None:
            has_explicit_entry = True
            raw_val = doc[entry_key]
            if isinstance(raw_val, list):
                if not raw_val:
                    errors.append(f"Dialogue graph '{entry_key}' must not be empty when specified")
                for e in raw_val:
                    if isinstance(e, str) and e.strip():
                        entry_ids.add(e.strip())
                    else:
                        errors.append(f"Dialogue graph '{entry_key}' contains invalid node id: {e!r}")
            elif isinstance(raw_val, str):
                if raw_val.strip():
                    entry_ids.add(raw_val.strip())
                else:
                    errors.append(f"Dialogue graph '{entry_key}' must not be empty when specified")
            else:
                errors.append(f"Dialogue graph '{entry_key}' must be a node ID string or list (got {type(raw_val).__name__})")

    declared_terminals: set[str] = set()
    if "terminals" in doc and doc["terminals"] is not None:
        raw_terminals = doc["terminals"]
        if isinstance(raw_terminals, list):
            for t in raw_terminals:
                if isinstance(t, str) and t.strip():
                    declared_terminals.add(t.strip())
                else:
                    errors.append(f"Dialogue graph 'terminals' contains invalid node id: {t!r}")
        elif isinstance(raw_terminals, str):
            if raw_terminals.strip():
                declared_terminals.add(raw_terminals.strip())
            else:
                errors.append("Dialogue graph 'terminals' must not be empty string")
        else:
            errors.append(f"Dialogue graph 'terminals' must be a node ID string or list (got {type(raw_terminals).__name__})")

    by_id: dict[str, dict[str, Any]] = {}
    first_node_id: str | None = None
    seen_keys: set[str] = set()
    for idx, node in enumerate(raw_nodes):
        if not isinstance(node, dict):
            errors.append(f"nodes[{idx}]: expected dialogue node object, got {type(node).__name__}")
            continue
        nid = str(node.get("id") or f"node_{idx}")
        if first_node_id is None:
            first_node_id = nid
        if nid in by_id:
            errors.append(f"Duplicate node id '{nid}'")
        by_id[nid] = node

        key = str(node.get("string_key", ""))
        if key:
            if not DLG_KEY_RE.match(key):
                errors.append(f"{nid}: string_key '{key}' does not match dlg.<scene>.<speaker>.<id>")
            if key in seen_keys:
                errors.append(f"{nid}: duplicate string_key '{key}'")
            seen_keys.add(key)
        else:
            errors.append(f"{nid}: missing immutable dlg.* string_key")

        for meta_req in ("speaker", "speaker_gender", "sync_mode"):
            if not str(node.get(meta_req, "")).strip():
                errors.append(f"{nid}: missing required localization/VO metadata '{meta_req}'")

        text = str(node.get("text", ""))
        lines = text.splitlines() if text else [""]
        if len(lines) > 2:
            errors.append(f"{nid}: subtitle exceeds max 2 lines (got {len(lines)} lines per XAG 104)")
        for ln_i, ln in enumerate(lines, start=1):
            if len(ln) > max_cpl:
                errors.append(f"{nid}: line {ln_i} length {len(ln)} exceeds <= {max_cpl} CPL (XAG 104)")

        dur_ms = node.get("duration_ms")
        if dur_ms is not None:
            dur_val: float | None = None
            if not isinstance(dur_ms, bool):
                try:
                    cand = float(dur_ms)
                    if math.isfinite(cand) and cand > 0:
                        dur_val = cand
                except (TypeError, ValueError):
                    dur_val = None
            if dur_val is None:
                errors.append(f"{nid}: invalid non-positive or non-finite duration_ms={dur_ms!r}")
            else:
                dur_s = dur_val / 1000.0
                cps = len(text.replace("\n", "")) / dur_s
                if cps > max_cps:
                    errors.append(f"{nid}: reading speed {cps:.1f} CPS exceeds <= {max_cps} CPS ceiling")
                if node.get("is_combat_bark") and dur_s > 3.5:
                    errors.append(f"{nid}: combat bark duration {dur_s:.2f}s exceeds <= 3.5s cap")
        elif node.get("is_combat_bark"):
            words = len(text.split())
            est_s = (words / 150.0) * 60.0
            if est_s > 3.5:
                errors.append(f"{nid}: combat bark ({words} words, ~{est_s:.1f}s @ 150 WPM) exceeds <= 3.5s cap")

    if not has_explicit_entry and not entry_ids and first_node_id is not None:
        entry_ids = {first_node_id}
    visited: set[str] = set()
    stack = list(entry_ids)
    while stack:
        cur = stack.pop()
        if cur in visited:
            continue
        if cur not in by_id:
            errors.append(f"Broken entry/target reference: node '{cur}' does not exist")
            continue
        visited.add(cur)
        node = by_id[cur]
        targets: list[str] = []
        raw_next = node.get("next", [])
        if raw_next is None:
            pass
        elif isinstance(raw_next, str):
            targets.append(raw_next)
        elif isinstance(raw_next, list):
            for t in raw_next:
                if isinstance(t, str):
                    targets.append(t)
                else:
                    errors.append(f"{cur}: invalid non-string target in 'next': {t!r}")
        else:
            errors.append(f"{cur}: invalid 'next' field {raw_next!r} (expected string or list of node IDs)")

        raw_choices = node.get("choices", [])
        if raw_choices is None:
            pass
        elif isinstance(raw_choices, list):
            for ch_i, ch in enumerate(raw_choices):
                if not isinstance(ch, dict):
                    errors.append(f"{cur}: choices[{ch_i}] must be an object")
                    continue
                if "target" in ch:
                    t = ch["target"]
                    if isinstance(t, str):
                        targets.append(t)
                    else:
                        errors.append(f"{cur}: choices[{ch_i}].target must be a string (got {t!r})")
        else:
            errors.append(f"{cur}: invalid 'choices' field (expected list)")

        is_terminal = (node.get("terminal") is True) or (node.get("terminal") is None and cur in declared_terminals)
        if not targets and not is_terminal:
            errors.append(f"{cur}: dead-end node with no next/choices and terminal != true")
        for t in targets:
            if t not in by_id:
                errors.append(f"{cur}: broken target link -> '{t}'")
            elif t not in visited:
                stack.append(t)

    for term_id in sorted(declared_terminals):
        if term_id not in by_id:
            errors.append(f"Declared terminal node '{term_id}' does not exist in nodes")
        elif by_id[term_id].get("terminal") is False:
            errors.append(f"Declared terminal node '{term_id}' contradicts node-level terminal=false")

    unreachable = sorted(set(by_id.keys()) - visited)
    for u in unreachable:
        errors.append(f"Unreachable dialogue node: '{u}'")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {"nodes": len(raw_nodes), "reachable": len(visited), "unreachable": len(unreachable)},
    }


ICU_BRANCH_TYPES = frozenset({"plural", "select", "selectordinal"})


def _find_matching_brace(text: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _split_top_level_commas(inner: str, max_splits: int = 2) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    for i, ch in enumerate(inner):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == "," and depth == 0 and len(parts) < max_splits:
            parts.append(inner[start:i])
            start = i + 1
    parts.append(inner[start:])
    return parts


def _find_matching_mf2_pattern(text: str, open_idx: int) -> int:
    n = len(text)
    j = open_idx + 2
    inner_depth = 0
    while j < n:
        if inner_depth == 0 and text[j : j + 2] == "}}":
            return j
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "{":
            inner_depth += 1
        elif ch == "}" and inner_depth > 0:
            inner_depth -= 1
        j += 1
    return -1


def _extract_mf2_var(inner: str) -> str | None:
    m = re.match(r"^\s*(\$[A-Za-z0-9_.]+)(?:\s|:|$)", inner)
    return m.group(1) if m else None


def _extract_placeholders(text: str) -> set[str]:
    found: set[str] = set()
    for m_match in re.finditer(r"\.match\b([^{]*)", text):
        for var in re.findall(r"\$[A-Za-z0-9_.]+", m_match.group(1)):
            found.add(var)

    i = 0
    n = len(text)
    while i < n:
        if text[i : i + 2] == "{{":
            close_pat = _find_matching_mf2_pattern(text, i)
            if close_pat != -1:
                found.update(_extract_placeholders(text[i + 2 : close_pat]))
                i = close_pat + 2
                continue
        if text[i] == "{":
            close = _find_matching_brace(text, i)
            if close == -1:
                break
            inner = text[i + 1 : close]
            parts = _split_top_level_commas(inner, max_splits=2)
            var_name = parts[0].strip()
            mf2_var = _extract_mf2_var(inner)
            if mf2_var is not None:
                found.add(mf2_var)
            elif re.match(r"^[A-Za-z0-9_$.]+$", var_name):
                found.add(var_name)
            if len(parts) == 3 and parts[1].strip().lower() in ICU_BRANCH_TYPES:
                body = parts[2]
                j = 0
                while j < len(body):
                    if body[j] == "{":
                        b_end = _find_matching_brace(body, j)
                        if b_end == -1:
                            break
                        found.update(_extract_placeholders(body[j + 1 : b_end]))
                        j = b_end + 1
                    else:
                        j += 1
            i = close + 1
        else:
            i += 1
    return found


def _extract_plural_categories(text: str) -> tuple[bool, set[str]]:
    plural_blocks: list[set[str]] = []

    def _scan_icu(segment: str) -> None:
        i = 0
        n = len(segment)
        while i < n:
            if segment[i] == "{" and segment[i : i + 2] != "{{":
                close = _find_matching_brace(segment, i)
                if close == -1:
                    break
                inner = segment[i + 1 : close]
                parts = _split_top_level_commas(inner, max_splits=2)
                if len(parts) == 3:
                    btype = parts[1].strip().lower()
                    body = parts[2]
                    if btype == "plural":
                        block_cats: set[str] = set()
                        j = 0
                        tok_start = 0
                        while j < len(body):
                            if body[j] == "{":
                                header_tokens = body[tok_start:j].strip().split()
                                for tok in header_tokens:
                                    low = tok.lower()
                                    if low in PLURAL_KEYWORDS:
                                        block_cats.add(low)
                                b_end = _find_matching_brace(body, j)
                                if b_end == -1:
                                    break
                                _scan_icu(body[j + 1 : b_end])
                                j = b_end + 1
                                tok_start = j
                            else:
                                j += 1
                        plural_blocks.append(block_cats)
                    elif btype in ICU_BRANCH_TYPES:
                        j = 0
                        while j < len(body):
                            if body[j] == "{":
                                b_end = _find_matching_brace(body, j)
                                if b_end == -1:
                                    break
                                _scan_icu(body[j + 1 : b_end])
                                j = b_end + 1
                            else:
                                j += 1
                i = close + 1
            else:
                i += 1

    _scan_icu(text)

    is_plural = len(plural_blocks) > 0
    cats: set[str] = set.intersection(*plural_blocks) if plural_blocks else set()

    m_pos = text.find(".match")
    if m_pos != -1:
        mf2_cats: set[str] = set()
        raw_keys: set[str] = set()
        after_match = text[m_pos + len(".match") :]
        k = 0
        seg_start = 0
        first_pat = True
        while k < len(after_match):
            if after_match[k : k + 2] == "{{":
                prefix = after_match[seg_start:k].strip()
                if first_pat:
                    cleaned_prefix = re.sub(r"\{[^{}]*\}", " ", prefix)
                    toks = [t for t in cleaned_prefix.split() if not t.startswith("$")]
                    first_pat = False
                else:
                    toks = prefix.split()
                for tok in toks:
                    low = tok.lower()
                    raw_keys.add(low)
                    if low == "*":
                        mf2_cats.add("other")
                    elif low in PLURAL_KEYWORDS:
                        mf2_cats.add(low)
                pat_end = _find_matching_mf2_pattern(after_match, k)
                if pat_end == -1:
                    break
                k = pat_end + 2
                seg_start = k
            else:
                k += 1
        if mf2_cats & (PLURAL_KEYWORDS - {"other"}):
            is_plural = True
            cats = cats & mf2_cats if plural_blocks else mf2_cats
        elif raw_keys == {"*"}:
            if not plural_blocks:
                cats.update(mf2_cats)

    return is_plural, cats


def _iter_simple_placeholders(text: str) -> list[tuple[int, int, str]]:
    spans: list[tuple[int, int, str]] = []

    def _walk(segment: str, base_offset: int, *, mf2_top: bool = False) -> None:
        i = 0
        while i < len(segment):
            if segment[i : i + 2] == "{{":
                pat_end = _find_matching_mf2_pattern(segment, i)
                if pat_end != -1:
                    _walk(segment[i + 2 : pat_end], base_offset + i + 2, mf2_top=False)
                    i = pat_end + 2
                    continue
            if segment[i] == "{":
                close = _find_matching_brace(segment, i)
                if close == -1:
                    break
                if mf2_top:
                    i = close + 1
                    continue
                inner = segment[i + 1 : close]
                parts = _split_top_level_commas(inner, max_splits=2)
                var_name = parts[0].strip()
                mf2_var = _extract_mf2_var(inner)
                if len(parts) == 3 and parts[1].strip().lower() in ICU_BRANCH_TYPES:
                    body = parts[2]
                    body_offset = base_offset + i + 1 + len(parts[0]) + 1 + len(parts[1]) + 1
                    j = 0
                    while j < len(body):
                        if body[j] == "{":
                            b_end = _find_matching_brace(body, j)
                            if b_end == -1:
                                break
                            _walk(body[j + 1 : b_end], body_offset + j + 1, mf2_top=False)
                            j = b_end + 1
                        else:
                            j += 1
                elif mf2_var is not None:
                    spans.append((base_offset + i, base_offset + close + 1, mf2_var))
                elif re.match(r"^[A-Za-z0-9_$.]+$", var_name):
                    spans.append((base_offset + i, base_offset + close + 1, var_name))
                i = close + 1
            else:
                i += 1

    has_mf2_complex = bool(re.search(r"(?:^|\s)\.(?:input|local|match)\b", text) and "{{" in text)
    _walk(text, 0, mf2_top=has_mf2_complex)
    return spans


def _is_span_bidi_isolated(text: str, start: int, end: int) -> bool:
    before = text[:start]
    last_fsi = before.rfind("\u2068")
    last_pdi = before.rfind("\u2069")
    if last_fsi == -1 or last_fsi < last_pdi:
        return False
    after = text[end:]
    next_pdi = after.find("\u2069")
    next_fsi = after.find("\u2068")
    if next_pdi == -1:
        return False
    return next_fsi == -1 or next_pdi < next_fsi


def _check_kinsoku_lines(label: str, text: str) -> list[str]:
    errs: list[str] = []
    if "\n" not in text:
        return errs
    lines = text.splitlines()
    for li, ln in enumerate(lines):
        if li > 0 and ln and ln[0] in KINSOKU_NO_START:
            errs.append(f"{label}: CJK Kinsoku violation (line {li + 1} starts with '{ln[0]}')")
        if li < len(lines) - 1 and ln and ln[-1] in KINSOKU_NO_END:
            errs.append(f"{label}: CJK Kinsoku violation (line {li + 1} ends with '{ln[-1]}')")
    return errs


def audit_l10n_catalogs(base_catalog: dict[str, str], locales: dict[str, dict[str, str]]) -> dict[str, Any]:
    errors: list[str] = []
    base_keys = set(base_catalog.keys())
    base_placeholders = {k: _extract_placeholders(v) for k, v in base_catalog.items()}
    base_is_plural = {k: _extract_plural_categories(v)[0] for k, v in base_catalog.items()}

    for loc, catalog in sorted(locales.items()):
        loc_keys = set(catalog.keys())
        for missing in sorted(base_keys - loc_keys):
            errors.append(f"[{loc}] missing translation key: '{missing}'")
        for orphan in sorted(loc_keys - base_keys):
            errors.append(f"[{loc}] orphan key not in source catalog: '{orphan}'")

        lang_subtag = loc.lower().replace("_", "-").split("-")[0]
        is_rtl = lang_subtag in RTL_LOCALES
        is_cjk = lang_subtag in ("ja", "zh", "ko")
        req_plurals = CLDR_REQUIRED_PLURALS.get(lang_subtag)

        for key in sorted(base_keys & loc_keys):
            val = str(catalog[key])
            got_ph = _extract_placeholders(val)
            exp_ph = base_placeholders[key]
            if got_ph != exp_ph:
                errors.append(f"[{loc}] '{key}': placeholder mismatch (expected {sorted(exp_ph)}, got {sorted(got_ph)})")

            loc_is_plural, loc_cats = _extract_plural_categories(val)
            if req_plurals is not None and (base_is_plural[key] or loc_is_plural):
                missing_cats = sorted(req_plurals - loc_cats)
                if missing_cats:
                    errors.append(
                        f"[{loc}] '{key}': missing required CLDR plural categories {missing_cats} for locale '{lang_subtag}' (got {sorted(loc_cats)})"
                    )

            # WHY(spec): Unicode BiDi: every {var} in an RTL string must be wrapped in FSI U+2068 ... PDI U+2069.
            if is_rtl and exp_ph:
                for start, end, ph in _iter_simple_placeholders(val):
                    if not _is_span_bidi_isolated(val, start, end):
                        errors.append(
                            f"[{loc}] '{key}': RTL placeholder '{{{ph}}}' missing UAX #9 BiDi isolate FSI (U+2068)...PDI (U+2069)"
                        )

            if is_cjk and "\n" in val:
                errors.extend(_check_kinsoku_lines(f"[{loc}] '{key}'", val))

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "summary": {"source_keys": len(base_keys), "locales_checked": sorted(locales.keys())},
    }


def audit_font_rfn(font_path: Path, *, reserved_names: str | list[str]) -> dict[str, Any]:
    rfn_list = [reserved_names] if isinstance(reserved_names, str) else list(reserved_names)
    rfn_clean = [r.strip() for r in rfn_list if r and r.strip()]
    if not rfn_clean:
        return {"schema_version": SCHEMA_VERSION, "path": str(font_path), "valid": False, "errors": ["At least one non-empty --reserved-name is required"], "metrics": {}}
    if not font_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "path": str(font_path), "valid": False, "errors": [f"Font file not found: {font_path}"], "metrics": {}}

    data = font_path.read_bytes()
    if len(data) < 12:
        return {"schema_version": SCHEMA_VERSION, "path": str(font_path), "valid": False, "errors": ["Truncated SFNT font header (< 12 bytes)"], "metrics": {}}

    sfnt_ver = data[:4]
    if sfnt_ver not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
        return {"schema_version": SCHEMA_VERSION, "path": str(font_path), "valid": False, "errors": [f"Unsupported SFNT signature {sfnt_ver!r} (expected TTF/OTF)"], "metrics": {}}

    num_tables = struct.unpack_from(">H", data, 4)[0]
    if 12 + num_tables * 16 > len(data):
        return {"schema_version": SCHEMA_VERSION, "path": str(font_path), "valid": False, "errors": ["Truncated SFNT table directory"], "metrics": {}}

    name_off = name_len = 0
    found_name = False
    for i in range(num_tables):
        entry_off = 12 + i * 16
        tag, _chk, off, length = struct.unpack_from(">4sIII", data, entry_off)
        if tag == b"name":
            name_off, name_len, found_name = off, length, True
            break

    if not found_name or name_len < 6 or name_off + name_len > len(data):
        return {"schema_version": SCHEMA_VERSION, "path": str(font_path), "valid": False, "errors": ["Missing or truncated SFNT 'name' table"], "metrics": {}}

    _fmt, count, str_offset = struct.unpack_from(">HHH", data, name_off)
    storage_base = name_off + str_offset
    if name_off + 6 + count * 12 > len(data) or storage_base > name_off + name_len:
        return {"schema_version": SCHEMA_VERSION, "path": str(font_path), "valid": False, "errors": ["Malformed SFNT 'name' record table bounds"], "metrics": {}}

    errors: list[str] = []
    decoded_records: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []

    for i in range(count):
        rec_off = name_off + 6 + i * 12
        plat_id, enc_id, lang_id, name_id, rec_len, rec_str_off = struct.unpack_from(">HHHHHH", data, rec_off)
        if name_id not in RFN_NAME_IDS:
            continue
        s_start = storage_base + rec_str_off
        s_end = s_start + rec_len
        if s_end > name_off + name_len or s_end > len(data):
            errors.append(f"nameID {name_id} (platform {plat_id}): string slice out of 'name' table bounds")
            continue
        raw_str = data[s_start:s_end]
        if plat_id in (0, 3):
            text = raw_str.decode("utf-16-be", errors="replace")
        elif plat_id == 1:
            try:
                text = raw_str.decode("mac_roman", errors="replace")
            except LookupError:
                text = raw_str.decode("latin-1", errors="replace")
        else:
            continue

        decoded_records.append({
            "platform_id": plat_id,
            "encoding_id": enc_id,
            "language_id": lang_id,
            "name_id": name_id,
            "value": text,
        })
        text_low = text.lower()
        text_compact = re.sub(r"\s+", "", text_low)
        for rfn in rfn_clean:
            rfn_low = rfn.lower()
            rfn_compact = re.sub(r"\s+", "", rfn_low)
            if rfn_low in text_low or (rfn_compact and rfn_compact in text_compact):
                violations.append({"name_id": name_id, "platform_id": plat_id, "reserved_name": rfn, "value": text})
                errors.append(
                    f"OFL-1.1-RFN violation on SFNT nameID {name_id} (platform {plat_id}): reserved name '{rfn}' still present in '{text}'"
                )

    if not decoded_records:
        errors.append("SFNT 'name' table contained zero decodable Platform 1/3 records across IDs 1, 3, 4, 6, 16, 21")

    return {
        "schema_version": SCHEMA_VERSION,
        "path": str(font_path),
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "checked_name_ids": list(RFN_NAME_IDS),
            "reserved_names": rfn_clean,
            "records_decoded": len(decoded_records),
            "violations": violations,
        },
    }


def audit_kinsoku(path: Path, *, max_cjk_cps: float = 10.0, duration_ms: float | None = None) -> dict[str, Any]:
    if not path.is_file():
        return {"schema_version": SCHEMA_VERSION, "path": str(path), "valid": False, "errors": [f"Input file not found: {path}"], "metrics": {}}

    raw = path.read_text(encoding="utf-8")
    errors: list[str] = []
    items: list[tuple[str, str, float | None]] = []

    if path.suffix.lower() == ".json":
        doc = json.loads(raw)
        if isinstance(doc, list):
            for idx, entry in enumerate(doc):
                if isinstance(entry, dict):
                    eid = str(entry.get("id", entry.get("key", f"item_{idx}")))
                    txt = str(entry.get("text", ""))
                    dms = entry.get("duration_ms")
                    if dms is None and entry.get("duration_s") is not None:
                        dms = float(entry["duration_s"]) * 1000.0
                    items.append((eid, txt, float(dms) if dms is not None else None))
                else:
                    items.append((f"item_{idx}", str(entry), None))
        elif isinstance(doc, dict):
            seq = None
            for seq_key in ("lines", "subtitles", "nodes", "entries"):
                if isinstance(doc.get(seq_key), list):
                    seq = doc[seq_key]
                    break
            if seq is not None:
                for idx, entry in enumerate(seq):
                    if isinstance(entry, dict):
                        eid = str(entry.get("id", entry.get("key", f"item_{idx}")))
                        txt = str(entry.get("text", ""))
                        dms = entry.get("duration_ms")
                        if dms is None and entry.get("duration_s") is not None:
                            dms = float(entry["duration_s"]) * 1000.0
                        items.append((eid, txt, float(dms) if dms is not None else None))
                    else:
                        items.append((f"item_{idx}", str(entry), None))
            elif "text" in doc and isinstance(doc["text"], str):
                dms = doc.get("duration_ms")
                if dms is None and doc.get("duration_s") is not None:
                    dms = float(doc["duration_s"]) * 1000.0
                items.append((str(doc.get("id", path.stem)), doc["text"], float(dms) if dms is not None else duration_ms))
            else:
                for k, v in doc.items():
                    items.append((str(k), str(v), None))
        else:
            return {"schema_version": SCHEMA_VERSION, "path": str(path), "valid": False, "errors": ["Unsupported JSON root for audit-kinsoku"], "metrics": {}}
    else:
        items.append((path.name, raw, duration_ms))

    kinsoku_violations = 0
    max_observed_cps: float | None = None
    for label, text, dms in items:
        k_errs = _check_kinsoku_lines(label, text)
        kinsoku_violations += len(k_errs)
        errors.extend(k_errs)
        if dms is not None:
            if not (dms == dms and abs(dms) != float("inf") and dms > 0):
                errors.append(f"{label}: invalid non-positive or non-finite duration_ms={dms!r}")
                continue
            compact_chars = len(re.sub(r"\s+", "", text))
            cps = compact_chars / (dms / 1000.0)
            if max_observed_cps is None or cps > max_observed_cps:
                max_observed_cps = cps
            if cps > max_cjk_cps:
                errors.append(
                    f"{label}: CJK reading speed {cps:.2f} CPS exceeds <= {max_cjk_cps:g} CPS ceiling ({compact_chars} chars in {dms:.0f} ms)"
                )

    return {
        "schema_version": SCHEMA_VERSION,
        "path": str(path),
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "items_checked": len(items),
            "kinsoku_violations": kinsoku_violations,
            "max_observed_cps": round(max_observed_cps, 2) if max_observed_cps is not None else None,
            "max_cjk_cps_limit": max_cjk_cps,
        },
    }


def _pseudo_transform_icu(text: str, mode: str) -> tuple[str, int]:
    out_parts: list[str] = []
    visible = 0
    i = 0
    buf_start = 0

    def _flush_literal(lit: str) -> None:
        nonlocal visible
        if not lit:
            return
        visible += len(lit)
        out_parts.append(lit.translate(PSEUDO_MAP) if mode == "en-XA" else lit[::-1])

    while i < len(text):
        if text[i] == "{":
            close = _find_matching_brace(text, i)
            if close == -1:
                i += 1
                continue
            _flush_literal(text[buf_start:i])
            inner = text[i + 1 : close]
            parts = _split_top_level_commas(inner, max_splits=2)
            if len(parts) == 3 and parts[1].strip().lower() in ICU_BRANCH_TYPES:
                body = parts[2]
                rebuilt_body: list[str] = []
                j = 0
                while j < len(body):
                    if body[j] == "{":
                        b_end = _find_matching_brace(body, j)
                        if b_end == -1:
                            rebuilt_body.append(body[j:])
                            break
                        sub_str, sub_vis = _pseudo_transform_icu(body[j + 1 : b_end], mode)
                        visible += sub_vis
                        rebuilt_body.append("{" + sub_str + "}")
                        j = b_end + 1
                    else:
                        rebuilt_body.append(body[j])
                        j += 1
                out_parts.append("{" + parts[0] + "," + parts[1] + "," + "".join(rebuilt_body) + "}")
            else:
                token = text[i : close + 1]
                out_parts.append(f"\u2068{token}\u2069" if mode == "ar-XB" else token)
            i = close + 1
            buf_start = i
        else:
            i += 1

    _flush_literal(text[buf_start:])
    return "".join(out_parts), visible


def generate_pseudo_locale(base_catalog: dict[str, str], *, mode: str = "en-XA", expansion_pct: int = 40) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, text in base_catalog.items():
        body, visible_chars = _pseudo_transform_icu(text, mode)
        if mode == "en-XA":
            pad_len = max(2, int(round(visible_chars * (expansion_pct / 100.0))))
            pad = ("~" * pad_len)[:pad_len]
            out[key] = f"[!! {body} {pad} !!]"
        else:
            out[key] = f"\u200f[{body}]\u200f"
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="narrative_l10n_pipeline.py", description="Dialogue graph, XAG 104 subtitle, l10n & pseudo-l10n CLI.")
    sub = p.add_subparsers(dest="command", required=True)

    ad = sub.add_parser("audit-dialogue", help="Audit dialogue/storylet JSON graph and XAG 104 subtitle budgets.")
    ad.add_argument("dialogue_json", type=Path)
    ad.add_argument("--max-cpl", type=int, default=42)
    ad.add_argument("--max-cps", type=float, default=20.0)

    al = sub.add_parser("audit-l10n", help="Audit localized JSON catalogs against base en-US catalog.")
    al.add_argument("base_json", type=Path)
    al.add_argument("locale_files", nargs="+", type=Path, help="Localized JSON files named <bcp47>.json (e.g. ar.json ja-JP.json)")

    af = sub.add_parser("audit-font-rfn", help="Parse SFNT 'name' table (IDs 1,3,4,6,16,21) to ensure OFL-1.1-RFN removal.")
    af.add_argument("font_path", type=Path)
    af.add_argument("--reserved-name", action="append", required=True, help="Reserved Font Name to verify removed (repeatable)")

    ak = sub.add_parser("audit-kinsoku", help="Audit standalone text or subtitle JSON for UAX #14 CJK Kinsoku Shori & <= 10 CPS.")
    ak.add_argument("input_path", type=Path)
    ak.add_argument("--max-cjk-cps", type=float, default=10.0)
    ak.add_argument("--duration-ms", type=float, default=None)

    pl = sub.add_parser("pseudo-l10n", help="Generate en-XA (+40%%) or ar-XB (RTL BiDi) pseudo-locale JSON.")
    pl.add_argument("base_json", type=Path)
    pl.add_argument("--mode", choices=("en-XA", "ar-XB"), default="en-XA")
    pl.add_argument("--expansion-pct", type=int, default=40)
    pl.add_argument("--output", type=Path, default=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "audit-dialogue":
        doc = json.loads(args.dialogue_json.read_text(encoding="utf-8"))
        res = audit_dialogue_graph(doc, max_cpl=args.max_cpl, max_cps=args.max_cps)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-l10n":
        base = json.loads(args.base_json.read_text(encoding="utf-8"))
        locales = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in args.locale_files}
        res = audit_l10n_catalogs(base, locales)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-font-rfn":
        res = audit_font_rfn(args.font_path, reserved_names=args.reserved_name)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-kinsoku":
        res = audit_kinsoku(args.input_path, max_cjk_cps=args.max_cjk_cps, duration_ms=args.duration_ms)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "pseudo-l10n":
        base = json.loads(args.base_json.read_text(encoding="utf-8"))
        res = generate_pseudo_locale(base, mode=args.mode, expansion_pct=args.expansion_pct)
        text = json.dumps(res, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text, encoding="utf-8")
        else:
            print(text)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
