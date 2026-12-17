#!/usr/bin/env python3
"""Mechanical anti-slop, zero-narration-comment, and architecture boundary linter."""

from __future__ import annotations

import argparse, fnmatch, hashlib, json, re, subprocess, sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

try:
    from . import _code_lexer as lx
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import _code_lexer as lx

DEFAULTS: dict[str, object] = {
    "engine": "", "canonical_context_file": "AGENTS.md", "max_agents_md_lines": 120, "max_shim_lines": 10,
    "max_file_lines": 400, "duplicate_window_lines": 10, "strict_zero_inline_comments": False, "game_prod": False,
    "allow_paid_scenario_api": False, "layer_roots": ["src", "Assets/Scripts", "Source", "scripts", "app", "lib"],
    "layers": [], "internal_prefixes": [], "shipping_dirs": ["game", "product", "Assets", "Source"],
    "forbidden_in_shipping": ["tools/rehab", "blender_scripts", "mcp_servers", "authoring_tools"], "protected_paths": [],
    "disabled_rules": [], "warn_rules": [], "exclude_paths": [],
}
RULES: dict[str, tuple[str, str]] = {
    "SLOP-001": ("Narration, ASCII banners, and commented-out code add noise that future agent sessions imitate.", "Delete the comment; keep only docstrings or a concise 'WHY:' invariant comment."),
    "SLOP-002": ("Oversized monolith files cause agent context rot, merge collisions, and tangled responsibilities.", "Split cohesive responsibilities into smaller single-purpose modules with clean exports."),
    "SLOP-003": ("Duplicated logic multiplies bug surfaces when agents clone instead of reusing helpers.", "Extract the shared logic into a single utility module and import it in both places."),
    "SLOP-004": ("Bloated or competing context files degrade task accuracy and cause harness drift.", "Keep one canonical routing map within budget and short shims pointing to it."),
    "ARCH-001": ("Forward-only layers prevent circular dependencies and keep core logic free of UI/runtime.", "Move shared types into the base layer or invert the dependency via an interface."),
    "ARCH-002": ("Shipping builds must never bundle or import quarantined authoring tools or scripts.", "Move authoring files out of shipping directories and remove runtime imports/references."),
    "GAME-001": ("gltf" "pack strips VRM extensions/spring bones and breaks humanoid rigs.", "Exclude .vrm files from gltf" "pack pipelines; optimize only .glb/.gltf assets."),
    "GAME-002": ("Unity glTFast 6.2 fails to decode meshopt-zlib, KHR quantization edge flags, or WebP.", "Use Unity-safe preset: gltfpack -i in.glb -o out.glb -kn -km -ke (or -cc)."),
    "GAME-003": ("Untrusted pickle/YAML/torch payloads execute arbitrary code on load.", "Use safetensors, yaml.safe_load(), allow_pickle=False, or torch.load(..., weights_only=True)."),
    "GAME-004": ("Paid Scenario API calls require explicit M0 owner budget and license approval.", "Remove the paid Scenario API reference or set allow_paid_scenario_api: true after M0 approval."),
}
STANDARD_CONTEXT_DOCS = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "COPILOT.md", ".cursorrules", ".windsurfrules", ".clinerules", ".github/copilot-instructions.md")
DUP_SKIP_DIRS, WS_RE = frozenset(("tests", "test", "__tests__", "spec", "specs")), re.compile(r"\s+")
DUP_SKIP_GLOBS = ("*.generated.*", "*.g.cs", "*.g.dart", "*.designer.cs", "*.pb.go", "*_pb2.py", "*.d.ts", "*.min.*", "test_*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*", "*tests.cs", "*test.cs")
BOILERPLATE_RE = re.compile(r"^\s*(?:import\b|from\s+\S+\s+import\b|(?:global\s+)?using\b|#\s*include\b|package\b|namespace\b|extern\s+crate\b|use\s+|export\s+.*?\s+from\b)")
GAME_CFG_EXTS, OVERSIZED_SUFFIXES = frozenset(".json .yaml .yml .toml .env".split()), ("|max_file_lines", "|oversized", "|oversized_shim")
GAME_TEXT_RULES = (
    ("GAME-001", re.compile(r"\bgltf" r"pack\b[^\n]*[.]vrm\b", re.IGNORECASE), "gltf" "pack invoked on a .vrm avatar file"),
    ("GAME-002", re.compile(r"\bgltf" r"pack\b[^\n]*(?:-cz\b|-ce\s+khr\b|-tw\b)", re.IGNORECASE), "Unity glTFast 6.2 incompatible gltf" "pack flag detected (-cz, -ce khr, or -tw)"),
    ("GAME-004", re.compile(r"api\.cloud\." r"scenario\.com|gamedev-" r"scenario-api", re.IGNORECASE), "Paid Scenario API endpoint/plugin referenced without allow_paid_scenario_api approval"),
)


class ConfigError(Exception):
    """Raised on invalid config, baseline, or git arguments (maps to exit 2)."""


@dataclass
class Violation:
    rule: str
    path: str
    line: int
    problem: str
    why: str
    fix: str
    fingerprint: str = ""
    severity: str = "error"


def _sha12(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def _make(rule: str, path: str, line: int, problem: str, fp: str, fix: str | None = None) -> Violation:
    return Violation(rule, path, line, problem, RULES[rule][0], fix or RULES[rule][1], fp)


def load_config(root: Path, config_path: str | None) -> dict[str, object]:
    """Load and strictly validate .rehab-lint.json against schema and runtime types."""
    cfg = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    cfg_file = Path(config_path) if config_path else root / ".rehab-lint.json"
    if not cfg_file.is_file():
        if config_path:
            raise ConfigError(f"Config file not found: {cfg_file}")
        return cfg
    try:
        user_cfg = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Invalid JSON in {cfg_file}: {exc}. Fix syntax and retry.") from exc
    if not isinstance(user_cfg, dict):
        raise ConfigError(f"{cfg_file} must contain a JSON object at top level.")
    if (unknown := sorted(set(user_cfg) - set(DEFAULTS))):
        raise ConfigError(f"Unknown key(s) in {cfg_file}: {', '.join(unknown)}. Valid keys: {', '.join(sorted(DEFAULTS))}")
    for key, val in user_cfg.items():
        dflt = DEFAULTS[key]
        if (isinstance(dflt, bool) and not isinstance(val, bool)) or (isinstance(dflt, int) and not isinstance(dflt, bool) and (not isinstance(val, int) or isinstance(val, bool) or val <= 0)) or (isinstance(dflt, str) and not isinstance(val, str)) or (isinstance(dflt, list) and (not isinstance(val, list) or not all(isinstance(x, str) for x in val))):
            raise ConfigError(f"Config '{key}' has invalid value/type {val!r} (expected {type(dflt).__name__}).")
        cfg[key] = val
    return cfg


def _git_lines(root: Path, *args: str) -> tuple[int, list[str], str]:
    try:
        proc = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=str(root), capture_output=True, text=True, timeout=30)
    except OSError as exc:
        raise ConfigError(f"Failed to invoke git: {exc}") from exc
    return proc.returncode, [lx.normalize_rel(x.strip()) for x in proc.stdout.splitlines() if x.strip()], proc.stderr.strip()


def git_changed_files(root: Path, diff_ref: str | None) -> list[str]:
    """Collect changed and untracked files via git diff + git ls-files."""
    rc, lines, err = _git_lines(root, "diff", "--name-only", "--diff-filter=ACMR", diff_ref or "HEAD")
    if rc == 0:
        found = set(lines)
    elif diff_ref:
        raise ConfigError(f"git diff {diff_ref} failed: {err}")
    else:
        if (wt := _git_lines(root, "rev-parse", "--is-inside-work-tree"))[0] != 0:
            raise ConfigError(f"--changed-only requires a git repository: {wt[2] or err}")
        found = set(_git_lines(root, "diff", "--name-only", "--diff-filter=ACMR")[1] + _git_lines(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR")[1])
    rc_u, untracked, _ = _git_lines(root, "ls-files", "--others", "--exclude-standard")
    return sorted(found | (set(untracked) if rc_u == 0 else set()))


def check_context_docs(root: Path, cfg: dict[str, object], target_set: set[str] | None, out: list[Violation], file_lines: dict[str, int] | None = None) -> None:
    """Validate canonical context doc length, shim limits/links, and single-source-of-truth."""
    max_agents, max_shim = int(cfg["max_agents_md_lines"]), int(cfg["max_shim_lines"])
    excludes, canon = [str(x) for x in cfg["exclude_paths"]], lx.normalize_rel(str(cfg["canonical_context_file"]))
    docs = [canon] + [d for d in STANDARD_CONTEXT_DOCS if d.lower() != canon.lower()]
    if target_set is not None and not any(d in target_set for d in docs):
        return
    existing = {d: (txt, txt.splitlines()) for d in docs if (root / d).is_file() and not lx.is_excluded(d, excludes) and (txt := lx.read_text_safe(root / d)) is not None}
    non_shims, canon_exists = [d for d, (_, ls) in existing.items() if len(ls) > max_shim], canon in existing
    for doc, (txt, lines) in existing.items():
        if file_lines is not None:
            file_lines[doc] = len(lines)
        head = "\n".join(lines[:3])
        if lx.SUPPRESS_RE.search(head) and "SLOP-004" in head.upper():
            continue
        if doc == canon or not canon_exists:
            if len(lines) > max_agents:
                out.append(_make("SLOP-004", doc, max_agents + 1, f"{doc} has {len(lines)} lines (limit: {max_agents})", f"SLOP-004|{doc}|oversized", f"Trim {doc} to <= {max_agents} lines: exact commands, hard rules, and pointers to docs/."))
        elif len(lines) > max_shim:
            out.append(_make("SLOP-004", doc, max_shim + 1, f"{doc} has {len(lines)} lines alongside {canon} (shim limit: {max_shim})", f"SLOP-004|{doc}|oversized_shim", f"Replace {doc} with a <= {max_shim}-line shim directing the agent to read {canon}."))
        elif canon.lower() not in txt.lower() and Path(canon).name.lower() not in txt.lower():
            out.append(_make("SLOP-004", doc, 1, f"{doc} shim does not reference canonical {canon}", f"SLOP-004|{doc}|unlinked_shim", f"Update {doc} to explicitly instruct reading {canon}."))
    if not canon_exists and len(non_shims) > 1:
        for doc in non_shims[1:]:
            out.append(_make("SLOP-004", doc, 1, f"Multiple non-shim context docs exist ({', '.join(non_shims)})", f"SLOP-004|{doc}|multiple_canonical", f"Consolidate into {canon} (<= {max_agents} lines) and convert {doc} to a shim referencing {canon}."))


def _has_seg_seq(parts: list[str], seq: tuple[str, ...]) -> bool:
    return bool(seq) and any(tuple(parts[i : i + len(seq)]) == seq for i in range(len(parts) - len(seq) + 1))


def _is_dup_skipped(rel: str) -> bool:
    p = PurePosixPath(rel)
    return any(s.lower() in DUP_SKIP_DIRS for s in p.parts[:-1]) or any(fnmatch.fnmatch(p.name.lower(), g) for g in DUP_SKIP_GLOBS)


def _is_unity_project(root: Path, engine: str) -> bool:
    if (eng := engine.strip().lower()) and eng != "auto":
        return eng == "unity"
    mf = root / "Packages" / "manifest.json"
    return (root / "ProjectSettings" / "ProjectVersion.txt").is_file() or ((root / "Assets").is_dir() and (root / "ProjectSettings").is_dir()) or (mf.is_file() and "com.unity." in (lx.read_text_safe(mf) or ""))


def _check_duplicates(block_map: dict[str, list[tuple[str, int]]], dup_window: int, sup_by_file: dict[str, dict[int, set[str]]], out: list[Violation]) -> None:
    by_pair: dict[tuple[str, str], list[tuple[int, int, str]]] = defaultdict(list)
    for dig, locs in block_map.items():
        for other in (locs[1:] if len(locs) >= 2 else ()):
            if other[0] != locs[0][0] or abs(other[1] - locs[0][1]) >= dup_window:
                a, b = (locs[0], other) if locs[0] <= other else (other, locs[0])
                by_pair[(a[0], b[0])].append((a[1], b[1], dig))
    for (fa, fb), items in sorted(by_pair.items()):
        merged: list[list[object]] = []
        for la, lb, dig in sorted(items):
            if (hit := next((sp for sp in merged if la <= int(sp[1]) + 1 and int(sp[2]) - 1 <= lb <= int(sp[3]) + 1), None)):
                hit[1], hit[3] = max(int(hit[1]), la + dup_window - 1), max(int(hit[3]), lb + dup_window - 1)
            else:
                merged.append([la, la + dup_window - 1, lb, lb + dup_window - 1, dig])
        for la, _, lb, _, dig in merged:
            if not lx.is_suppressed(sup_by_file.get(fb, {}), int(lb), "SLOP-003"):
                out.append(_make("SLOP-003", fb, int(lb), f"Duplicated {dup_window}+ line code block also found in {fa}:{la}", f"SLOP-003|{fb}|{dig}", f"Extract the shared logic into a single utility and reuse it in {fa} and {fb}."))


def lint_repo(root: Path, cfg: dict[str, object], target_files: list[str] | None = None, file_lines: dict[str, int] | None = None) -> list[Violation]:
    """Run all enabled anti-slop, boundary, quarantine, and game-prod checks."""
    out: list[Violation] = []
    excludes, target_set = [str(x) for x in cfg["exclude_paths"]], (set(target_files) if target_files is not None else None)
    check_context_docs(root, cfg, target_set, out, file_lines)
    max_lines, dup_window = int(cfg["max_file_lines"]), int(cfg["duplicate_window_lines"])
    strict_zero, game_prod, allow_paid, unity_on = bool(cfg["strict_zero_inline_comments"]), bool(cfg["game_prod"]), bool(cfg["allow_paid_scenario_api"]), _is_unity_project(root, str(cfg["engine"]))
    layers, prefixes = [str(x) for x in cfg["layers"]], [str(x) for x in cfg["internal_prefixes"]]
    layer_roots = sorted((tuple(p for p in PurePosixPath(lx.normalize_rel(str(r))).parts if p) for r in cfg["layer_roots"]), key=len, reverse=True)
    ship_dirs = [lx.normalize_rel(str(d)).rstrip("/").lower() for d in cfg["shipping_dirs"] if str(d).strip()]
    forb_seqs = [tuple(p for p in lx.normalize_rel(str(f)).rstrip("/").lower().split("/") if p) for f in cfg["forbidden_in_shipping"] if str(f).strip()]
    forb_re = re.compile(r"""['"`](?:[^'"`\n]*[/\\])?(?:""" + "|".join(r"[/\\]".join(re.escape(p) for p in s) for s in forb_seqs) + r""")[/\\][^'"`\n]*['"`]""", re.IGNORECASE) if forb_seqs else None
    files = list(lx.iter_repo_files(root, excludes)) if target_files is None else [root / rel for rel in sorted(target_set or ()) if (root / rel).is_file() and not lx.is_excluded(rel, excludes) and not any(s in lx.SKIP_DIRS for s in PurePosixPath(rel).parts[:-1])]
    block_map, sup_by_file = defaultdict(list), {}

    for p in files:
        rel = lx.normalize_rel(p.relative_to(root).as_posix())
        rel_low, ext, name_low = rel.lower(), p.suffix.lower(), p.name.lower()
        is_unity_editor = rel_low.startswith("assets/editor/") or (rel_low.startswith("assets/") and "/editor/" in rel_low)
        in_ship = any(rel_low == sd or rel_low.startswith(sd + "/") for sd in ship_dirs) and not is_unity_editor
        if game_prod and in_ship and forb_seqs:
            rparts = [s.lower() for s in PurePosixPath(rel).parts]
            if (seq := next((sq for sq in forb_seqs if _has_seg_seq(rparts[:-1], sq) or (len(sq) == 1 and rparts[-1] == sq[0])), None)):
                out.append(_make("ARCH-002", rel, 1, f"Quarantined authoring path '{'/'.join(seq)}' inside shipping directory", f"ARCH-002|{rel}|path:{'/'.join(seq)}", f"Move '{rel}' out of shipping directories into top-level '{'/'.join(seq)}/'."))
        is_code = ext in lx.CODE_EXTS
        is_game = is_code or ext in lx.SCRIPT_EXTS or p.name in lx.BUILD_FILENAMES or (rel_low.startswith(".github/workflows/") and ext in (".yml", ".yaml"))
        is_cfg_game = ext in GAME_CFG_EXTS or name_low == ".env" or name_low.startswith(".env.")
        if (not is_code and not (game_prod and (is_game or is_cfg_game))) or (text := lx.read_text_safe(p)) is None:
            continue
        raw_lines, line_count = text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), len(text.splitlines())
        if file_lines is not None:
            file_lines[rel] = line_count
        comments, code_lines = lx.lex_source(text, ext, p.name)
        sup_by_file[rel] = sup = lx.extract_suppressions(comments)
        if is_code:
            if line_count > max_lines and not any(lx.is_suppressed(sup, ln, "SLOP-002") for ln in (1, 2, max_lines + 1)):
                out.append(_make("SLOP-002", rel, max_lines + 1, f"File has {line_count} lines (limit: {max_lines})", f"SLOP-002|{rel}|max_file_lines"))
            for tok in comments:
                if (kind := lx.classify_slop_comment(tok, ext, raw_lines, strict_zero)) and not lx.is_suppressed(sup, tok.line_no, "SLOP-001"):
                    msg = f"Inline comment disallowed under strict policy: {tok.text[:72]}" if kind == "strict" else f"AI comment slop ({kind}): {tok.text[:72]}"
                    out.append(_make("SLOP-001", rel, tok.line_no, msg, f"SLOP-001|{rel}|{_sha12(WS_RE.sub(' ', tok.text))}"))
            if not _is_dup_skipped(rel):
                segs_run: list[list[tuple[int, str]]] = [[]]
                for idx, (rln, cln) in enumerate(zip(raw_lines, code_lines), start=1):
                    if not rln.strip():
                        segs_run.append([])
                    elif len(norm := WS_RE.sub(" ", cln.strip())) >= 12 and not BOILERPLATE_RE.match(norm):
                        segs_run[-1].append((idx, norm))
                for seg in segs_run:
                    for i in range(max(0, len(seg) - dup_window + 1)):
                        block_map[_sha12("\n".join(x[1] for x in seg[i : i + dup_window]))].append((rel, seg[i][0]))
            imports = lx.extract_imports("\n".join(code_lines), ext)
            if layers and (src_idx := lx.layer_from_parts(list(PurePosixPath(rel).parts[:-1]), layers, layer_roots)) is not None:
                seen_arch1: set[tuple[int, int]] = set()
                for ln, tgt, kind in imports:
                    if not lx.is_suppressed(sup, ln, "ARCH-001") and (dst_idx := lx.target_layer_idx(rel, tgt, kind, ext, layers, layer_roots, prefixes, root)) is not None and dst_idx > src_idx and (ln, dst_idx) not in seen_arch1:
                        seen_arch1.add((ln, dst_idx))
                        out.append(_make("ARCH-001", rel, ln, f"Backward layer import: '{layers[src_idx]}' imports higher layer '{layers[dst_idx]}' ({tgt})", f"ARCH-001|{rel}|{layers[src_idx]}->{layers[dst_idx]}:{tgt}", f"Move shared types into '{layers[0]}' or invert the dependency via an interface."))
            if game_prod and in_ship and forb_seqs:
                hit_lns: set[int] = set()
                for ln, tgt, kind in imports:
                    if ln not in hit_lns and not lx.is_suppressed(sup, ln, "ARCH-002"):
                        segs = [s.lower() for s in re.split(r"[/\\.]|::", lx.resolve_rel_import(rel, tgt, ext) if kind == "rel" else tgt) if s]
                        if (seq := next((sq for sq in forb_seqs if _has_seg_seq(segs, sq)), None)):
                            hit_lns.add(ln)
                            out.append(_make("ARCH-002", rel, ln, f"Shipping code imports quarantined authoring path '{'/'.join(seq)}' ({tgt})", f"ARCH-002|{rel}|imp:{tgt}"))
                if forb_re:
                    for ln, cln in enumerate(code_lines, start=1):
                        if ln not in hit_lns and not lx.is_suppressed(sup, ln, "ARCH-002") and (m := forb_re.search(cln)):
                            ref = m.group(0).strip("'\"`")
                            out.append(_make("ARCH-002", rel, ln, f"Shipping code references quarantined authoring path ({ref})", f"ARCH-002|{rel}|ref:{_sha12(ref)}"))
        if game_prod and (is_game or is_cfg_game):
            for ln, cln in enumerate(code_lines, start=1):
                for rule_id, rx, prob in GAME_TEXT_RULES:
                    if (rule_id != "GAME-004" and not is_game) or (rule_id == "GAME-002" and not unity_on) or (rule_id == "GAME-004" and allow_paid):
                        continue
                    if rx.search(cln) and not lx.is_suppressed(sup, ln, rule_id):
                        out.append(_make(rule_id, rel, ln, prob, f"{rule_id}|{rel}|{_sha12(cln.strip())}"))
            if ext == ".py":
                for ln, desc in lx.find_unsafe_python_loads(text):
                    if not lx.is_suppressed(sup, ln, "GAME-003"):
                        out.append(_make("GAME-003", rel, ln, desc, f"GAME-003|{rel}|{_sha12(raw_lines[ln - 1].strip() if 0 < ln <= len(raw_lines) else desc)}"))

    _check_duplicates(block_map, dup_window, sup_by_file, out)
    disabled, warn_set = {str(r).upper() for r in cfg["disabled_rules"]}, {str(r).upper() for r in cfg["warn_rules"]}
    kept = [v for v in out if v.rule.upper() not in disabled]
    for v in kept:
        v.severity = "warning" if v.rule.upper() in warn_set else "error"
    return kept


def _line_count_for(root: Path, v: Violation, file_lines: dict[str, int] | None) -> int | None:
    return file_lines[v.path] if (file_lines and v.path in file_lines) else (int(m.group(1)) if (m := re.search(r"has (\d+) lines", v.problem)) else (len(t.splitlines()) if (t := lx.read_text_safe(root / v.path)) is not None else None))


def _write_baseline(path: Path, fps: list[str], caps: dict[str, int]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 1, "fingerprints": sorted(fps), **({"line_caps": dict(sorted(caps.items()))} if caps else {})}, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Failed to write baseline {path}: {exc}") from exc


def _apply_baseline(path: Path, root: Path, violations: list[Violation], scanned: set[str] | None, ratchet: bool = False, file_lines: dict[str, int] | None = None) -> tuple[list[Violation], tuple[int, int] | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Failed to read baseline {path}: {exc}") from exc
    fps, raw_caps = (data.get("fingerprints"), data.get("line_caps", {})) if isinstance(data, dict) else (None, None)
    if not isinstance(fps, list) or not all(isinstance(x, str) for x in fps) or not isinstance(raw_caps, dict) or not all(isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) for k, v in raw_caps.items()):
        raise ConfigError(f"Baseline {path} must have list[str] 'fingerprints' and optional dict[str, int] 'line_caps'.")
    line_caps, budget, matched, kept_new, cur_caps = {lx.normalize_rel(k): v for k, v in raw_caps.items()}, Counter(fps), Counter(), [], {}
    for v in violations:
        is_cap = v.fingerprint.endswith(OVERSIZED_SUFFIXES)
        lc = _line_count_for(root, v, file_lines) if is_cap else None
        if budget[v.fingerprint] > 0:
            budget[v.fingerprint] -= 1
            matched[v.fingerprint] += 1
            if is_cap and v.path in line_caps and lc is not None and lc > line_caps[v.path]:
                cur_caps[v.path], v.problem = line_caps[v.path], f"{v.problem} (grew past baseline cap {line_caps[v.path]})"
                kept_new.append(v)
            elif is_cap and lc is not None:
                cur_caps[v.path] = min(line_caps.get(v.path, lc), lc)
        else:
            kept_new.append(v)
    if not ratchet:
        return kept_new, None
    shrunk, seen = [], Counter()
    for fp in fps:
        fp_rule, fp_path = (fp.split("|", 2)[0], fp.split("|", 2)[1]) if "|" in fp else ("", "")
        keep = scanned is not None and (fp_rule == "SLOP-003" or (fp_path not in scanned and (not fp_path or (root / fp_path).exists())))
        if keep or seen[fp] < matched[fp]:
            if not keep:
                seen[fp] += 1
            shrunk.append(fp)
    cap_paths = {fp.split("|", 2)[1] for fp in shrunk if fp.endswith(OVERSIZED_SUFFIXES) and "|" in fp}
    new_caps = {p: cur_caps.get(p, line_caps[p]) for p in sorted(cap_paths) if p in cur_caps or p in line_caps}
    if not any(v.severity != "warning" for v in kept_new) and (len(shrunk) < len(fps) or new_caps != line_caps):
        _write_baseline(path, shrunk, new_caps)
        return kept_new, (len(fps), len(shrunk))
    return kept_new, None


def _resolve_targets(root: Path, raw_files: list[str], changed: bool, diff_ref: str | None) -> list[str] | None:
    if not (raw_files or changed or diff_ref):
        return None
    targets: set[str] = set(git_changed_files(root, diff_ref) if (changed or diff_ref) else [])
    for rf in raw_files:
        cand = Path(rf)
        res = cand.resolve() if cand.is_absolute() else ((Path.cwd() / cand).resolve() if (Path.cwd() / cand).exists() else (root / cand).resolve())
        if res.is_file() and res.is_relative_to(root):
            targets.add(lx.normalize_rel(res.relative_to(root).as_posix()))
    return sorted(targets)


def main() -> int:
    parser = argparse.ArgumentParser(description="Anti-slop & architectural boundary linter.")
    parser.add_argument("paths", nargs="*", help="Target repository root and/or explicit files")
    for flg, hlp in (("--repo", "Explicit repo root"), ("--config", "Path to .rehab-lint.json"), ("--diff", "Lint files changed vs git ref + untracked"), ("--baseline", "Baseline JSON (read-only unless --ratchet-baseline)"), ("--write-baseline", "Write violations to baseline JSON")):
        parser.add_argument(flg, default=None, help=hlp)
    for flg, hlp in (("--changed-only", "Lint git changed/untracked files"), ("--ratchet-baseline", "Explicitly shrink --baseline on disk"), ("--hook-exit-2", "Exit 2 on stderr when errors exist"), ("--game-prod", "Enable Game-Prod rules"), ("--strict-zero-comments", "Disallow non-allowlisted comments"), ("--json", "Emit JSON violations")):
        parser.add_argument(flg, action="store_true", help=hlp)
    args = parser.parse_args()
    try:
        if args.ratchet_baseline and not args.baseline:
            raise ConfigError("--ratchet-baseline requires --baseline <path>.")
        root, raw_files = (Path(args.repo).resolve(), list(args.paths)) if args.repo else ((Path(args.paths[0]).resolve(), list(args.paths[1:])) if args.paths and Path(args.paths[0]).is_dir() else (Path.cwd().resolve(), list(args.paths)))
        if not root.is_dir():
            raise ConfigError(f"Repository root is not a directory: {root}")
        cfg = load_config(root, args.config)
        cfg["game_prod"], cfg["strict_zero_inline_comments"] = bool(cfg["game_prod"]) or args.game_prod, bool(cfg["strict_zero_inline_comments"]) or args.strict_zero_comments
        target_files, file_lines = _resolve_targets(root, raw_files, args.changed_only, args.diff), {}
        violations = lint_repo(root, cfg, target_files, file_lines)
        if args.write_baseline:
            bl_out = Path(args.write_baseline)
            bl_out = bl_out if bl_out.is_absolute() else (root / bl_out)
            caps = {v.path: lc for v in violations if v.fingerprint.endswith(OVERSIZED_SUFFIXES) and (lc := _line_count_for(root, v, file_lines)) is not None}
            _write_baseline(bl_out, [v.fingerprint for v in violations], caps)
            print(f"anti_slop_lint: WROTE BASELINE ({len(violations)} fingerprint(s) -> {bl_out})")
            return 0
        bl_in = Path(args.baseline) if args.baseline else None
        if bl_in is not None and not bl_in.is_absolute() and not bl_in.exists() and (root / bl_in).exists():
            bl_in = root / bl_in
        violations, shrink = _apply_baseline(bl_in, root, violations, set(target_files) if target_files is not None else None, args.ratchet_baseline, file_lines) if bl_in else (violations, None)
    except ConfigError as exc:
        print(f"anti_slop_lint: CONFIG ERROR -- {exc}", file=sys.stderr)
        return 2

    errors = [v for v in violations if v.severity != "warning"]
    stream = sys.stderr if (args.hook_exit_2 and errors) else sys.stdout
    if args.json:
        print(json.dumps([v.__dict__ for v in violations], indent=2), file=stream)
    else:
        for v in violations:
            tag = f"[{v.rule}] (WARN)" if v.severity == "warning" else f"[{v.rule}]"
            print(f"{tag} {v.path}:{v.line} -- {v.problem}\n  WHY: {v.why}\n  FIX: {v.fix}", file=stream)
        note, warns = (f" (baseline shrunk: {shrink[0]} -> {shrink[1]})" if shrink else ""), len(violations) - len(errors)
        print(f"anti_slop_lint: PASS (0 error(s){f', {warns} warning(s)' if warns else ''}){note}" if not errors else f"\nanti_slop_lint: FAIL ({len(errors)} error(s), {warns} warning(s)){note}", file=stream)
    return (2 if args.hook_exit_2 else 1) if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
