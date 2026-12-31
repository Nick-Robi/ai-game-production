#!/usr/bin/env python3
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import sys
import tempfile
from typing import Any, Callable
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = "1.0.0"
BLOCKED_EXTENSIONS = frozenset({
    ".pkl", ".pickle", ".ckpt", ".pt", ".pth", ".bin",
    ".blend1", ".blend2", ".tmp", ".bak", ".npz", ".npy",
    ".pyc", ".pyo", ".log", ".cache",
})
BLOCKED_DIR_EXACT = frozenset({
    "superseded", "scratch", "_roi", "_tmp", ".rehab-tmp",
    "raw_sweeps", "ab_losers", "rejected",
})
BLOCKED_DIR_PREFIXES = ("superseded", "iter_", "trial_", "tmp_")
MAX_JSON_BYTES = 5 * 1024 * 1024
BULK_4K_PNG_FILE_BYTES = 6 * 1024 * 1024
BULK_4K_PNG_MAX_COUNT = 20
BULK_4K_PNG_MAX_TOTAL_BYTES = 256 * 1024 * 1024
DEFAULT_MAX_STAGING_GIB = 2.0
_STAR_DIR_RE = re.compile(r"^/?(.+?)/\*$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _is_link(path: Path) -> bool:
    is_junction = getattr(path, "is_junction", None)
    return path.is_symlink() or (is_junction is not None and is_junction())


def _is_zip_symlink(member: zipfile.ZipInfo) -> bool:
    mode = (member.external_attr >> 16) & 0o170000
    return mode == stat.S_IFLNK


def zip_relative_path(member: zipfile.ZipInfo) -> Path:
    if _is_zip_symlink(member):
        raise ValueError(f"ZIP symlink member rejected: {member.filename}")
    name = member.filename.replace("\\", "/")
    parts = Path(name).parts
    if not parts or PureWindowsPath(name).anchor or any(
        p in ("", ".", "..") or ":" in p or p.endswith((" ", ".")) or PureWindowsPath(p).is_reserved()
        for p in parts
    ):
        raise ValueError(f"Unsafe ZIP member path: {member.filename}")
    return Path(*parts)


def assert_distinct_casefold_paths(stage_dir: Path, paths: list[Path]) -> None:
    base = stage_dir.resolve()
    files: set[Path] = {Path(".asset_import.json")}
    directories: set[Path] = set()
    for rel in paths:
        dest = stage_dir / rel
        if dest.resolve() != base / rel or _is_link(dest) or dest.is_dir():
            raise ValueError(f"Unsafe staging destination: {rel.as_posix()}")
        key = Path(rel.as_posix().casefold())
        if key in files or key in directories or files.intersection(key.parents):
            raise ValueError(f"Casefold or path collision in staging destination: {rel.as_posix()}")
        directories.update(key.parents)
        files.add(key)


def _validate_destination(root: Path, path: Path) -> str:
    root_resolved = root.resolve()
    rel = path.relative_to(root)
    if ".." in rel.parts or _is_link(path) or path.resolve() != root_resolved / rel:
        raise ValueError(f"Unsafe staging destination: {rel.as_posix()}")
    for parent in path.parents:
        if parent == root:
            break
        if _is_link(parent) or (parent.exists() and not parent.is_dir()):
            raise ValueError(f"Invalid parent of staging destination: {rel.as_posix()}")
    if path.exists() and not path.is_file():
        raise ValueError(f"Expected a regular file at staging destination: {rel.as_posix()}")
    return rel.as_posix()


def screen_staging(
    target_path: Path,
    *,
    allow_locked_4k_refs: bool = False,
    max_total_gib: float = DEFAULT_MAX_STAGING_GIB,
    max_json_bytes: int = MAX_JSON_BYTES,
) -> dict[str, Any]:
    root = Path(target_path).resolve()
    if not root.exists():
        return {
            "schema_version": SCHEMA_VERSION, "verdict": "FAIL", "target_path": str(root),
            "total_files": 0, "total_bytes": 0, "errors": [f"Target path does not exist: {root}"], "violations": [],
        }
    candidates = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    total_bytes = 0
    violations: list[dict[str, Any]] = []
    large_pngs: list[tuple[str, int]] = []
    for fp in candidates:
        if _is_link(fp):
            violations.append({"rule": "blocked_symlink", "rel_path": fp.name if root.is_file() else fp.relative_to(root).as_posix(), "bytes": 0, "detail": "symlink"})
            continue
        sz = int(fp.stat().st_size)
        total_bytes += sz
        rel = fp.name if root.is_file() else fp.relative_to(root).as_posix()
        ext = fp.suffix.lower()
        parts_low = [p.lower() for p in (fp.relative_to(root).parts[:-1] if root.is_dir() else ())]
        if ext in BLOCKED_EXTENSIONS:
            violations.append({"rule": "blocked_extension", "rel_path": rel, "bytes": sz, "detail": ext})
            continue
        bad_dir = next((p for p in parts_low if p in BLOCKED_DIR_EXACT or p.startswith(BLOCKED_DIR_PREFIXES)), None)
        if bad_dir is not None:
            violations.append({"rule": "blocked_scratch_dir", "rel_path": rel, "bytes": sz, "detail": bad_dir})
            continue
        if ext == ".json" and sz > max_json_bytes:
            violations.append({"rule": "oversized_debug_json", "rel_path": rel, "bytes": sz, "detail": f"{sz} > {max_json_bytes}"})
            continue
        if ext == ".png" and sz >= BULK_4K_PNG_FILE_BYTES:
            large_pngs.append((rel, sz))
    errors: list[str] = []
    if violations:
        by_rule: dict[str, int] = {}
        for item in violations:
            by_rule[item["rule"]] = by_rule.get(item["rule"], 0) + 1
        errors.append("Blocked non-curated staging files (" + ", ".join(f"{k}={v}" for k, v in sorted(by_rule.items())) + ")")
    large_png_bytes = sum(sz for _, sz in large_pngs)
    if not allow_locked_4k_refs and (len(large_pngs) >= BULK_4K_PNG_MAX_COUNT or large_png_bytes >= BULK_4K_PNG_MAX_TOTAL_BYTES):
        errors.append(
            f"Bulk uncompressed 4K PNG dump ({len(large_pngs)} files, {large_png_bytes / (1024 ** 2):.1f} MiB); "
            "convert reviews to WebP/JPEG or pass --allow-locked-4k-refs for canonical locked references"
        )
        for rel, sz in large_pngs[:25]:
            violations.append({"rule": "bulk_uncompressed_4k_png", "rel_path": rel, "bytes": sz, "detail": ">=6MiB"})
    max_bytes = int(max_total_gib * (1024 ** 3))
    if max_total_gib > 0 and total_bytes > max_bytes:
        errors.append(f"Staging payload {total_bytes / (1024 ** 3):.2f} GiB exceeds cap {max_total_gib:.2f} GiB")
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS" if not errors else "FAIL", "target_path": str(root),
        "total_files": len(candidates), "total_bytes": total_bytes, "large_png_count": len(large_pngs),
        "large_png_bytes": large_png_bytes, "errors": errors, "violations": violations[:100],
    }


def audit_gitignore_dvc(repo_root: Path = REPO_ROOT, gitignore_path: Path | None = None) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    gi = (gitignore_path if gitignore_path is not None else root / ".gitignore").resolve()
    dvc_parents: set[str] = set()
    for dvc_file in sorted(root.rglob("*.dvc")):
        if ".git" in dvc_file.parts:
            continue
        rel_dir = dvc_file.parent.relative_to(root).as_posix()
        if rel_dir != ".":
            parts = rel_dir.split("/")
            for i in range(1, len(parts) + 1):
                dvc_parents.add("/".join(parts[:i]))
    findings: list[dict[str, Any]] = []
    if gi.is_file():
        lines = gi.read_text(encoding="utf-8", errors="replace").splitlines()
        negated_dvc_dirs: set[str] = set()
        for line in lines:
            s = line.strip()
            if s.startswith("!") and ".dvc" in s:
                trimmed = s[1:].lstrip("/")
                if "/" in trimmed:
                    negated_dvc_dirs.add(trimmed.rsplit("/", 1)[0])
        # WHY(invariant): `_STAR_DIR_RE` catches `folder/*` which hides parent folders from DVC dulwich even with `!folder/*.dvc`.
        for lineno, raw in enumerate(lines, 1):
            s = raw.strip()
            if not s or s.startswith("#") or s.startswith("!"):
                continue
            m = _STAR_DIR_RE.match(s)
            if not m:
                continue
            prefix = m.group(1).rstrip("/")
            if prefix in negated_dvc_dirs or prefix in dvc_parents or any(p.startswith(prefix + "/") for p in dvc_parents):
                findings.append({
                    "line": lineno,
                    "pattern": s,
                    "recommended": f"{prefix}/?*",
                    "reason": "DVC 3.67 dulwich ignores parent directories matched by folder/* even with !folder/*.dvc; use folder/?* so !.dvc pointers stay discoverable.",
                })
    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": "PASS" if not findings else "FAIL",
        "gitignore": str(gi),
        "dvc_parent_dirs": sorted(dvc_parents),
        "findings": findings,
        "errors": [f".gitignore:{f['line']} '{f['pattern']}' hides DVC parent; replace with '{f['recommended']}'" for f in findings],
    }


def _prior_digests(manifest: dict[str, Any], asset_id: str, provider: str, engine: str) -> dict[str, str | None]:
    prior: dict[str, str | None] = {}
    for entry in manifest.get("assets", []):
        if not isinstance(entry, dict):
            continue
        same = entry.get("asset_id") == asset_id and entry.get("provider") == provider
        for out in entry.get("derived_outputs", []):
            if isinstance(out, dict) and isinstance(out.get("path"), str):
                p = out["path"]
                prior[p] = out.get("sha256") if (same and out.get("engine") == engine and p not in prior) else None
        for rec in entry.get("files", []):
            if isinstance(rec, dict) and isinstance(rec.get("path"), str):
                p = rec["path"]
                prior[p] = rec.get("sha256") if (same and p not in prior) else None
    return prior


def _extract_sources_into(sources: list[Path], stage_tmp: Path, dest_dir: Path, max_bytes: int | None) -> list[tuple[Path, Path]]:
    rel_paths: list[Path] = []
    prepared: list[tuple[Path, Path]] = []
    total = 0
    for src in sources:
        if not src.is_file() or _is_link(src):
            raise ValueError(f"Staging source must be a regular non-link file: {src}")
        if src.suffix.lower() == ".zip":
            with zipfile.ZipFile(src) as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    rel = zip_relative_path(member)
                    data = zf.read(member)
                    total += len(data)
                    if max_bytes is not None and total > max_bytes:
                        raise ValueError(f"Staged payload {total} exceeds budget {max_bytes} bytes")
                    rel_paths.append(rel)
                    tmp_file = stage_tmp / rel
                    tmp_file.parent.mkdir(parents=True, exist_ok=True)
                    tmp_file.write_bytes(data)
                    prepared.append((tmp_file, dest_dir / rel))
        else:
            rel = Path(src.name)
            data = src.read_bytes()
            total += len(data)
            if max_bytes is not None and total > max_bytes:
                raise ValueError(f"Staged payload {total} exceeds budget {max_bytes} bytes")
            rel_paths.append(rel)
            tmp_file = stage_tmp / rel
            tmp_file.parent.mkdir(parents=True, exist_ok=True)
            tmp_file.write_bytes(data)
            prepared.append((tmp_file, dest_dir / rel))
    assert_distinct_casefold_paths(dest_dir, rel_paths)
    return prepared


def stage_atomic_publish(
    sources: list[Path],
    dest_dir: Path,
    manifest_path: Path,
    *,
    project_root: Path = REPO_ROOT,
    asset_id: str = "staged-asset",
    provider: str = "local",
    engine: str = "generic",
    max_bytes: int | None = None,
    replace_fn: Callable[[Path, Path], None] = os.replace,
) -> dict[str, Any]:
    root = project_root.resolve()
    dest = dest_dir.resolve()
    mpath = manifest_path.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    mpath.parent.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = json.loads(mpath.read_text(encoding="utf-8")) if mpath.is_file() else {"schema_version": SCHEMA_VERSION, "assets": []}
    if not isinstance(manifest, dict) or not isinstance(manifest.get("assets"), list):
        raise ValueError(f"Invalid staging manifest structure: {mpath}")
    prior = _prior_digests(manifest, asset_id, provider, engine)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".stage-atomic-") as td:
        stage_tmp = Path(td) / "payload"
        stage_tmp.mkdir()
        backup_dir = Path(td) / "backup"
        backup_dir.mkdir()
        prepared = _extract_sources_into(sources, stage_tmp, dest, max_bytes)
        verified_existing: set[Path] = set()
        new_files_meta: list[dict[str, Any]] = []
        for payload, target in prepared:
            rel = _validate_destination(root, target)
            if rel in prior and not prior[rel]:
                raise ValueError(f"Missing digest or conflicting owner for {rel}")
            if target.exists():
                if not prior.get(rel) or sha256_file(target) != prior[rel]:
                    raise ValueError(f"Refusing to overwrite unowned or modified file: {rel}")
                verified_existing.add(target)
            new_files_meta.append({"path": rel, "sha256": sha256_file(payload), "bytes": payload.stat().st_size})
        updated = json.loads(json.dumps(manifest))
        updated["assets"] = [a for a in updated["assets"] if not (isinstance(a, dict) and a.get("asset_id") == asset_id and a.get("provider") == provider)]
        updated["assets"].append({"asset_id": asset_id, "provider": provider, "engine": engine, "files": new_files_meta})
        manifest_tmp = Path(td) / f".{mpath.name}.tmp"
        manifest_tmp.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        dest.mkdir(parents=True, exist_ok=True)
        with ExitStack() as rollback:
            for idx, (payload, target) in enumerate(prepared):
                target.parent.mkdir(parents=True, exist_ok=True)
                if target in verified_existing:
                    bak = backup_dir / f"{idx}_{target.name}.bak"
                    shutil.copy2(target, bak)
                    rollback.callback(os.replace, bak, target)
                elif target.exists() or _is_link(target):
                    raise ValueError(f"Staging destination appeared during publication: {target}")
                else:
                    rollback.callback(target.unlink, missing_ok=True)
                os.replace(payload, target)
            replace_fn(manifest_tmp, mpath)
            rollback.pop_all()
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS", "asset_id": asset_id, "provider": provider,
        "engine": engine, "dest_dir": str(dest), "manifest": str(mpath), "published_files": new_files_meta,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="asset_staging.py", description="DVC gitignore guard, staging screener, and atomic rollback asset publisher.")
    sub = p.add_subparsers(dest="command", required=True)
    ps = sub.add_parser("screen-staging", help="Block scratch dirs, unsafe extensions, oversized JSON, and bulk 4K PNGs.")
    ps.add_argument("target_path", type=Path)
    ps.add_argument("--allow-locked-4k-refs", action="store_true")
    ps.add_argument("--max-total-gib", type=float, default=DEFAULT_MAX_STAGING_GIB)
    ps.add_argument("--max-json-bytes", type=int, default=MAX_JSON_BYTES)
    ps.add_argument("--format", choices=("json", "text"), default="json")
    pg = sub.add_parser("audit-gitignore-dvc", help="Detect DVC 3.67 folder/* vs folder/?* .gitignore traps.")
    pg.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    pg.add_argument("--gitignore", type=Path, default=None)
    pg.add_argument("--format", choices=("json", "text"), default="json")
    pa = sub.add_parser("stage-atomic", help="Atomically stage files or ZIPs with traversal/symlink/casefold guards and rollback.")
    pa.add_argument("--source", type=Path, action="append", required=True)
    pa.add_argument("--dest-dir", type=Path, required=True)
    pa.add_argument("--manifest", type=Path, required=True)
    pa.add_argument("--project-root", type=Path, default=REPO_ROOT)
    pa.add_argument("--asset-id", default="staged-asset")
    pa.add_argument("--provider", default="local")
    pa.add_argument("--engine", default="generic")
    pa.add_argument("--max-bytes", type=int, default=None)
    pa.add_argument("--format", choices=("json", "text"), default="json")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "screen-staging":
        res = screen_staging(args.target_path, allow_locked_4k_refs=bool(args.allow_locked_4k_refs), max_total_gib=float(args.max_total_gib), max_json_bytes=int(args.max_json_bytes))
    elif args.command == "audit-gitignore-dvc":
        res = audit_gitignore_dvc(repo_root=args.repo_root, gitignore_path=args.gitignore)
    else:
        try:
            res = stage_atomic_publish(args.source, args.dest_dir, args.manifest, project_root=args.project_root, asset_id=args.asset_id, provider=args.provider, engine=args.engine, max_bytes=args.max_bytes)
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            res = {"schema_version": SCHEMA_VERSION, "verdict": "FAIL", "errors": [str(exc)]}
    if args.format == "json":
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"[{res['verdict']}] {args.command}")
        for err in res.get("errors", []):
            print(f"  ERROR: {err}", file=sys.stderr)
    return 0 if res["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
