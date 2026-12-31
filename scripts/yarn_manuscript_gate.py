#!/usr/bin/env python3

from __future__ import annotations

import argparse
from bisect import bisect_left
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SCHEMA_VERSION = "1.0.0"
LINE_ID_RE = re.compile(r"^(?:line:)?[A-Za-z0-9_-]+$")
STAGE_ACTION_ARROW_RE = re.compile(r"<<\s*(?:stage|action)\b[^>]*->[^>]*>>", re.IGNORECASE)
UNESCAPED_BRACKET_CHOICE_RE = re.compile(r"^\s*->\s*\[(?!(?:select|plural|ordinal|nomarkup)\b)[^\]=/]+\]")
OPTIONAL_PRESENT_TRUE_RE = re.compile(r"<<\s*declare\s+\$present_[A-Za-z0-9_]+\s*=\s*true\b", re.IGNORECASE)
ACT_NAME_RE = re.compile(r"^act-(\d+)$", re.IGNORECASE)


class StrictJsonError(ValueError):
    pass


def normalize_lf_bytes(raw: bytes) -> bytes:
    return raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def sha256_lf_text(text: str) -> str:
    return hashlib.sha256(normalize_lf_bytes(text.encode("utf-8"))).hexdigest()


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in pairs:
        if key in out:
            raise StrictJsonError(f"Duplicate JSON object key '{key}'")
        out[key] = val
    return out


def _reject_non_finite(token: str) -> Any:
    raise StrictJsonError(f"Non-finite JSON constant '{token}' rejected")


def parse_strict_json(raw_text: str, *, exact_decimal: bool = False) -> Any:
    try:
        kwargs: dict[str, Any] = {"object_pairs_hook": _reject_duplicate_pairs, "parse_constant": _reject_non_finite}
        if exact_decimal:
            kwargs.update({"parse_float": Decimal, "parse_int": int})
        return json.loads(raw_text, **kwargs)
    except (StrictJsonError, json.JSONDecodeError, InvalidOperation, ValueError, RecursionError) as exc:
        raise StrictJsonError(str(exc)) from exc


def strict_json_equal(left: Any, right: Any) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, Decimal):
        return left.is_finite() and right.is_finite() and left == right
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(strict_json_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(strict_json_equal(a, b) for a, b in zip(left, right))
    return left == right


def discover_act_directories(scan_dir: Path) -> tuple[list[Path], list[Path], list[Path]]:
    act_dirs, meta_siblings, orphan_metas = [], [], []
    if not scan_dir.is_dir():
        return act_dirs, meta_siblings, orphan_metas
    entries = sorted(scan_dir.iterdir(), key=lambda p: p.name.casefold())
    dir_names = {e.name.casefold() for e in entries if e.is_dir()}
    for entry in entries:
        low = entry.name.casefold()
        if not low.startswith("act-"):
            continue
        if entry.is_dir() and ACT_NAME_RE.match(entry.name):
            act_dirs.append(entry)
        elif not entry.is_dir() and low.endswith(".meta"):
            (meta_siblings if entry.name[:-5].casefold() in dir_names else orphan_metas).append(entry)
    return act_dirs, meta_siblings, orphan_metas


def _scan_yarn_source(path: Path) -> tuple[list[str], int]:
    errors: list[str] = []
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"{path.name}: invalid or unreadable UTF-8 input ({exc})"], 0
    in_body = False
    is_optional = False
    nodes = 0
    for idx, line in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").splitlines(), start=1):
        stripped = line.strip()
        if not in_body:
            if stripped == "---":
                in_body, nodes = True, nodes + 1
            elif stripped.lower().startswith("tags:"):
                tags_val = stripped.split(":", 1)[1].strip()
                if "/" in tags_val:
                    errors.append(f"{path.name}:{idx}: '/' is forbidden in Yarn tags header ('{tags_val}')")
                if "optional_branch" in tags_val.split():
                    is_optional = True
        elif stripped == "===":
            in_body, is_optional = False, False
        else:
            if STAGE_ACTION_ARROW_RE.search(line):
                errors.append(f"{path.name}:{idx}: unescaped '->' inside <<stage>>/<<action>> command (use '→')")
            if UNESCAPED_BRACKET_CHOICE_RE.match(line):
                errors.append(f"{path.name}:{idx}: unescaped bracketed choice prompt '-> [...]' (escape as '-> \\[...\\]')")
            if is_optional and OPTIONAL_PRESENT_TRUE_RE.search(line):
                errors.append(f"{path.name}:{idx}: optional_branch $present_* declaration must default to false")
    return errors, nodes


def audit_yarn_isolation(project_paths: list[Path], *, scan_dir: Path | None = None) -> dict[str, Any]:
    if not project_paths:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["At least one .yarnproject path is required"], "metrics": {}}
    errors: list[str] = []
    file_owners: dict[Path, list[str]] = {}
    scanned_dirs: set[Path] = {scan_dir.resolve()} if scan_dir is not None else set()

    for proj_path in project_paths:
        if not proj_path.is_file():
            errors.append(f"{proj_path}: .yarnproject file not found")
            continue
        scanned_dirs.add(proj_path.parent.resolve())
        try:
            doc = parse_strict_json(proj_path.read_bytes().decode("utf-8-sig"))
        except (OSError, UnicodeDecodeError, StrictJsonError) as exc:
            errors.append(f"{proj_path.name}: invalid .yarnproject ({exc})")
            continue
        if not isinstance(doc, dict):
            errors.append(f"{proj_path.name}: .yarnproject root must be a JSON object")
            continue
        src_globs = doc.get("sourceFiles", ["**/*.yarn"])
        exc_globs = doc.get("excludeFiles", [])
        if not isinstance(src_globs, list) or not all(isinstance(g, str) and g.strip() for g in src_globs):
            errors.append(f"{proj_path.name}: sourceFiles must be a list of non-empty glob strings")
            continue
        if not isinstance(exc_globs, list) or not all(isinstance(g, str) for g in exc_globs):
            errors.append(f"{proj_path.name}: excludeFiles must be a list of glob strings")
            continue

        base = proj_path.parent.resolve()
        excluded = {m.resolve() for pat in exc_globs for m in base.glob(pat)}
        matched: set[Path] = set()
        for pat in src_globs:
            for match in base.glob(pat):
                resolved = match.resolve()
                if resolved in excluded or resolved.is_dir():
                    continue
                if resolved.name.casefold().endswith(".meta"):
                    errors.append(f"{proj_path.name}: sourceFiles matched Unity sidecar '{resolved.name}'")
                    continue
                matched.add(resolved)
        for src in sorted(matched):
            file_owners.setdefault(src, []).append(proj_path.name)

    for src, owners in sorted(file_owners.items()):
        if len(owners) > 1:
            errors.append(f"{src.name}: source file overlaps multiple .yarnproject files ({', '.join(owners)})")

    total_nodes = 0
    for src in sorted(file_owners):
        src_errs, node_count = _scan_yarn_source(src)
        errors.extend(src_errs)
        total_nodes += node_count
    act_dirs_found = meta_siblings_ignored = 0
    for sdir in sorted(scanned_dirs):
        act_dirs, meta_sibs, orphan_metas = discover_act_directories(sdir)
        act_dirs_found, meta_siblings_ignored = act_dirs_found + len(act_dirs), meta_siblings_ignored + len(meta_sibs)
        errors.extend(f"{o.name}: orphan act-* .meta file with no matching directory" for o in orphan_metas)

    return {
        "schema_version": SCHEMA_VERSION, "valid": not errors, "errors": errors,
        "metrics": {"projects_checked": len(project_paths), "unique_yarn_files": len(file_owners), "nodes_scanned": total_nodes, "act_directories": act_dirs_found, "act_meta_siblings_ignored": meta_siblings_ignored},
    }


def compute_minimum_removals(before_lines: list[str], after_lines: list[str]) -> tuple[int, int, int]:
    positions: dict[str, list[int]] = {}
    for idx in range(len(after_lines) - 1, -1, -1):
        positions.setdefault(after_lines[idx], []).append(idx)
    # WHY(platform): Git 2.43 Linux vs Git 2.56 Windows pair blank lines differently; reverse-order LIS yields exact invariant LCS.
    tails: list[int] = []
    for line in before_lines:
        for pos in positions.get(line, ()):
            slot = bisect_left(tails, pos)
            if slot == len(tails):
                tails.append(pos)
            else:
                tails[slot] = pos
    matched = len(tails)
    return len(before_lines) - matched, len(after_lines) - matched, matched


def diff_manuscript(before_path: Path, after_path: Path, *, max_removals: int | None = None) -> dict[str, Any]:
    if max_removals is not None and max_removals < 0:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["max_removals must be >= 0"], "metrics": {}}
    missing = [f"{lbl} manuscript not found: {p}" for lbl, p in (("before", before_path), ("after", after_path)) if not p.is_file()]
    if missing:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": missing, "metrics": {}}
    try:
        before_raw = normalize_lf_bytes(before_path.read_bytes())
        after_raw = normalize_lf_bytes(after_path.read_bytes())
        before_lines = before_raw.decode("utf-8").splitlines()
        after_lines = after_raw.decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Invalid UTF-8 manuscript input ({exc})"], "metrics": {}}

    min_rem, min_add, matched = compute_minimum_removals(before_lines, after_lines)
    before_sha = hashlib.sha256(before_raw).hexdigest()
    after_sha = hashlib.sha256(after_raw).hexdigest()
    errors = [f"minimum_removals={min_rem} exceeds --max-removals={max_removals}"] if (max_removals is not None and min_rem > max_removals) else []
    return {
        "schema_version": SCHEMA_VERSION, "valid": not errors, "errors": errors,
        "metrics": {"before_lines": len(before_lines), "after_lines": len(after_lines), "matched_lines": matched, "minimum_removals": min_rem, "minimum_additions": min_add, "before_sha256": before_sha, "after_sha256": after_sha, "identical": before_sha == after_sha},
    }


def _extract_instruction_line_id(inst: dict[str, Any]) -> Any:
    if "lineID" in inst:
        return inst["lineID"]
    ops = inst.get("operands")
    if isinstance(ops, list) and ops:
        return ops[0]["stringValue"] if isinstance(ops[0], dict) and "stringValue" in ops[0] else ops[0]
    return ops.get("lineID") if isinstance(ops, dict) else None


def _validate_ysc_document(doc: Any) -> tuple[list[str], int, set[str]]:
    if not isinstance(doc, dict):
        return ["ysc output root must be a JSON object"], 0, set()
    errors: list[str] = []
    init_vals = doc.get("initialValues")
    if init_vals is not None:
        if not isinstance(init_vals, dict):
            errors.append("initialValues must be a JSON object")
        else:
            for name, val in init_vals.items():
                if not isinstance(val, (bool, int, Decimal, str, type(None))):
                    errors.append(f"initialValues.{name}: non-scalar value type '{type(val).__name__}'")
                elif isinstance(val, Decimal) and not val.is_finite():
                    errors.append(f"initialValues.{name}: non-finite number")

    strings_tbl = doc.get("strings")
    if strings_tbl is not None and not isinstance(strings_tbl, dict):
        errors.append("strings table must be a JSON object")
        strings_tbl = None

    instruction_lists: list[tuple[str, list[Any]]] = []
    if "nodes" in doc:
        nodes = doc["nodes"]
        items = list(nodes.items()) if isinstance(nodes, dict) else ([(str(n.get("name", f"node_{i}") if isinstance(n, dict) else f"nodes[{i}]"), n) for i, n in enumerate(nodes)] if isinstance(nodes, list) else None)
        if items is None:
            errors.append("nodes must be an object or list")
        else:
            for nname, nobj in items:
                if isinstance(nobj, dict) and isinstance(nobj.get("instructions"), list):
                    instruction_lists.append((str(nname), nobj["instructions"]))
                else:
                    errors.append(f"nodes.{nname}: missing instructions list")
    elif isinstance(doc.get("instructions"), list):
        instruction_lists.append(("root", doc["instructions"]))
    else:
        errors.append("ysc output missing required 'nodes' or 'instructions'")

    checked = 0
    seen_ids: set[str] = set()
    for label, insts in instruction_lists:
        for idx, inst in enumerate(insts):
            if not isinstance(inst, dict):
                errors.append(f"{label}[{idx}]: instruction must be an object")
                continue
            checked += 1
            op = inst.get("opcode", inst.get("op", inst.get("instruction")))
            if op in ("runLine", "addOption"):
                lid = _extract_instruction_line_id(inst)
                if not isinstance(lid, str) or not LINE_ID_RE.fullmatch(lid):
                    errors.append(f"{label}[{idx}] ({op}): invalid or missing lineID {lid!r}")
                else:
                    seen_ids.add(lid)
                    if isinstance(strings_tbl, dict) and strings_tbl and lid not in strings_tbl:
                        errors.append(f"{label}[{idx}] ({op}): lineID '{lid}' missing from strings table")
    return errors, checked, seen_ids


def verify_ysc_output(primary_path: Path, *, second_path: Path | None = None, allow_key_order_diff: bool = False) -> dict[str, Any]:
    if not primary_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"ysc output not found: {primary_path}"], "metrics": {}}
    try:
        raw1 = primary_path.read_bytes()
        text1 = raw1.decode("utf-8")
        parse_strict_json(text1, exact_decimal=False)
        doc1 = parse_strict_json(text1, exact_decimal=True)
    except (OSError, UnicodeDecodeError, StrictJsonError) as exc:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Primary ysc JSON invalid: {exc}"], "metrics": {}}

    errors, inst_count, line_ids = _validate_ysc_document(doc1)
    sha1 = hashlib.sha256(raw1).hexdigest()
    sha2, byte_identical, json_equal = None, None, None
    if second_path is not None:
        if not second_path.is_file():
            errors.append(f"Second ysc output not found: {second_path}")
        else:
            try:
                raw2 = second_path.read_bytes()
                text2 = raw2.decode("utf-8")
                parse_strict_json(text2, exact_decimal=False)
                doc2 = parse_strict_json(text2, exact_decimal=True)
                sha2, byte_identical, json_equal = hashlib.sha256(raw2).hexdigest(), raw1 == raw2, strict_json_equal(doc1, doc2)
                if not json_equal:
                    errors.append("Double-compile semantic mismatch under strict Decimal/type equality")
                if not allow_key_order_diff and not byte_identical:
                    errors.append(f"Double-compile byte determinism failed ({sha1[:12]} != {sha2[:12]})")
            except (OSError, UnicodeDecodeError, StrictJsonError) as exc:
                errors.append(f"Second ysc JSON invalid: {exc}")

    return {
        "schema_version": SCHEMA_VERSION, "valid": not errors, "errors": errors,
        "metrics": {"instructions_checked": inst_count, "line_ids_count": len(line_ids), "primary_sha256": sha1, "second_sha256": sha2, "byte_identical": byte_identical, "strict_json_equal": json_equal},
    }


def register_yarn_subparsers(sub: Any) -> None:
    p_iso = sub.add_parser("audit-yarn-isolation", help="Audit .yarnproject source disjointness, UTF-8, tags, escapes, and act-* .meta traps.")
    p_iso.add_argument("project_files", nargs="+", type=Path)
    p_iso.add_argument("--scan-dir", type=Path, default=None)

    p_diff = sub.add_parser("diff-manuscript", help="Compute Git-version-invariant reverse-LIS minimum_removals with LF SHA-256 digests.")
    p_diff.add_argument("before_file", type=Path)
    p_diff.add_argument("after_file", type=Path)
    p_diff.add_argument("--max-removals", type=int, default=None)

    p_ysc = sub.add_parser("verify-ysc-output", help="Strict ysc JSON validation, exact Decimal equality, lineID checks, and double-compile determinism.")
    p_ysc.add_argument("primary_json", type=Path)
    p_ysc.add_argument("--second", type=Path, default=None)
    p_ysc.add_argument("--allow-key-order-diff", action="store_true")


def dispatch_yarn_command(args: argparse.Namespace) -> int | None:
    if args.command == "audit-yarn-isolation":
        res = audit_yarn_isolation(args.project_files, scan_dir=args.scan_dir)
    elif args.command == "diff-manuscript":
        res = diff_manuscript(args.before_file, args.after_file, max_removals=args.max_removals)
    elif args.command == "verify-ysc-output":
        res = verify_ysc_output(args.primary_json, second_path=args.second, allow_key_order_diff=args.allow_key_order_diff)
    else:
        return None
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["valid"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="yarn_manuscript_gate.py", description="Yarn 3.3 isolation, reverse-LIS manuscript diff, and strict ysc verifier.")
    register_yarn_subparsers(parser.add_subparsers(dest="command", required=True))
    return parser


def main(argv: list[str] | None = None) -> int:
    code = dispatch_yarn_command(build_parser().parse_args(argv))
    return 2 if code is None else code


if __name__ == "__main__":
    raise SystemExit(main())
