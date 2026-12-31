#!/usr/bin/env python3
from __future__ import annotations

import argparse
from contextvars import ContextVar
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from scripts.modular_character_guards import check_quarantine
    from scripts.humanoit_cleanroom_paths import _check_path, _files, _move_tree, _within
except ImportError:
    from modular_character_guards import check_quarantine
    from humanoit_cleanroom_paths import _check_path, _files, _move_tree, _within

SCHEMA_VERSION = "1.1.0"
UPSTREAM_REPO = "https://github.com/azakhary/humanoit"
PINNED_COMMIT = "29ef3b4d429ff6211194d36fe369158e784d0e1c"
DEFAULT_DEST = Path("tools/3d-pipeline/humanoit-cleanroom")
ALLOWLIST_REL_PATH = Path(".agents/skills/character-artist/resources/humanoit_v11_allowlist.json")
MANIFEST_FILENAME = "cleanroom_manifest.sha256.json"
SBOM_FILENAME = "humanoit-cleanroom.spdx3.json"
SBOM_OUTPUTS = (SBOM_FILENAME, "spdx3.sbom.json")
SPDX3_CONTEXT = "https://spdx.org/rdf/3.0.1/spdx-context.jsonld"
DETERMINISTIC_CREATED = "2026-01-01T00:00:00Z"
_ARCHIVE_APPROVAL: ContextVar[tuple[Path, str, Path] | None] = ContextVar("archive_approval", default=None)

CURVES_EPIC_IMPORT_RE = re.compile(r"^import\s+\{[^}]*\}\s+from\s+['\"]\./epic-grooms\.js['\"]\s*;?$", re.MULTILINE)
CURVES_CLEANROOM_INLINE_STUB = "const isEpicGroom=()=>false,epicSettings=()=>{},epicGroom=()=>{throw Error('Quarantined groom disabled in clean-room build.')}"
CLOTHING_EXPORT_BROWSER_IMPORTS_RE = re.compile(r"^import\s+\{[^}]*\}\s+from\s+['\"]\./(?:shader|knit-export|weave-export)\.js['\"]\s*;?\r?$", re.MULTILINE)
CLOTHING_EXPORT_CLEANROOM_STUB = "const garmentUniforms=()=>null,shaderOptions={},bakeKnit=()=>{throw Error('Browser knit bake disabled in clean-room build.')},weaveMaps=()=>{throw Error('Browser weave bake disabled in clean-room build.')}"
EXPORT_TERMS_SHIM = "export async function confirmHairExport() {\n  return true\n}\n\nexport function includeHairNotice() {}\n"
HUMANOIT_BRIDGE_PACKAGE_JSON = json.dumps({
    "name": "humanoit-cleanroom-bridge", "version": "1.1.0", "private": True, "type": "module", "license": "MIT",
    "dependencies": {"fflate": "^0.8.2", "meshoptimizer": "^0.22.0", "three": "^0.175.0", "three-mesh-bvh": "^0.8.3"},
}, indent=2) + "\n"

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
    local = Path(__file__).resolve().parent / ALLOWLIST_REL_PATH.name
    return local if not repo_candidate.is_file() and local.is_file() else repo_candidate

def _read_json(path: Path) -> dict[str, Any]:
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError(f"Duplicate key in {path}")
        return result
    result = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(result, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return result

def load_allowlist(allowlist_path: Path | None = None, *, dest: Path | None = None) -> dict[str, Any]:
    path = allowlist_path or _default_allowlist_path()
    if PureWindowsPath(path).drive.startswith("\\\\"):
        raise ValueError("A trusted local allowlist is required")
    path = path.resolve()
    if PureWindowsPath(path).drive.startswith("\\\\") or (dest is not None and _within(path, dest.resolve())):
        raise ValueError("The trusted local allowlist must be outside the clean-room output")
    if not path.is_file():
        raise FileNotFoundError(f"Missing clean-room allowlist JSON: {path}")
    data = _read_json(path)
    for key in ("mit_files", "apache_files", "dir_prefixes"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"Invalid allowlist JSON: missing list '{key}'")
    return data

def _read_git_head(source: Path) -> str | None:
    if not (source / ".git").exists() or not shutil.which("git"):
        return None
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    proc = subprocess.run(["git", "-C", str(source), "--git-dir=.git", "rev-parse", "--verify", "HEAD^{commit}"],
                          capture_output=True, text=True, check=False, env=dict(env, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""))
    sha = proc.stdout.strip().lower() if proc.returncode == 0 else ""
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None

def _collect_allowlist_entries(source: Path, allowlist: dict[str, Any]) -> list[tuple[str, str, str]]:
    entries = [(rel, "MIT", "humanoit-mit-cleanroom") for rel in allowlist["mit_files"]]
    entries.extend((item["path"], "Apache-2.0", item["package"]) for item in allowlist["apache_files"])
    for item in allowlist["dir_prefixes"]:
        base = _check_path(source, item["prefix"])
        files = list(_files(base))
        if not files:
            raise FileNotFoundError(f"Allowlist directory contains zero files: {base}")
        entries.extend((p.relative_to(source).as_posix(), item["spdx_license"], item["package"]) for p in files)
    if not entries:
        raise ValueError("Empty clean-room allowlist")
    reserved = {MANIFEST_FILENAME, *SBOM_OUTPUTS, *(row[0] for row in GENERATED_CLEANROOM_FILES)}
    for rel, lic, package in entries:
        path = _check_path(source, rel)
        if rel.casefold() in reserved or not isinstance(package, str) or not package.strip():
            raise ValueError(f"Duplicate, reserved or invalid clean-room entry: {rel}")
        reserved.add(rel.casefold())
        if lic not in ALLOWED_CLEANROOM_LICENSES:
            raise ValueError(f"Non-permissive license '{lic}' disallowed in clean-room extract: {rel}")
        if check_quarantine(rel, target_engine="auto", console_safe=True):
            raise ValueError(f"Quarantined file detected in allowlist: {rel}")
        if not path.is_file():
            raise FileNotFoundError(f"Missing required clean-room allowlist file in source: {rel}")
    return sorted(entries)

def build_spdx3_sbom(manifest: dict[str, Any]) -> dict[str, Any]:
    commit = str(manifest.get("upstream_commit") or "unverified")
    created = str(manifest.get("created") or DETERMINISTIC_CREATED)
    creation_id = "_:creationinfo_humanoit_cleanroom"
    doc_id = f"urn:spdx:ai-game-production:humanoit-cleanroom:{commit[:12]}"
    tree = f"{UPSTREAM_REPO}/tree/{commit}"
    packages = {
        "humanoit-mit-cleanroom": ("MIT", UPSTREAM_REPO),
        "anyhair-wasm-solver": ("Apache-2.0", f"{tree}/public/hair-solver"),
        "groomlab-curl-math": ("Apache-2.0", f"{tree}/src/hair-studio/lock-curl.js"),
        "meta-mhr-body-rig": ("Apache-2.0", f"{tree}/src/body"),
        "humanoit-bridge": ("MIT", "urn:studio:humanoit-bridge"),
    }
    for rec in manifest.get("files", []):
        pid, lic = rec["package"], rec["spdx_license"]
        if packages.setdefault(pid, (lic, UPSTREAM_REPO))[0] != lic:
            raise ValueError(f"Conflicting SPDX licenses for {pid}")
    graph: list[dict[str, Any]] = [
        {"type": "CreationInfo", "@id": creation_id, "specVersion": "3.0.1", "created": created,
         "createdBy": ["urn:spdx:agent:ai-game-production:extract_humanoit_cleanroom"],
         "profile": ["core", "software", "simpleLicensing"]},
        {"type": "SpdxDocument", "spdxId": doc_id, "creationInfo": creation_id,
         "name": "humanoit-cleanroom-spdx3", "rootElement": [f"{doc_id}:pkg:{pid}" for pid in packages]},
    ]
    pkg_files: dict[str, list[str]] = {pid: [] for pid in packages}
    for pid, (lic, download) in packages.items():
        if commit == "unverified" and download.startswith(tree):
            download = UPSTREAM_REPO
        graph.append({
            "type": "software_Package", "spdxId": f"{doc_id}:pkg:{pid}", "creationInfo": creation_id,
            "name": pid, "software_packageVersion": commit[:12], "software_downloadLocation": download,
            "declaredLicense": lic, "concludedLicense": lic,
        })
    for idx, rec in enumerate(sorted(manifest.get("files", []), key=lambda item: item["path"])):
        fid = f"{doc_id}:file:{idx:04d}"
        pkg_files[rec["package"]].append(fid)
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

def _payload(path: Path, rel: str, extracting: bool) -> tuple[bytes, str]:
    if rel == "src/hair-studio/curves.js":
        text = path.read_text(encoding="utf-8")
        if extracting:
            text = CURVES_EPIC_IMPORT_RE.sub(CURVES_CLEANROOM_INLINE_STUB, text)
        data = text.encode("utf-8") if extracting else path.read_bytes()
        return data, "cleanroom_sanitized" if CURVES_CLEANROOM_INLINE_STUB in text else "upstream_copy"
    if rel == "src/clothing/export.js":
        anchor = "import {MeshBVH} from 'three-mesh-bvh'"
        text = path.read_text(encoding="utf-8")
        if extracting:
            text = CLOTHING_EXPORT_BROWSER_IMPORTS_RE.sub("", text)
        if anchor not in text:
            raise ValueError(f"Missing MeshBVH import anchor in {rel}")
        if extracting:
            text = text.replace(anchor, f"{anchor}\n{CLOTHING_EXPORT_CLEANROOM_STUB}", 1)
        elif CLOTHING_EXPORT_BROWSER_IMPORTS_RE.search(text) or CLOTHING_EXPORT_CLEANROOM_STUB not in text:
            raise ValueError(f"Unsanitized browser export: {rel}")
        return (text.encode("utf-8") if extracting else path.read_bytes()), "cleanroom_sanitized"
    return path.read_bytes(), "upstream_copy"

def _manifest(root, commit, catalog, custom, stage=None):
    records = []
    def record(rel, data, lic, pkg, origin):
        if stage:
            path = stage / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(data)
        records.append({"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                        "spdx_license": lic, "package": pkg, "origin": origin})

    for rel, lic, pkg in _collect_allowlist_entries(root, catalog):
        data, origin = _payload(root / rel, rel, stage is not None)
        record(rel, data, lic, pkg, origin)
    for rel, content, lic, pkg, origin in GENERATED_CLEANROOM_FILES:
        data = content.encode("utf-8")
        if not stage and _check_path(root, rel).read_bytes() != data:
            raise ValueError(f"{rel}: invalid generated shim or bridge")
        record(rel, data, lic, pkg, origin)
    return {"schema_version": SCHEMA_VERSION, "upstream_repo": UPSTREAM_REPO, "upstream_commit": commit,
            "allowlist_version": catalog.get("schema_version", SCHEMA_VERSION), **({"custom_allowlist": catalog} if custom else {}),
            "created": DETERMINISTIC_CREATED, "file_count": len(records), "total_bytes": sum(r["bytes"] for r in records),
            "files": sorted(records, key=lambda r: r["path"])}

def _inspect(dest, errors, summary, *, trusted=None, allowlist_path=None, require_sbom=True):
    if dest.is_symlink() or dest.is_junction() or not dest.is_dir():
        raise ValueError(f"Missing or linked clean-room directory: {dest}")
    disk = {p.relative_to(dest).as_posix(): p for p in _files(dest, managed=True)}
    if MANIFEST_FILENAME not in disk:
        raise ValueError(f"Missing clean-room manifest under {dest}")
    manifest = _read_json(disk[MANIFEST_FILENAME])
    commit = manifest.get("upstream_commit")
    if commit is not None and (not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit)):
        raise ValueError("Invalid upstream commit")
    custom = "custom_allowlist" in manifest
    encoded = json.dumps(manifest, sort_keys=True)
    if trusted is None:
        approval = _ARCHIVE_APPROVAL.get()
        if allowlist_path is None and approval and approval[:2] == (dest.resolve(), encoded):
            allowlist_path = approval[2]
        trusted = load_allowlist(allowlist_path, dest=dest)
    if custom and manifest["custom_allowlist"] != trusted:
        raise ValueError("Destination uses another allowlist. Supply the original trusted external allowlist.")
    expected = _manifest(dest, commit, trusted, custom)
    if encoded != json.dumps(expected, sort_keys=True):
        errors.append("Manifest catalog, file count, byte count, license or SHA-256 mismatch")
    allowed = {row["path"] for row in expected["files"]}
    summary.update(manifest_files=len(allowed), disk_files=len(disk), upstream_commit=commit)
    for rel, path in disk.items():
        if rel in SBOM_OUTPUTS:
            sbom = _read_json(path)
            if not sbom.get("@graph") or sbom != build_spdx3_sbom(expected):
                errors.append(f"{rel}: invalid SPDX 3.0 JSON-LD structure or manifest disagreement")
            continue
        if rel == MANIFEST_FILENAME:
            continue
        hits = check_quarantine(rel, target_engine="auto", console_safe=True)
        if rel not in allowed:
            hits.append(f"Unexpected file outside clean-room allowlist: {rel}")
        if path.suffix.lower() in TEXT_SCAN_SUFFIXES and "license" not in rel.lower() and "notice" not in rel.lower():
            text = path.read_text(encoding="utf-8", errors="replace")
            hits.extend(f"forbidden reference '{name}' detected in clean-room file" for name, pat in FORBIDDEN_TEXT_PATTERNS if pat.search(text))
        if hits:
            summary["forbidden_bytes"] += path.stat().st_size
            errors.extend(f"{rel}: {hit}" for hit in hits)
    if require_sbom and SBOM_FILENAME not in disk:
        errors.append(f"Missing {SBOM_FILENAME}")
    return manifest

def verify_cleanroom(dest: Path, *, allowlist_path: Path | None = None) -> dict[str, Any]:
    errors, summary = [], {"forbidden_bytes": 0}
    try:
        _inspect(dest, errors, summary, allowlist_path=allowlist_path)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        errors.append(f"Invalid clean-room output: {exc}")
    return {"schema_version": SCHEMA_VERSION, "valid": not errors, "errors": errors, "summary": summary}

def _managed(dest: Path, catalog):
    if not dest.exists():
        return None
    if not dest.is_dir() or dest.is_symlink() or dest.is_junction():
        raise ValueError(f"Unsafe destination: {dest}")
    if not any(dest.iterdir()):
        return {}
    errors = []
    previous = _inspect(dest, errors, {"forbidden_bytes": 0}, trusted=catalog)
    if errors:
        raise ValueError(f"Refusing to replace unmanaged destination: {errors}")
    return previous

def _publish(stage: Path, dest: Path, original: os.stat_result | None, previous, manifest, catalog) -> None:
    backup = Path(f"{stage.parent}.previous")
    candidate = stage.lstat()
    try:
        if original is not None:
            _move_tree(dest, backup, original)
            if _managed(backup, catalog) != previous:
                raise ValueError("Destination changed during extraction")
        _move_tree(stage, dest, candidate)
    except BaseException:
        try:
            if not os.path.lexists(stage) and os.path.lexists(dest):
                if not os.path.samestat(dest.lstat(), candidate) or _managed(dest, catalog) != manifest:
                    raise OSError(f"Installed output changed during extraction: {dest}")
                _move_tree(dest, backup.with_suffix(".interrupted"), candidate)
            if original is not None and os.path.lexists(backup):
                _move_tree(backup, dest, original)
        except BaseException as exc:
            recovery = f"previous tree at {backup}" if os.path.lexists(backup) else f"inspect {dest}"
            raise RuntimeError(f"Clean-room rollback incomplete, {recovery}") from exc
        raise

def extract_cleanroom(source: Path, dest: Path, *, expected_commit: str | None = PINNED_COMMIT,
                      allow_any_commit: bool = False, allowlist_path: Path | None = None) -> dict[str, Any]:
    if not source.is_dir():
        raise FileNotFoundError(f"Source humanoit checkout not found: {source}")
    if dest.is_symlink() or dest.is_junction():
        raise ValueError(f"Linked destination: {dest}")
    source, dest = source.resolve(), dest.resolve()
    if (_within(source, dest) or _within(dest, source) or _within(Path.cwd(), dest)
            or any((parent / MANIFEST_FILENAME).exists() for parent in dest.parents)):
        raise ValueError("Source, allowlist and clean-room destination must not overlap")
    actual_commit = _read_git_head(source)
    if expected_commit is not None and not allow_any_commit and actual_commit != expected_commit.lower():
        raise ValueError(f"Source commit mismatch: expected {expected_commit}, found {actual_commit}")
    catalog = load_allowlist(allowlist_path, dest=dest)
    original = dest.lstat() if os.path.lexists(dest) else None
    previous = _managed(dest, catalog)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=f".{dest.name}.stage-") as tmp:
        stage = Path(tmp) / "new"
        manifest = _manifest(source, actual_commit, catalog, allowlist_path is not None, stage)
        (stage / MANIFEST_FILENAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (stage / SBOM_FILENAME).write_text(json.dumps(build_spdx3_sbom(manifest), indent=2) + "\n", encoding="utf-8")
        if _managed(stage, catalog) != manifest:
            raise ValueError("Staged clean-room output changed during extraction")
        _publish(stage, dest, original, previous, manifest, catalog)
    _ARCHIVE_APPROVAL.set((dest, json.dumps(manifest, sort_keys=True), allowlist_path.absolute())
                          if actual_commit is None and allowlist_path is not None else None)
    return manifest

def emit_sbom(dest: Path, out_path: Path | None = None, *, allowlist_path: Path | None = None) -> dict[str, Any]:
    errors = []
    manifest = _inspect(dest, errors, {"forbidden_bytes": 0}, allowlist_path=allowlist_path, require_sbom=False)
    if errors:
        raise ValueError(f"Cannot emit SBOM: {errors}")
    sbom = build_spdx3_sbom(manifest)
    target = out_path or (dest / SBOM_FILENAME)
    output, root = target.resolve(), dest.resolve()
    if _within(output, root) and (output.name not in SBOM_OUTPUTS or not output.parent.samefile(root)):
        raise ValueError(f"Unsafe SBOM path inside clean-room output: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or target.is_junction() or (target.exists() and _read_json(target) != sbom):
        raise ValueError(f"Refusing to overwrite {target}")
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            staged = Path(tmp) / SBOM_FILENAME
            staged.write_text(json.dumps(sbom, indent=2) + "\n", encoding="utf-8")
            target.hardlink_to(staged)
    return sbom

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="extract_humanoit_cleanroom.py")
    sub = parser.add_subparsers(dest="command", required=True)
    ex, verify, sb = (sub.add_parser(name) for name in ("extract", "verify", "sbom"))
    for command in (ex, verify, sb):
        command.add_argument("--dest", type=Path, default=DEFAULT_DEST)
        command.add_argument("--allowlist", type=Path, help="Trusted local catalog outside the output (default: studio catalog)")
    ex.add_argument("--source", type=Path, required=True)
    ex.add_argument("--expected-commit", default=PINNED_COMMIT)
    ex.add_argument("--allow-any-commit", action="store_true")
    sb.add_argument("--out", type=Path, default=None)
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "extract":
        manifest = extract_cleanroom(args.source, args.dest, expected_commit=args.expected_commit, allow_any_commit=args.allow_any_commit, allowlist_path=args.allowlist)
        result = {"valid": True, "file_count": manifest["file_count"], "dest": str(args.dest)}
    elif args.command == "verify":
        result = verify_cleanroom(args.dest, allowlist_path=args.allowlist or _default_allowlist_path())
    else:
        sbom = emit_sbom(args.dest, args.out, allowlist_path=args.allowlist or _default_allowlist_path())
        result = {"valid": True, "elements": len(sbom["@graph"])}
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
