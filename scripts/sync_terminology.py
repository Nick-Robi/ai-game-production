#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import vocab_hook, vocab_matcher as vm, vocab_retrieval as vr, vocab_translator as vt

GROUP_TITLES: dict[str, tuple[str, str]] = {
    "G01": ("group-01-lighting-gi.md", "Group 01: Lighting & Global Illumination"),
    "G02": ("group-02-rendering-pipeline.md", "Group 02: Rendering Pipeline & Graphics Architecture"),
    "G03": ("group-03-shaders-materials.md", "Group 03: Shaders, Materials & Textures"),
    "G04": ("group-04-postprocessing-optics.md", "Group 04: Post-Processing, Color & Camera Optics"),
    "G05": ("group-05-3d-art-animation.md", "Group 05: 3D Modeling, Art Styles & Animation"),
    "G06": ("group-06-game-feel-camera.md", "Group 06: Game Feel (\"Juice\"), Controls & Camera"),
    "G07": ("group-07-physics-collision.md", "Group 07: Physics, Collision & Simulation"),
    "G08": ("group-08-ai-navigation.md", "Group 08: Game AI & Navigation"),
    "G09": ("group-09-engine-architecture.md", "Group 09: Engine Architecture, Patterns & Performance"),
    "G10": ("group-10-multiplayer-backend.md", "Group 10: Multiplayer, Netcode & Backend"),
    "G11": ("group-11-audio-sound.md", "Group 11: Audio & Sound Design"),
    "G12": ("group-12-ui-design-production.md", "Group 12: UI/UX, Game Design & Production"),
    "G13": ("group-13-production-engineering.md", "Group 13: Production Engineering (Astra 16 Domains)"),
}

REQUIRED_COUNT_KEYS: tuple[str, ...] = (
    "core_309_total", "core_309_preserved_unique", "gamedev_ext_pack",
    "verbatim_gamedev_total", "production_eng_pack", "total_unified",
)
FORBIDDEN_BUNDLE_REFS: tuple[str, ...] = (
    ".agents/skills/", "studio/vocabulary/", "studio/game_knowledge.tsv",
    "studio_orchestrator.py", "sync_terminology.py", "check_repository.py", "release_compliance_pipeline.py",
)

BACKTICK_RE = re.compile(r"`([^`\n]+)`")
FENCE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.S)
BUNDLE_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])((?:[A-Za-z0-9_.*-]+/)+[A-Za-z0-9_.*-]+(?:\.[A-Za-z0-9*]+)?|"
    r"[A-Za-z0-9_.*-]+\.(?:md|json|py|tsv)|LICENSE)(?![A-Za-z0-9_.-])"
)
NON_PATH_SLASH_TOKENS = frozenset({"Host/Origin", "look-dev/mood/UI", "look-dev/HUD", "AidenKim923/MonkeyMode", "UI/UX"})


def _render_group_markdown(title: str, items: list[dict[str, Any]]) -> str:
    lines = [
        f"# {title}",
        "",
        "<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->",
        "",
        f"Total concepts in this reference pack: **{len(items)}**.",
        "",
    ]
    subgroups: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        subgroups.setdefault(item["subgroup"] or "General", []).append(item)
    for sg, sg_items in subgroups.items():
        lines.extend([f"## {sg}", ""])
        for item in sg_items:
            aliases = ", ".join(item["aliases"][:6])
            symptoms = "; ".join(item["symptoms"][:3])
            roles = ", ".join(f"`{r}`" for r in item["roles"])
            lines.extend([
                f"### {item['term']}",
                f"- **Plain English**: {item['plain_english']}",
                f"- **Aliases**: {aliases}",
                f"- **Common Symptoms**: {symptoms}",
                f"- **Example Prompt**: {item['example_prompt']}",
                f"- **Owning Roles**: {roles}",
                f"- **Guidance**: {item['guidance']}",
                f"- **Tradeoff**: {item['tradeoff']}",
                f"- **Verification**: {item['test']}",
                "",
            ])
    return "\n".join(lines).rstrip() + "\n"


def _require_counts(counts: dict[str, int]) -> dict[str, int]:
    missing = [k for k in REQUIRED_COUNT_KEYS if k not in counts or not isinstance(counts[k], int) or counts[k] <= 0]
    if missing:
        raise ValueError("Missing or invalid vocabulary count key(s): " + ", ".join(missing))
    return {k: counts[k] for k in REQUIRED_COUNT_KEYS}


def _apply_rewrites(text: str, rewrites: tuple[tuple[str, str], ...], label: str) -> str:
    out = text.replace("\r\n", "\n")
    for src, dst in rewrites:
        if src not in out:
            raise ValueError(f"Bundle derivation drift in {label}: missing marker {src!r}")
        out = out.replace(src, dst)
    for bad in FORBIDDEN_BUNDLE_REFS:
        if bad in out:
            raise ValueError(f"Bundle derivation leaked repo reference {bad!r} in {label}")
    return out if out.endswith("\n") else out + "\n"


def _validate_skill_counts(skill_text: str, counts: dict[str, int]) -> list[str]:
    req = _require_counts(counts)
    expected_snippets = (
        f"({req['verbatim_gamedev_total']} verbatim entries + {req['core_309_preserved_unique']} preserved studio-unique core terms)",
        f"({req['core_309_total']} SHA-256-locked labels)",
        f"({req['gamedev_ext_pack']} deduplicated entries covering all {req['verbatim_gamedev_total']} verbatim user terms)",
        f"({req['production_eng_pack']} concepts)",
        f"({req['production_eng_pack']} Astra concepts",
    )
    return [s for s in expected_snippets if s not in skill_text]


def _derive_bundle_skill_md(root: Path, counts: dict[str, int]) -> str:
    req = _require_counts(counts)
    skill_path = root / ".agents/skills/mm-terminology/SKILL.md"
    raw = skill_path.read_text(encoding="utf-8")
    if missing_counts := _validate_skill_counts(raw, req):
        raise ValueError("SKILL.md count drift: " + "; ".join(missing_counts))
    rewrites: tuple[tuple[str, str], ...] = (
        ("see `LICENSE` and `NOTICE.md`", "see `mm-terminology/LICENSE` and `mm-terminology/NOTICE.md`"),
        (
            "; stripped `.monkeymode/` stubs, `NO_COMMENT` hook, `setup_project.py`, `mm-agents/*`, and `mm-concept-art`.",
            ".",
        ),
        (
            f"immutable core `studio/game_knowledge.tsv` ({req['core_309_total']} SHA-256-locked labels)",
            f"the precompiled {req['core_309_total']}-term immutable core inside `mm-terminology/references/vocab_index.json`",
        ),
        ("`studio/vocabulary/core_gamedev_ext.tsv`", "`vocabulary/core_gamedev_ext.tsv`"),
        ("`studio/vocabulary/production_engineering.tsv`", "`vocabulary/production_engineering.tsv`"),
        ("`studio/vocabulary/symptom_patterns.json`", "`vocabulary/symptom_patterns.json`"),
        ("`references/vocab_index.json`", "`mm-terminology/references/vocab_index.json`"),
        ("mutate `studio/game_knowledge.tsv`.", "hand-edit generated `mm-terminology/references/vocab_index.json`."),
        (
            "`python scripts/studio_orchestrator.py translate --prompt \"<prompt>\" --audience non_coder --format markdown` or `python .agents/skills/mm-terminology/scripts/lookup_term.py --symptom \"<phrase>\"`",
            "`python -B mm-terminology/scripts/lookup_term.py --symptom \"<phrase>\"` or the `UserPromptSubmit` hook `python -B scripts/vocab_hook.py` (configured via `claude_settings_hook_snippet.json`)",
        ),
        ("`references/group-", "`mm-terminology/references/group-"),
        ("python .agents/skills/mm-terminology/scripts/lookup_term.py", "python -B mm-terminology/scripts/lookup_term.py"),
        (
            "python scripts/studio_orchestrator.py translate --prompt \"enemies all attack at once\" --audience non_coder --format markdown",
            "python -B mm-terminology/scripts/lookup_term.py --symptom \"enemies all attack at once\" --format json",
        ),
        (
            "- **External Ground-Truth Oracles**: `python scripts/sync_terminology.py --check` (zero drift between TSV packs, 13 reference files, and `vocab_index.json`), `python -m unittest scripts/test_game_knowledge.py scripts/test_player_language.py scripts/test_vocab_translator.py -v`, `python scripts/check_repository.py`, and `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`.",
            "- **External Ground-Truth Oracles**: `python -B mm-terminology/scripts/lookup_term.py --symptom \"My fast bullets pass through thin walls\" --format json` (verifies precompiled `mm-terminology/references/vocab_index.json` resolves bundle-relative `mm-terminology/references/group-*.md` paths) and `python -B scripts/vocab_hook.py` (reads JSON `{\"prompt\": \"...\"}` on stdin and emits bundle-relative pack paths).",
        ),
        (
            "- Independent review by `qa_lead` and `policy_analyst` (preserving MIT `LICENSE`, `NOTICE.md`, and `THIRD_PARTY_NOTICES.md`).",
            "- Preserve MIT attribution files `mm-terminology/LICENSE` and `mm-terminology/NOTICE.md`.",
        ),
    )
    return _apply_rewrites(raw, rewrites, "mm-terminology/SKILL.md")


def _derive_bundle_rule_md(root: Path) -> str:
    rule_path = root / ".agents/rules/non-coder-translation.md"
    raw = rule_path.read_text(encoding="utf-8")
    rewrites: tuple[tuple[str, str], ...] = (
        (
            "run `python scripts/studio_orchestrator.py route` (or `translate`) so everyday symptoms automatically resolve across all 13 terminology packs (`studio/game_knowledge.tsv` + `studio/vocabulary/*`)",
            "run `python -B mm-terminology/scripts/lookup_term.py --symptom \"<prompt>\"` (or wire `python -B scripts/vocab_hook.py` via `claude_settings_hook_snippet.json`) so everyday symptoms automatically resolve across all 13 terminology packs (`vocabulary/*` + `mm-terminology/references/vocab_index.json`)",
        ),
        ("`.agents/skills/mm-terminology/references/group-*.md`", "`mm-terminology/references/group-*.md`"),
        (" per `.agents/skills/voice-director/references/casting-dashboard-v4-and-review-hub.md`", ""),
    )
    return _apply_rewrites(raw, rewrites, "non-coder-translation.md")


def validate_bundle_doc_paths(target: Path) -> list[str]:
    checked: list[str] = []
    missing: list[str] = []
    for rel in ("mm-terminology/SKILL.md", "non-coder-translation.md"):
        doc = target / rel
        if not doc.is_file():
            missing.append(rel)
            continue
        text = doc.read_text(encoding="utf-8")
        spans = BACKTICK_RE.findall(text) + FENCE_RE.findall(text)
        for span in spans:
            if "://" in span or span.startswith("/"):
                continue
            for ref in BUNDLE_PATH_RE.findall(span):
                if ref in NON_PATH_SLASH_TOKENS:
                    continue
                checked.append(f"{rel}:{ref}")
                if "*" in ref:
                    if not list(target.glob(ref)):
                        missing.append(f"{rel}:{ref}")
                elif not (target / ref).is_file():
                    missing.append(f"{rel}:{ref}")
    if missing:
        raise ValueError("Missing bundle doc path(s): " + ", ".join(sorted(set(missing))))
    return sorted(set(checked))


def _compact(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _row_spans(source: bytes, key: str, records: list[dict[str, Any]]) -> list[tuple[int, int]]:
    cursor = source.index(f'\n  "{key}": ['.encode())
    spans = []
    for row in records:
        raw = _compact(row).encode()
        start = source.index(raw, cursor)
        cursor = start + len(raw)
        spans.append((start, cursor))
    if spans and json.loads(b"[" + source[spans[0][0]:cursor] + b"]") != records:
        raise ValueError(f"Vocabulary row offset drift in {key}")
    return spans


def _hook_json(index: dict[str, Any], source: bytes) -> str:
    rows = vm._entry_rows(index["entries"])
    lookup = vm._build_lookup(rows)
    by_form: dict[str, list[tuple[int, int]]] = {}
    for pos, (_, _, signals) in enumerate(rows):
        for offset, signal in enumerate(signals):
            for form in dict.fromkeys(vm._head_forms(signal)):
                if form is not None:
                    by_form.setdefault(form, []).append((pos, offset))
    by_lemma: dict[str, list[int]] = {}
    for pos, rule in enumerate(index["context_rules"]):
        groups = [(tok,) for tok in rule.get("all_of") or ()]
        if rule.get("any_of"):
            groups.append(rule["any_of"])
        groups.extend(rule.get("any_of_groups") or ())
        required = min(groups, key=len, default=())
        for word in sorted(vm._expand_lemmas(required, index["irregular_lemmas"]) or {""}):
            by_lemma.setdefault(word, []).append(pos)
    data = {
        "blocks": {key: _row_spans(source, key, index[key]) for key in ("entries", "context_rules")},
        "lookup": {
            "by_term": dict(lookup.by_term), "by_norm": dict(lookup.by_norm), "by_ext": dict(lookup.by_ext),
            "names": lookup.names, "phrases": dict(lookup.phrases), "by_prefix": {}, "by_form": by_form,
            "ext_heads": dict(lookup.ext_heads),
        },
        "by_lemma": by_lemma,
        "guards": {key: vr.compile_guard_prefilters(index[key])
                   for key in ("negative_non_game_patterns", "narrative_prose_patterns")},
    }
    body = _compact(data)[1:] + "\n"
    return vocab_hook._table_header(source, body.encode()).decode() + "\n" + body


def sync_all(root: Path, *, check_only: bool = False) -> dict[str, Any]:
    by_group, _ = vt.collect_unified_entries(root)
    refs_dir = root / ".agents/skills/mm-terminology/references"
    expected_files: dict[Path, str] = {}
    for gcode, (fname, title) in GROUP_TITLES.items():
        expected_files[refs_dir / fname] = _render_group_markdown(title, by_group.get(gcode, []))

    index_doc = vt.build_vocab_index(root)
    fields = (f"  {json.dumps(key)}: {_compact(value)}" for key, value in index_doc.items())
    index_json = "{\n" + ",\n".join(fields) + "\n}\n"
    expected_files[root / "studio/vocabulary/vocab_index.json"] = index_json
    expected_files[refs_dir / "vocab_index.json"] = index_json
    expected_files[refs_dir / "vocab_hook.json"] = _hook_json(index_doc, index_json.encode("utf-8"))

    drifted: list[str] = []
    written: list[str] = []
    for path, content in expected_files.items():
        rel = path.relative_to(root).as_posix()
        current = path.read_bytes().replace(b"\r\n", b"\n") if path.is_file() else None
        if current != content.encode("utf-8"):
            drifted.append(rel)
            if not check_only:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8", newline="\n")
                written.append(rel)

    doc_drift_errors: dict[str, str] = {}
    if not (counts := index_doc["counts"]):
        counts = {}
    for rel, check_fn in (
        (".agents/skills/mm-terminology/SKILL.md", lambda: _derive_bundle_skill_md(root, counts)),
        (".agents/rules/non-coder-translation.md", lambda: _derive_bundle_rule_md(root)),
    ):
        if (root / rel).is_file():
            try:
                check_fn()
            except ValueError as exc:
                drifted.append(rel)
                doc_drift_errors[rel] = str(exc)

    remaining_drift = [d for d in drifted if d not in written]
    return {
        "schema_version": "1.1.0", "check_only": check_only,
        "in_sync": len(drifted) == 0 if check_only else len(remaining_drift) == 0,
        "drifted_files": drifted, "written_files": written,
        "doc_drift_errors": doc_drift_errors, "counts": index_doc["counts"],
    }


def _bundle_pairs(root: Path, target: Path) -> list[tuple[Path, Path]]:
    pairs = [
        (root / "studio/vocabulary", target / "vocabulary"),
        (root / ".agents/skills/mm-terminology", target / "mm-terminology"),
        (root / "scripts/vocab_guards.py", target / "scripts/vocab_guards.py"),
        (root / "scripts/vocab_retrieval.py", target / "scripts/vocab_retrieval.py"),
        (root / "scripts/vocab_matcher.py", target / "scripts/vocab_matcher.py"),
        (root / "scripts/vocab_hook.py", target / "scripts/vocab_hook.py"),
    ]
    sources = [src.resolve() for src, _ in pairs] + [(root / ".agents/rules/non-coder-translation.md").resolve()]
    outputs = [dst for _, dst in pairs] + [target / "non-coder-translation.md", target / "claude_settings_hook_snippet.json"]
    for output in outputs:
        resolved = output.resolve()
        if not resolved.is_relative_to(target):
            raise ValueError(f"Bundle output escapes its target or overlaps another tree: {output}")
        for source in sources:
            if (resolved.is_relative_to(source) or source.is_relative_to(resolved)
                    or (source.exists() and resolved.exists() and source.samefile(resolved))):
                raise ValueError(f"Bundle output overlaps source: {output}")
    return pairs


def export_bundle(root: Path, target_dir: Path) -> dict[str, Any]:
    target = target_dir.resolve()
    pairs = _bundle_pairs(root, target)
    target.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    for src, dst in pairs:
        if not src.exists():
            continue
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst, ignore=ignore)
            copied.extend(p.relative_to(target).as_posix() for p in sorted(dst.rglob("*")) if p.is_file())
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied.append(dst.relative_to(target).as_posix())

    counts = _require_counts(vt.build_vocab_index(root)["counts"])
    skill_md = target / "mm-terminology/SKILL.md"
    skill_md.write_text(_derive_bundle_skill_md(root, counts), encoding="utf-8", newline="\n")
    rule_md = target / "non-coder-translation.md"
    rule_md.write_text(_derive_bundle_rule_md(root), encoding="utf-8", newline="\n")
    copied.append(rule_md.relative_to(target).as_posix())

    snippet = {
        "hooks": {
            "UserPromptSubmit": [
                {"hooks": [{"type": "command", "command": "python -B scripts/vocab_hook.py", "timeout": 5}]}
            ]
        }
    }
    patch_file = target / "claude_settings_hook_snippet.json"
    patch_file.write_text(json.dumps(snippet, indent=2) + "\n", encoding="utf-8", newline="\n")
    copied.append(patch_file.relative_to(target).as_posix())
    validate_bundle_doc_paths(target)
    return {
        "schema_version": "1.1.0", "target": str(target),
        "files_exported": len(set(copied)), "files": sorted(set(copied)),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sync_terminology.py",
        description="Deterministically sync studio vocabulary packs into mm-terminology references and precompiled vocab_index.json.",
    )
    parser.add_argument("--project-root", type=Path, default=REPO_ROOT, help="Repository root directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Exit non-zero if any generated reference pack or index has drifted")
    mode.add_argument("--export-bundle", type=Path, default=None, help="Export a self-contained drop-in terminology bundle to target directory")
    parser.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    root = args.project_root.resolve()
    if args.export_bundle is not None:
        _bundle_pairs(root, args.export_bundle.resolve())
        sync_all(root, check_only=False)
        res = export_bundle(root, args.export_bundle)
        print(json.dumps(res, indent=2))
        return 0
    res = sync_all(root, check_only=bool(args.check))
    if args.format == "markdown":
        status = "IN_SYNC" if res["in_sync"] else "DRIFTED"
        print(f"# Terminology Sync ({status})\n\n- Total unified concepts: `{res['counts']['total_unified']}`")
        for f in res["drifted_files"]:
            print(f"- Drifted: `{f}`")
    else:
        print(json.dumps(res, indent=2))
    return 0 if res["in_sync"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
