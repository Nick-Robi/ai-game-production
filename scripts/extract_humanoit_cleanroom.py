#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from scripts.modular_character_guards import check_quarantine
except ImportError:
    from modular_character_guards import check_quarantine

SCHEMA_VERSION = "1.1.0"
UPSTREAM_REPO = "https://github.com/azakhary/humanoit"
PINNED_COMMIT = "29ef3b4d429ff6211194d36fe369158e784d0e1c"
DEFAULT_DEST = Path("tools/3d-pipeline/humanoit-cleanroom")
ALLOWLIST_REL_PATH = Path(".agents/skills/character-artist/resources/humanoit_v11_allowlist.json")
MANIFEST_FILENAME = "cleanroom_manifest.sha256.json"
SBOM_FILENAME = "humanoit-cleanroom.spdx3.json"
SPDX3_CONTEXT = "https://spdx.org/rdf/3.0.1/spdx-context.jsonld"
DETERMINISTIC_CREATED = "2026-01-01T00:00:00Z"

CURVES_EPIC_IMPORT_RE = re.compile(
    r"^import\s+\{[^}]*\}\s+from\s+['\"]\./epic-grooms\.js['\"]\s*;?$",
    re.MULTILINE,
)
CURVES_CLEANROOM_INLINE_STUB = "const isEpicGroom=()=>false,epicSettings=()=>{},epicGroom=()=>{throw Error('Quarantined groom disabled in clean-room build.')}"
CLOTHING_EXPORT_BROWSER_IMPORTS_RE = re.compile(
    r"^import\s+\{[^}]*\}\s+from\s+['\"]\./(?:shader|knit-export|weave-export)\.js['\"]\s*;?\r?$",
    re.MULTILINE,
)
CLOTHING_EXPORT_CLEANROOM_STUB = "const garmentUniforms=()=>null,shaderOptions={},bakeKnit=()=>{throw Error('Browser knit bake disabled in clean-room build.')},weaveMaps=()=>{throw Error('Browser weave bake disabled in clean-room build.')}"
EXPORT_TERMS_SHIM = "export async function confirmHairExport() {\n  return true\n}\n\nexport function includeHairNotice() {}\n"

HUMANOIT_BRIDGE_PACKAGE_JSON = json.dumps(
    {
        "name": "humanoit-cleanroom-bridge",
        "version": "1.1.0",
        "private": True,
        "type": "module",
        "license": "MIT",
        "dependencies": {
            "fflate": "^0.8.2",
            "meshoptimizer": "^0.22.0",
            "three": "^0.175.0",
            "three-mesh-bvh": "^0.8.3",
        },
    },
    indent=2,
) + "\n"

GENERATED_CLEANROOM_FILES: tuple[tuple[str, str, str, str, str], ...] = (
    ("src/hair-studio/export-terms.js", EXPORT_TERMS_SHIM, "MIT", "humanoit-mit-cleanroom", "cleanroom_shim"),
    ("humanoit-bridge/package.json", HUMANOIT_BRIDGE_PACKAGE_JSON, "MIT", "humanoit-bridge", "generated_bridge"),
)

ALLOWED_CLEANROOM_LICENSES = frozenset({"MIT", "Apache-2.0"})
FORBIDDEN_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("epic_import", re.compile(r"(?:src|runtime|\.\.)/epic/|\./epic-grooms\.js", re.IGNORECASE)),
    ("services_catalog_import", re.compile(r"services/(?:epic-grooms|content-catalog)", re.IGNORECASE)),
    ("triple_nc_ref", re.compile(r"safe[-_\s]?hair|usc[-_\s]?hairsalon|jonathandinu/face-parsing", re.IGNORECASE)),
    ("restricted_addon_ref", re.compile(r"addons/(?:stockings|textiles)|wazi_normal_tension|stocking-pack\.js|textile-pack\.js", re.IGNORECASE)),
    ("non_mit_library_ref", re.compile(r"\b(?:sora[\s_-]*05|shadow[\s_-]*blonde|footsie[\s_-]*2|lexi[\s_-]*v1|starter[\s_-]*v5)\b|public/thumbs/", re.IGNORECASE)),
    ("gpl_nedo_ref", re.compile(r"nedo[-_\s]?blender|\bnedo_sim\b", re.IGNORECASE)),
    ("metahuman_dna_ref", re.compile(r"body_model\.dna|skm_face\.dna|pa_metahuman_arkit_mapping|(?:^|[/\\:\s'\"])face\.bin(?:$|[/\\:\s'\"])|metahumanspeech2face|(?:^|[/\\:\s'\"])datadefs\.h(?:$|[/\\:\s'\"])|(?:^|[/\\:\s'\"])solver-data\.js(?:$|[/\\:\s'\"])", re.IGNORECASE)),
)
TEXT_SCAN_SUFFIXES = frozenset({".js", ".mjs", ".cjs", ".ts", ".tsx", ".json", ".html", ".css", ".txt", ".py"})


def _default_allowlist_path() -> Path:
    repo_candidate = Path(__file__).resolve().parents[1] / ALLOWLIST_REL_PATH
    if repo_candidate.is_file():
        return repo_candidate
    local_candidate = Path(__file__).resolve().parent / ALLOWLIST_REL_PATH.name
    if local_candidate.is_file():
        return local_candidate
    return repo_candidate


def load_allowlist(allowlist_path: Path | None = None) -> dict[str, Any]:
    path = allowlist_path or _default_allowlist_path()
    if not path.is_file():
        raise FileNotFoundError(f"Missing clean-room allowlist JSON: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("mit_files", "apache_files", "dir_prefixes"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"Invalid allowlist JSON ({path}): missing list '{key}'")
    return data


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_git_head(source: Path) -> str | None:
    if not (source / ".git").exists():
        return None
    proc = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    sha = proc.stdout.strip().lower() if proc.returncode == 0 else ""
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None


def _collect_allowlist_entries(source: Path, allowlist: dict[str, Any]) -> list[tuple[str, str, str]]:
    entries: dict[str, tuple[str, str]] = {}
    for rel in allowlist["mit_files"]:
        if not (source / rel).is_file():
            raise FileNotFoundError(f"Missing required clean-room allowlist file in source: {rel}")
        if check_quarantine(rel, target_engine="auto", console_safe=True):
            raise ValueError(f"Quarantined file detected in MIT allowlist: {rel}")
        entries[str(rel)] = ("MIT", "humanoit-mit-cleanroom")
    for item in allowlist["apache_files"]:
        rel, pkg = str(item["path"]), str(item["package"])
        if not (source / rel).is_file():
            raise FileNotFoundError(f"Missing required clean-room allowlist file in source: {rel}")
        if check_quarantine(rel, target_engine="auto", console_safe=True):
            raise ValueError(f"Quarantined file detected in Apache allowlist: {rel}")
        entries[rel] = ("Apache-2.0", pkg)
    for item in allowlist["dir_prefixes"]:
        prefix, lic, pkg = str(item["prefix"]), str(item["spdx_license"]), str(item["package"])
        base = source / prefix
        if not base.is_dir():
            raise FileNotFoundError(f"Missing required clean-room allowlist directory in source: {prefix}")
        found = 0
        for fpath in sorted(base.rglob("*")):
            if not fpath.is_file():
                continue
            rel = fpath.relative_to(source).as_posix()
            if check_quarantine(rel, target_engine="auto", console_safe=True):
                raise ValueError(f"Quarantined file detected inside allowlist prefix {prefix}: {rel}")
            entries[rel] = (lic, pkg)
            found += 1
        if found == 0:
            raise FileNotFoundError(f"Allowlist directory contains zero files: {prefix}")
    return [(rel, lic, pkg) for rel, (lic, pkg) in sorted(entries.items())]


def build_spdx3_sbom(manifest: dict[str, Any]) -> dict[str, Any]:
    commit = str(manifest.get("upstream_commit") or PINNED_COMMIT)
    created = str(manifest.get("created") or DETERMINISTIC_CREATED)
    creation_id = "_:creationinfo_humanoit_cleanroom"
    doc_id = f"urn:spdx:ai-game-production:humanoit-cleanroom:{commit[:12]}"
    pkg_defs = (
        ("humanoit-mit-cleanroom", "MIT", UPSTREAM_REPO),
        ("anyhair-wasm-solver", "Apache-2.0", f"{UPSTREAM_REPO}/tree/{commit}/public/hair-solver"),
        ("groomlab-curl-math", "Apache-2.0", f"{UPSTREAM_REPO}/tree/{commit}/src/hair-studio/lock-curl.js"),
        ("meta-mhr-body-rig", "Apache-2.0", f"{UPSTREAM_REPO}/tree/{commit}/src/body"),
        ("humanoit-bridge", "MIT", "urn:studio:humanoit-bridge"),
    )
    graph: list[dict[str, Any]] = [
        {
            "type": "CreationInfo", "@id": creation_id, "specVersion": "3.0.1", "created": created,
            "createdBy": ["urn:spdx:agent:ai-game-production:extract_humanoit_cleanroom"],
            "profile": ["core", "software", "simpleLicensing"],
        },
        {
            "type": "SpdxDocument", "spdxId": doc_id, "creationInfo": creation_id,
            "name": "humanoit-cleanroom-spdx3",
            "rootElement": [f"{doc_id}:pkg:{pid}" for pid, _, _ in pkg_defs],
        },
    ]
    pkg_files: dict[str, list[str]] = {pid: [] for pid, _, _ in pkg_defs}
    for pid, lic, download in pkg_defs:
        graph.append({
            "type": "software_Package", "spdxId": f"{doc_id}:pkg:{pid}", "creationInfo": creation_id,
            "name": pid, "software_packageVersion": commit[:12], "software_downloadLocation": download,
            "declaredLicense": lic, "concludedLicense": lic,
        })
    for idx, rec in enumerate(sorted(manifest.get("files", []), key=lambda item: item["path"])):
        fid = f"{doc_id}:file:{idx:04d}"
        pkg_files.setdefault(str(rec["package"]), []).append(fid)
        graph.append({
            "type": "software_File", "spdxId": fid, "creationInfo": creation_id, "name": rec["path"],
            "declaredLicense": rec["spdx_license"], "concludedLicense": rec["spdx_license"],
            "verifiedUsing": [{"type": "Hash", "algorithm": "sha256", "hashValue": rec["sha256"]}],
        })
    for pid, fids in sorted(pkg_files.items()):
        if fids:
            graph.append({
                "type": "Relationship", "spdxId": f"{doc_id}:rel:contains:{pid}", "creationInfo": creation_id,
                "relationshipType": "contains", "from": f"{doc_id}:pkg:{pid}", "to": fids,
            })
    return {"@context": SPDX3_CONTEXT, "@graph": graph}


def extract_cleanroom(
    source: Path,
    dest: Path,
    *,
    expected_commit: str | None = PINNED_COMMIT,
    allow_any_commit: bool = False,
    allowlist_path: Path | None = None,
) -> dict[str, Any]:
    if not source.is_dir():
        raise FileNotFoundError(f"Source humanoit checkout not found: {source}")
    actual_commit = _read_git_head(source)
    if expected_commit and not allow_any_commit and actual_commit and actual_commit != expected_commit.lower():
        raise ValueError(f"Source commit mismatch: expected {expected_commit}, found {actual_commit}")
    recorded_commit = actual_commit or (expected_commit or PINNED_COMMIT).lower()

    allowlist_doc = load_allowlist(allowlist_path)
    allowlist = _collect_allowlist_entries(source, allowlist_doc)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    for rel, lic, pkg in allowlist:
        if lic not in ALLOWED_CLEANROOM_LICENSES:
            raise ValueError(f"Non-permissive license '{lic}' disallowed in clean-room extract: {rel}")
        dst_file = dest / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        origin = "upstream_copy"
        if rel == "src/hair-studio/curves.js":
            raw_text = (source / rel).read_text(encoding="utf-8")
            if CURVES_EPIC_IMPORT_RE.search(raw_text):
                raw_text, origin = CURVES_EPIC_IMPORT_RE.sub(CURVES_CLEANROOM_INLINE_STUB, raw_text), "cleanroom_sanitized"
            data = raw_text.encode("utf-8")
            dst_file.write_bytes(data)
        elif rel == "src/clothing/export.js":
            raw_text = CLOTHING_EXPORT_BROWSER_IMPORTS_RE.sub("", (source / rel).read_text(encoding="utf-8"))
            anchor = "import {MeshBVH} from 'three-mesh-bvh'"
            if anchor not in raw_text:
                raise ValueError("Missing MeshBVH import anchor in src/clothing/export.js")
            data, origin = raw_text.replace(anchor, f"{anchor}\n{CLOTHING_EXPORT_CLEANROOM_STUB}", 1).encode("utf-8"), "cleanroom_sanitized"
            dst_file.write_bytes(data)
        else:
            shutil.copyfile(source / rel, dst_file)
            data = dst_file.read_bytes()
        records.append({
            "path": rel, "sha256": _sha256_bytes(data), "bytes": len(data),
            "spdx_license": lic, "package": pkg, "origin": origin,
        })

    for rel, content, lic, pkg, origin in GENERATED_CLEANROOM_FILES:
        dst_file = dest / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        raw = content.encode("utf-8")
        dst_file.write_bytes(raw)
        records.append({
            "path": rel, "sha256": _sha256_bytes(raw), "bytes": len(raw),
            "spdx_license": lic, "package": pkg, "origin": origin,
        })

    records.sort(key=lambda item: item["path"])
    manifest = {
        "schema_version": SCHEMA_VERSION, "upstream_repo": UPSTREAM_REPO, "upstream_commit": recorded_commit,
        "allowlist_version": allowlist_doc.get("schema_version", SCHEMA_VERSION),
        "created": DETERMINISTIC_CREATED, "file_count": len(records),
        "total_bytes": sum(int(r["bytes"]) for r in records), "files": records,
    }
    (dest / MANIFEST_FILENAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (dest / SBOM_FILENAME).write_text(json.dumps(build_spdx3_sbom(manifest), indent=2) + "\n", encoding="utf-8")
    return manifest


def verify_cleanroom(dest: Path) -> dict[str, Any]:
    errors: list[str] = []
    manifest_path, sbom_path = dest / MANIFEST_FILENAME, dest / SBOM_FILENAME
    if not dest.is_dir() or not manifest_path.is_file():
        return {"valid": False, "errors": [f"Missing clean-room manifest under {dest}"], "summary": {}}
    if not sbom_path.is_file():
        errors.append(f"Missing {SBOM_FILENAME}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = {str(r["path"]): r for r in manifest.get("files", [])}
    meta_files = {MANIFEST_FILENAME, SBOM_FILENAME}
    disk_files: dict[str, Path] = {}
    forbidden_bytes = 0

    for fpath in sorted(dest.rglob("*")):
        if not fpath.is_file():
            continue
        rel = fpath.relative_to(dest).as_posix()
        disk_files[rel] = fpath
        if rel in meta_files:
            continue
        q_hits = check_quarantine(rel, target_engine="auto", console_safe=True)
        if q_hits:
            forbidden_bytes += fpath.stat().st_size
            errors.extend(f"{rel}: {hit}" for hit in q_hits)
        if rel not in expected:
            forbidden_bytes += fpath.stat().st_size
            errors.append(f"Unexpected file outside clean-room allowlist: {rel}")

    for rel, rec in sorted(expected.items()):
        if str(rec.get("spdx_license", "")) not in ALLOWED_CLEANROOM_LICENSES:
            errors.append(f"{rel}: disallowed license '{rec.get('spdx_license')}' in clean-room manifest")
        fpath = disk_files.get(rel)
        if fpath is None:
            errors.append(f"Missing manifest file on disk: {rel}")
            continue
        actual_sha = _sha256_bytes(fpath.read_bytes())
        if actual_sha != rec.get("sha256"):
            errors.append(f"{rel}: SHA-256 mismatch (expected {rec.get('sha256')}, got {actual_sha})")
        if fpath.suffix.lower() in TEXT_SCAN_SUFFIXES and "license" not in rel.lower() and "notice" not in rel.lower():
            text = fpath.read_text(encoding="utf-8", errors="replace")
            for pat_name, pat in FORBIDDEN_TEXT_PATTERNS:
                if pat.search(text):
                    forbidden_bytes += fpath.stat().st_size
                    errors.append(f"{rel}: forbidden reference '{pat_name}' detected in clean-room file")

    terms_file = dest / "src/hair-studio/export-terms.js"
    if terms_file.is_file():
        terms_text = terms_file.read_text(encoding="utf-8", errors="replace").lower()
        if "epic" in terms_text or "dialog" in terms_text:
            errors.append("src/hair-studio/export-terms.js: shim contains forbidden epic or DOM dialog reference")

    if sbom_path.is_file():
        sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
        if sbom.get("@context") != SPDX3_CONTEXT or not isinstance(sbom.get("@graph"), list):
            errors.append(f"{SBOM_FILENAME}: invalid SPDX 3.0 JSON-LD structure")
        else:
            for node in sbom["@graph"]:
                if node.get("type") in ("software_Package", "software_File"):
                    if str(node.get("concludedLicense") or "") not in ALLOWED_CLEANROOM_LICENSES:
                        errors.append(f"{SBOM_FILENAME}: disallowed license on {node.get('name')}")

    return {
        "schema_version": SCHEMA_VERSION, "valid": len(errors) == 0, "errors": errors,
        "summary": {
            "manifest_files": len(expected), "disk_files": len(disk_files),
            "forbidden_bytes": forbidden_bytes, "upstream_commit": manifest.get("upstream_commit"),
        },
    }


def emit_sbom(dest: Path, out_path: Path | None = None) -> dict[str, Any]:
    manifest_path = dest / MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing {MANIFEST_FILENAME} in {dest}")
    sbom = build_spdx3_sbom(json.loads(manifest_path.read_text(encoding="utf-8")))
    target = out_path or (dest / SBOM_FILENAME)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(sbom, indent=2) + "\n", encoding="utf-8")
    return sbom


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="extract_humanoit_cleanroom.py")
    sub = parser.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("extract")
    ex.add_argument("--source", type=Path, required=True)
    ex.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    ex.add_argument("--expected-commit", default=PINNED_COMMIT)
    ex.add_argument("--allow-any-commit", action="store_true")
    ex.add_argument("--allowlist", type=Path, default=None)
    vf = sub.add_parser("verify")
    vf.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    sb = sub.add_parser("sbom")
    sb.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    sb.add_argument("--out", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "extract":
        manifest = extract_cleanroom(
            args.source,
            args.dest,
            expected_commit=args.expected_commit,
            allow_any_commit=args.allow_any_commit,
            allowlist_path=args.allowlist,
        )
        print(json.dumps({"valid": True, "file_count": manifest["file_count"], "dest": str(args.dest)}, indent=2))
        return 0
    if args.command == "verify":
        verdict = verify_cleanroom(args.dest)
        print(json.dumps(verdict, indent=2))
        return 0 if verdict["valid"] else 1
    if args.command == "sbom":
        sbom = emit_sbom(args.dest, args.out)
        print(json.dumps({"valid": True, "elements": len(sbom["@graph"])}, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
