#!/usr/bin/env python3

from __future__ import annotations

import argparse, csv, json, math, re, statistics, struct, sys
from collections import deque
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.grading_rubric import evaluate_grading_report, validate_grading_binding
from scripts.repository_discovery import _extract_cargo_package_version
from scripts.ue58_guards import audit_unreal_ue58_extensions
from scripts.visual_pipeline import decode_png, sha256_file as _sha256_file

SCHEMA_VERSION = "1.0.0"

RES_PATH_RE = re.compile(r'path="(res://[^"]+)"')


NODE_HEADER_RE = re.compile(r"^\[node\s+([^\]]+)\]\s*$", re.MULTILINE)
ATTR_KV_RE = re.compile(r'(\w+)="([^"]*)"')
PHYSICS_BODIES_3D = frozenset({"StaticBody3D", "CharacterBody3D", "RigidBody3D", "Area3D"})
PHYSICS_BODIES_2D = frozenset({"StaticBody2D", "CharacterBody2D", "RigidBody2D", "Area2D"})
COLLIDERS_3D = frozenset({"CollisionShape3D", "CollisionPolygon3D"})
COLLIDERS_2D = frozenset({"CollisionShape2D", "CollisionPolygon2D"})


def _parse_tscn_nodes(text: str) -> list[dict[str, str]]:
    parsed: list[dict[str, str]] = []
    for m in NODE_HEADER_RE.finditer(text):
        attrs = dict(ATTR_KV_RE.findall(m.group(1)))
        if "name" not in attrs:
            continue
        parent = attrs.get("parent", "")
        name = attrs["name"]
        if parent == "":
            node_path = "."
        elif parent == ".":
            node_path = name
        else:
            node_path = f"{parent}/{name}"
        parsed.append({"name": name, "type": attrs.get("type", ""), "parent": parent, "path": node_path})
    return parsed


def verify_godot_project(project_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    proj_file = project_dir / "project.godot"
    if not proj_file.is_file():
        return {"engine": "godot", "valid": False, "errors": [f"Missing {proj_file}"], "warnings": [], "summary": {}}

    proj_text = proj_file.read_text(encoding="utf-8")
    if "config/name=" not in proj_text:
        errors.append("project.godot: missing config/name")

    scenes = sorted(project_dir.rglob("*.tscn"))
    broken_refs: list[str] = []
    missing_colliders: list[str] = []

    for tscn in scenes:
        text = tscn.read_text(encoding="utf-8")
        rel_scene = tscn.relative_to(project_dir).as_posix()
        for res_ref in RES_PATH_RE.findall(text):
            target = project_dir / res_ref[len("res://") :]
            if not target.exists():
                broken_refs.append(f"{rel_scene} -> {res_ref}")

        nodes = _parse_tscn_nodes(text)
        children_by_parent: dict[str, set[str]] = {}
        for nd in nodes:
            if nd["parent"]:
                children_by_parent.setdefault(nd["parent"], set()).add(nd["type"])
        for nd in nodes:
            ntype = nd["type"]
            direct_children = set(children_by_parent.get(nd["path"], set()))
            if nd["path"] == ".":
                direct_children |= children_by_parent.get(nd["name"], set())
            if ntype in PHYSICS_BODIES_3D:
                if not (direct_children & COLLIDERS_3D):
                    missing_colliders.append(
                        f"{rel_scene}: {ntype} '{nd['name']}' (path '{nd['path']}') has no direct child CollisionShape3D/CollisionPolygon3D"
                    )
            elif ntype in PHYSICS_BODIES_2D:
                if not (direct_children & COLLIDERS_2D):
                    missing_colliders.append(
                        f"{rel_scene}: {ntype} '{nd['name']}' (path '{nd['path']}') has no direct child CollisionShape2D/CollisionPolygon2D"
                    )

    for br in broken_refs:
        errors.append(f"Broken res:// reference: {br}")
    for mc in missing_colliders:
        errors.append(mc)

    return {
        "engine": "godot",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {"scenes_checked": len(scenes), "broken_refs": len(broken_refs), "missing_colliders": len(missing_colliders)},
    }


def _project_object(path: Path, label: str, errors: list[str]) -> dict[str, Any] | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        errors.append(f"{label}: invalid JSON ({exc})")
        return None
    if not isinstance(doc, dict):
        errors.append(f"{label}: root must be a JSON object")
        return None
    return doc


def verify_unity_project(project_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    settings = project_dir / "ProjectSettings/ProjectSettings.asset"
    manifest = project_dir / "Packages/manifest.json"
    assets_dir = project_dir / "Assets"
    if not assets_dir.is_dir() and (project_dir / "assets").is_dir():
        assets_dir = project_dir / "assets"

    if not settings.is_file():
        errors.append(f"Missing {settings}")
    if not manifest.is_file():
        errors.append(f"Missing {manifest}")
    elif (doc := _project_object(manifest, "Packages/manifest.json", errors)) is not None:
        deps = doc.get("dependencies", {})
        if not isinstance(deps, dict):
            errors.append("Packages/manifest.json: dependencies must be an object")
        else:
            for pkg, ver in deps.items():
                if isinstance(ver, str) and (ver == "latest" or ver.endswith("#main")):
                    errors.append(f"Packages/manifest.json: unpinned dependency '{pkg}': '{ver}'")

    missing_meta = 0
    dangling_meta = 0
    if not assets_dir.is_dir():
        errors.append(f"Missing {assets_dir}")
    else:
        for item in sorted(assets_dir.rglob("*")):
            rel_parts = item.relative_to(assets_dir).parts
            if any(part.startswith(".") or part.endswith("~") for part in rel_parts):
                continue
            if item.suffix == ".meta":
                target = item.with_suffix("")
                if not target.exists():
                    dangling_meta += 1
                    errors.append(f"Dangling Unity .meta file: {item.relative_to(project_dir).as_posix()}")
            else:
                meta = Path(str(item) + ".meta")
                if not meta.is_file():
                    missing_meta += 1
                    errors.append(f"Missing Unity .meta sidecar: {item.relative_to(project_dir).as_posix()}")

    return {
        "engine": "unity",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {"missing_meta": missing_meta, "dangling_meta": dangling_meta},
    }


_PRERELEASE_ID = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
_SEMVER_RE = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    rf"(?:-{_PRERELEASE_ID}(?:\.{_PRERELEASE_ID})*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?\Z"
)


def _safe_child_path(root: Path, rel_str: str) -> Path | None:
    if not rel_str or rel_str.startswith(("/", "\\")) or "\0" in rel_str or Path(rel_str).drive:
        return None
    try:
        root_res = root.resolve()
        cand = (root_res / rel_str).resolve()
        return cand if cand.is_relative_to(root_res) else None
    except (OSError, ValueError, RuntimeError):
        return None


def verify_unreal_project(project_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    uprojects = sorted(project_dir.glob("*.uproject"))
    engine_assoc, modules_checked, plugins_checked = "", 0, 0
    enabled_plugins: set[str] = set()
    module_names: list[str] = []

    if not uprojects:
        errors.append(f"Missing *.uproject file under {project_dir}")
    elif len(uprojects) > 1:
        errors.append(f"Multiple ambiguous *.uproject files found: {[p.name for p in uprojects]}")
    else:
        up = uprojects[0]
        doc = _project_object(up, up.name, errors)
        if doc is not None:
            if doc.get("FileVersion") != 3:
                errors.append(f"{up.name}: FileVersion must be 3 (got {doc.get('FileVersion')!r})")
            ea = doc.get("EngineAssociation")
            if not isinstance(ea, str) or not ea.strip():
                errors.append(f"{up.name}: missing EngineAssociation")
            else:
                engine_assoc = ea.strip()
            modules = doc.get("Modules", [])
            if not isinstance(modules, list):
                errors.append(f"{up.name}: Modules must be a list")
            else:
                for idx, mod in enumerate(modules):
                    if not isinstance(mod, dict) or not isinstance(mod.get("Name"), str) or not mod["Name"].strip():
                        errors.append(f"{up.name}: Modules[{idx}] missing valid Name")
                        continue
                    modules_checked += 1
                    mod_name = mod["Name"].strip()
                    module_names.append(mod_name)
                    source_root = project_dir / "Source"
                    if source_root.is_dir():
                        src_dir = _safe_child_path(source_root, mod_name)
                        if src_dir is None or "/" in mod_name or "\\" in mod_name:
                            errors.append(f"{up.name}: declared C++ module '{mod_name}' has unsafe path")
                        elif not src_dir.is_dir():
                            errors.append(f"{up.name}: declared C++ module '{mod_name}' missing directory Source/{mod_name}")
            plugins = doc.get("Plugins", [])
            if not isinstance(plugins, list):
                errors.append(f"{up.name}: Plugins must be a list")
            else:
                for idx, plg in enumerate(plugins):
                    if not isinstance(plg, dict) or not isinstance(plg.get("Name"), str) or not plg["Name"].strip():
                        errors.append(f"{up.name}: Plugins[{idx}] missing valid Name")
                    else:
                        plugins_checked += 1
                        if plg.get("Enabled", True) is True:
                            enabled_plugins.add(plg["Name"].strip())

    default_engine, default_game = project_dir / "Config/DefaultEngine.ini", project_dir / "Config/DefaultGame.ini"
    de_text = default_engine.read_text(encoding="utf-8") if default_engine.is_file() else None
    if de_text is None:
        errors.append(f"Missing {default_engine}")

    if not default_game.is_file():
        errors.append(f"Missing {default_game}")
    else:
        dg_text = default_game.read_text(encoding="utf-8")
        vm = re.search(r"^ProjectVersion\s*=\s*([^\s;#]+)(?:\s*[;#].*)?$", dg_text, re.MULTILINE)
        if vm and not _SEMVER_RE.match(vm.group(1)):
            errors.append(f"Config/DefaultGame.ini: invalid semver ProjectVersion '{vm.group(1)}'")

    ext_errs, ext_warns, ext_sum = audit_unreal_ue58_extensions(project_dir, enabled_plugins, module_names, de_text, engine_assoc)
    errors.extend(ext_errs)
    warnings.extend(ext_warns)

    if not (project_dir / "Content").is_dir():
        warnings.append("Missing Content/ directory")

    summary = {"uproject_count": len(uprojects), "engine_association": engine_assoc, "modules_checked": modules_checked, "plugins_checked": plugins_checked, **ext_sum}
    return {"engine": "unreal", "valid": not errors, "errors": errors, "warnings": warnings, "summary": summary}


def _strip_jsonc_comments(text: str) -> str:
    string = r'"(?:[^"\\]|\\.)*"'

    def keep_strings(match: re.Match[str]) -> str:
        return match[0] if match[0].startswith('"') else " "

    cleaned = re.sub(string + r"|//[^\r\n]*|/\*.*?\*/", keep_strings, text, flags=re.DOTALL)
    return re.sub(string + r"|,(?=\s*[}\]])", keep_strings, cleaned, flags=re.DOTALL)


def _config_path(root: Path, path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("escapes project root")
    return resolved


def _package_config_candidates(root: Path, folder: Path, subpath: str) -> list[Path]:
    manifest = _config_path(root, folder / "package.json")
    package = json.loads(manifest.read_text(encoding="utf-8-sig"), parse_constant=_finite_float) if manifest.is_file() else {}
    if not isinstance(package, dict):
        raise ValueError("package.json must be an object")
    target = subpath or package.get("tsconfig", "tsconfig.json")
    if "exports" in package:
        target = package["exports"]
        if isinstance(target, dict) and any(key.startswith(".") for key in target):
            target = target.get("./" + subpath if subpath else ".")
        elif subpath:
            return []
        if isinstance(target, dict):
            target = next((v for k, v in target.items() if k in ("types", "node", "require", "default")), None)
        if target is None:
            return []
        if not isinstance(target, str) or not target.startswith("./") or not target.endswith(".json"):
            raise ValueError("invalid or missing package export")
    if not isinstance(target, str) or not target.strip() or target.startswith(("/", "\\")) or ":" in target:
        raise ValueError("invalid package configuration path")
    target = target.replace("\\", "/")
    if ".." in target.split("/") or "\0" in target:
        raise ValueError("invalid package configuration path")
    if "exports" in package:
        return [folder / target]
    candidates = []
    if not subpath:
        candidates.append(folder if folder.name.endswith(".json") else folder.with_name(folder.name + ".json"))
    if target.endswith(".json"):
        candidates.append(folder / target)
    else:
        candidates.extend((folder / (target + ".json"), folder / target / "tsconfig.json"))
    if not subpath and target != "tsconfig.json":
        candidates.append(folder / "tsconfig.json")
    return candidates


def _tsconfig_base(root: Path, config: Path, ref: str) -> Path:
    if not isinstance(ref, str) or not ref.strip() or ":" in ref or "\0" in ref:
        raise ValueError("expected a non-empty local path")
    ref = ref.replace("\\", "/")
    if ref.startswith(("./", "../")):
        path = _config_path(root, config.parent / ref)
        if path.is_file() or ref.endswith(".json"):
            return path
        return _config_path(root, config.parent / (ref + ".json"))

    parts = ref.split("/")
    count = 2 if ref.startswith("@") else 1
    if len(parts) < count or parts[0] == "@" or any(not part or part.endswith((".", " ")) for part in parts):
        raise ValueError("invalid package path")
    subpath = "/".join(parts[count:])
    for directory in config.parents:
        if not directory.is_relative_to(root):
            break
        if directory.name == "node_modules":
            continue
        package = directory.joinpath("node_modules", *parts[:count])
        for candidate in _package_config_candidates(root, package, subpath):
            path = _config_path(root, candidate)
            if path.is_file():
                return path
    raise ValueError("package configuration does not exist")


def _load_tsconfig_compiler_options(
    tsconfig_path: Path, project_dir: Path, *,
    visited: set[Path] | None = None,
    cache: dict[Path, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[str]]:
    try:
        root = project_dir.resolve()
        path = _config_path(root, tsconfig_path)
        seen = set() if visited is None else visited
        if path in seen:
            return None, None, [f"{path.name}: cyclic extends chain detected"]
        text = path.read_text(encoding="utf-8-sig")
        raw_doc = json.loads(_strip_jsonc_comments(text), parse_constant=_finite_float)
    except (OSError, ValueError, RuntimeError) as exc:
        return None, None, [f"{tsconfig_path.name}: invalid JSON ({exc})"]
    if not isinstance(raw_doc, dict):
        return None, None, [f"{path.name}: root must be a JSON object"]

    merged_opts: dict[str, Any] = {}
    errors: list[str] = []
    if cache is None:
        cache = {}
    bases = raw_doc.get("extends", [])
    for ref in bases if isinstance(bases, list) else [bases]:
        try:
            base = _tsconfig_base(root, path, ref)
            if not base.is_file():
                errors.append(f"{path.name}: extends target '{ref}' does not exist")
                continue
            if base not in cache:
                opts, _, base_errors = _load_tsconfig_compiler_options(base, root, visited=seen | {path}, cache=cache)
                errors.extend(base_errors)
                cache[base] = opts or {}
            merged_opts.update(cache[base])
        except (OSError, ValueError, RuntimeError) as exc:
            errors.append(f"{path.name}: extends {ref!r} {exc}")

    own_opts = raw_doc.get("compilerOptions", {})
    if isinstance(own_opts, dict):
        if "strict" in own_opts and not isinstance(own_opts["strict"], bool):
            errors.append(f"{path.name}: compilerOptions.strict must be a boolean")
        merged_opts.update(own_opts)
    else:
        errors.append(f"{path.name}: compilerOptions must be an object")
    return merged_opts, raw_doc, errors


def _check_tsconfig_references(project_dir: Path, errors: list[str]) -> None:
    root = project_dir.resolve()
    graph: dict[Path, list[Path]] = {}
    pending = [root / "tsconfig.json"]
    cache: dict[Path, dict[str, Any]] = {}
    while pending:
        path = pending.pop()
        if path in graph:
            continue
        graph[path] = []
        comp, doc, issues = _load_tsconfig_compiler_options(path, root, cache=cache)
        errors.extend(issues)
        if comp is None or doc is None:
            continue
        name = path.relative_to(root).as_posix()
        refs = doc.get("references", [])
        if not isinstance(refs, list):
            errors.append(f"{name}: references must be an array")
            continue
        if not (refs and doc.get("files") == []) and comp.get("strict") is not True:
            errors.append(f"{name}: compilerOptions.strict must be true")
        for index, ref in enumerate(refs):
            target = ref.get("path") if isinstance(ref, dict) else None
            if not isinstance(target, str) or not target.strip():
                errors.append(f"{name}: references[{index}] requires a non-empty path")
                continue
            try:
                if target.startswith(("/", "\\")) or ":" in target or "\0" in target:
                    raise ValueError("escapes project root or contains invalid characters")
                child = _config_path(root, path.parent / target.replace("\\", "/"))
                if child.is_dir():
                    child = _config_path(root, child / "tsconfig.json")
                if not child.is_file():
                    raise ValueError("does not exist")
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(f"{name}: referenced config {target!r} {exc}")
                continue
            graph[path].append(child)
            pending.append(child)
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        chain = " -> ".join(p.relative_to(root).as_posix() for p in exc.args[1])
        errors.append(f"tsconfig.json: cyclic reference {chain}")


def verify_web_project(project_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    pkg_path = project_dir / "package.json"
    entry_scripts_checked = 0

    if not pkg_path.is_file():
        return {"engine": "web", "valid": False, "errors": [f"Missing {pkg_path}"], "warnings": [], "summary": {}}

    try:
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        errors.append(f"package.json: invalid JSON ({exc})")
        return {"engine": "web", "valid": False, "errors": errors, "warnings": [], "summary": {}}

    if not isinstance(pkg, dict):
        errors.append("package.json: root must be a JSON object")
        pkg = {}

    ver = pkg.get("version")
    if not isinstance(ver, str) or not _SEMVER_RE.match(ver):
        errors.append(f"package.json: missing or invalid semver version ({ver!r})")

    scripts = pkg.get("scripts")
    if not isinstance(scripts, dict) or not isinstance(scripts.get("build"), str) or not scripts["build"].strip():
        errors.append("package.json: missing scripts.build command")

    all_deps: dict[str, Any] = {}
    for dep_key in ("dependencies", "devDependencies"):
        section = pkg.get(dep_key, {})
        if not isinstance(section, dict):
            errors.append(f"package.json: {dep_key} must be an object")
            continue
        for name, spec in section.items():
            all_deps[name] = spec
            if isinstance(spec, str) and spec.strip().lower() in ("*", "latest", ""):
                errors.append(f"package.json: unpinned {dep_key}['{name}'] = {spec!r}")

    uses_vite = "vite" in all_deps
    uses_three = "three" in all_deps
    uses_ts = "typescript" in all_deps or any(
        any(project_dir.glob(f"src/**/*.{ext}")) for ext in ("ts", "tsx", "mts")
    )
    if uses_vite and not any((project_dir / f"vite.config.{ext}").is_file() for ext in ("ts", "js", "mjs", "mts")):
        errors.append("Vite dependency declared but missing vite.config.(ts|js|mjs|mts)")
    if uses_ts:
        if (project_dir / "tsconfig.json").is_file():
            _check_tsconfig_references(project_dir, errors)
        else:
            errors.append("TypeScript project missing tsconfig.json")

    index_html = project_dir / "index.html"
    if index_html.is_file():
        html_text = index_html.read_text(encoding="utf-8")
        public_dir = project_dir / "public"
        for m in re.finditer(r"""<script[^>]+src\s*=\s*["']([^"']+)["']""", html_text, re.IGNORECASE):
            src_ref = m.group(1).strip()
            if src_ref.startswith(("http://", "https://", "//", "data:")):
                continue
            clean_ref = src_ref.split("?", 1)[0].split("#", 1)[0]
            rel_ref = clean_ref.lstrip("/")
            resolved = _safe_child_path(project_dir, rel_ref)
            public_resolved = _safe_child_path(public_dir, rel_ref) if public_dir.is_dir() else None
            entry_scripts_checked += 1
            if resolved is None:
                errors.append(f"index.html: script src '{src_ref}' escapes project root")
            elif not resolved.is_file() and not (public_resolved is not None and public_resolved.is_file()):
                errors.append(f"index.html: missing script entry '{src_ref}'")

    lockfiles = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb")
    if not any((project_dir / lf).is_file() for lf in lockfiles):
        warnings.append("Missing JS/TS lockfile (package-lock.json / pnpm-lock.yaml / yarn.lock / bun.lock)")

    summary = {
        "uses_vite": uses_vite, "uses_three": uses_three,
        "uses_typescript": uses_ts, "entry_scripts_checked": entry_scripts_checked,
    }
    return {"engine": "web", "valid": not errors, "errors": errors, "warnings": warnings, "summary": summary}


def verify_custom_project(project_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    build_files = [
        name
        for name in (
            "CMakeLists.txt",
            "Cargo.toml",
            "build.zig",
            "pyproject.toml",
            "Makefile",
            "meson.build",
            "xmake.lua",
            "SConstruct",
        )
        if (project_dir / name).is_file()
    ]
    manifest_path = project_dir / "engine_manifest.json"
    has_manifest = manifest_path.is_file()

    if not build_files and not has_manifest:
        errors.append(
            f"Custom engine project under {project_dir} missing both engine_manifest.json and recognized build file "
            "(CMakeLists.txt, Cargo.toml, build.zig, pyproject.toml, Makefile, meson.build)"
        )

    engine_name = ""
    fixed_tick_hz: float | None = None
    if has_manifest:
        doc = _project_object(manifest_path, "engine_manifest.json", errors)
        if doc is not None:
            ename = doc.get("engine_name")
            if not isinstance(ename, str) or not ename.strip():
                errors.append("engine_manifest.json: missing non-empty engine_name")
            else:
                engine_name = ename.strip()
            hz = doc.get("fixed_tick_hz")
            if isinstance(hz, bool) or not isinstance(hz, (int, float)) or not (10 <= float(hz) <= 1000):
                errors.append(f"engine_manifest.json: fixed_tick_hz must be a number in [10, 1000] (got {hz!r})")
            else:
                fixed_tick_hz = float(hz)
            cmd = doc.get("headless_test_cmd")
            valid_cmd = (isinstance(cmd, str) and bool(cmd.strip())) or (
                isinstance(cmd, list) and len(cmd) > 0 and all(isinstance(x, str) and bool(x.strip()) for x in cmd)
            )
            if not valid_cmd:
                errors.append("engine_manifest.json: missing non-empty headless_test_cmd (string or argv list)")
            for path_key in ("asset_root", "entry_point"):
                raw_rel = doc.get(path_key)
                if raw_rel is not None:
                    if not isinstance(raw_rel, str) or not raw_rel.strip():
                        errors.append(f"engine_manifest.json: {path_key} must be a non-empty relative path")
                    else:
                        resolved = _safe_child_path(project_dir, raw_rel.strip())
                        if resolved is None:
                            errors.append(f"engine_manifest.json: {path_key} '{raw_rel}' escapes project root")
                        elif not resolved.exists():
                            errors.append(f"engine_manifest.json: {path_key} '{raw_rel}' does not exist")
    else:
        warnings.append("No engine_manifest.json present; add one to declare fixed_tick_hz and headless_test_cmd")

    cmake_path = project_dir / "CMakeLists.txt"
    if cmake_path.is_file():
        cmake_txt = cmake_path.read_text(encoding="utf-8")
        if not re.search(r"\bproject\s*\(", cmake_txt, re.IGNORECASE):
            errors.append("CMakeLists.txt: missing project(...) declaration")

    cargo_path = project_dir / "Cargo.toml"
    if cargo_path.is_file():
        cargo_txt = cargo_path.read_text(encoding="utf-8")
        cargo_ver = _extract_cargo_package_version(cargo_txt)
        if cargo_ver and not _SEMVER_RE.match(cargo_ver):
            errors.append(f"Cargo.toml: invalid semver version '{cargo_ver}'")

    return {
        "engine": "custom",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "build_files": build_files,
            "has_engine_manifest": has_manifest,
            "engine_name": engine_name,
            "fixed_tick_hz": fixed_tick_hz,
        },
    }


def decode_ppm_p6(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    n = len(raw)
    pos = 0
    tokens: list[bytes] = []

    while len(tokens) < 4 and pos < n:
        while pos < n:
            b = raw[pos]
            if b in (9, 10, 11, 12, 13, 32):
                pos += 1
            elif b == 35:
                nl = raw.find(b"\n", pos)
                pos = n if nl == -1 else nl + 1
            else:
                break
        if pos >= n:
            break
        start = pos
        while pos < n and raw[pos] not in (9, 10, 11, 12, 13, 32, 35):
            pos += 1
        tokens.append(raw[start:pos])

    if len(tokens) < 4 or tokens[0] != b"P6":
        raise ValueError(f"{path.name}: invalid P6 PPM header")
    try:
        width = int(tokens[1])
        height = int(tokens[2])
        maxval = int(tokens[3])
    except ValueError as exc:
        raise ValueError(f"{path.name}: non-integer P6 PPM header field ({exc})") from exc

    if width <= 0 or height <= 0 or not (1 <= maxval <= 65535):
        raise ValueError(f"{path.name}: invalid P6 PPM dimensions ({width}x{height}) or maxval={maxval}")

    if pos >= n or raw[pos] not in (9, 10, 11, 12, 13, 32):
        raise ValueError(f"{path.name}: missing single whitespace delimiter after P6 maxval")
    pos += 1

    bytes_per_sample = 1 if maxval < 256 else 2
    expected_bytes = width * height * 3 * bytes_per_sample
    payload = raw[pos : pos + expected_bytes]
    if len(payload) < expected_bytes:
        raise ValueError(
            f"{path.name}: truncated P6 PPM payload ({len(payload)} < {expected_bytes} bytes)"
        )

    pixels: list[tuple[int, int, int, int]] = []
    if maxval == 255:
        for i in range(0, expected_bytes, 3):
            pixels.append((payload[i], payload[i + 1], payload[i + 2], 255))
    else:
        scale = 255.0 / maxval
        fmt = "BBB" if bytes_per_sample == 1 else ">HHH"
        for red, green, blue in struct.iter_unpack(fmt, payload):
            if max(red, green, blue) > maxval:
                raise ValueError(f"{path.name}: P6 sample exceeds maxval={maxval}")
            pixels.append((round(red * scale), round(green * scale), round(blue * scale), 255))

    return {
        "width": width,
        "height": height,
        "bit_depth": bytes_per_sample * 8,
        "color_type": 2,
        "has_alpha": False,
        "pixels": pixels,
    }


def decode_frame(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        head = stream.read(8)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return decode_png(path)
    if head.startswith(b"P6") or path.suffix.lower() == ".ppm":
        return decode_ppm_p6(path)
    return decode_png(path)


def _compute_windowed_ssim(width: int, height: int, lums_a: list[float], lums_b: list[float], block: int = 8) -> float:
    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    block_ssims: list[float] = []
    for by in range(0, height, block):
        y_end = min(height, by + block)
        for bx in range(0, width, block):
            x_end = min(width, bx + block)
            xs: list[float] = []
            ys: list[float] = []
            for yy in range(by, y_end):
                row_off = yy * width
                for xx in range(bx, x_end):
                    idx = row_off + xx
                    xs.append(lums_a[idx])
                    ys.append(lums_b[idx])
            bn = len(xs)
            mu_x = sum(xs) / bn
            mu_y = sum(ys) / bn
            var_x = sum((x - mu_x) ** 2 for x in xs) / bn
            var_y = sum((y - mu_y) ** 2 for y in ys) / bn
            cov_xy = sum((x - mu_x) * (y - mu_y) for x, y in zip(xs, ys)) / bn
            block_ssims.append(
                ((2 * mu_x * mu_y + c1) * (2 * cov_xy + c2))
                / ((mu_x**2 + mu_y**2 + c1) * (var_x + var_y + c2))
            )
    return statistics.fmean(block_ssims) if block_ssims else 1.0


def diff_frames(
    reference_png: Path,
    candidate_png: Path,
    *,
    min_psnr_db: float = 30.0,
    min_ssim: float = 0.92,
    max_changed_pct: float = 5.0,
    pixel_delta_tol: int = 8,
) -> dict[str, Any]:
    try:
        ref, cand = decode_frame(reference_png), decode_frame(candidate_png)
    except (OSError, ValueError) as exc:
        return {"valid": False, "errors": [f"Frame decode failed: {exc}"], "metrics": {}}
    if ref["width"] != cand["width"] or ref["height"] != cand["height"]:
        return {
            "valid": False,
            "errors": [
                f"Resolution mismatch: reference {ref['width']}x{ref['height']} != candidate {cand['width']}x{cand['height']}"
            ],
            "metrics": {},
        }

    p_ref = ref["pixels"]
    p_cand = cand["pixels"]
    n = len(p_ref)
    sq_err = 0.0
    changed = 0
    lums_r: list[float] = []
    lums_c: list[float] = []

    for (r1, g1, b1, _a1), (r2, g2, b2, _a2) in zip(p_ref, p_cand):
        dr, dg, db = r1 - r2, g1 - g2, b1 - b2
        sq_err += dr * dr + dg * dg + db * db
        if max(abs(dr), abs(dg), abs(db)) > pixel_delta_tol:
            changed += 1
        lums_r.append(0.2126 * r1 + 0.7152 * g1 + 0.0722 * b1)
        lums_c.append(0.2126 * r2 + 0.7152 * g2 + 0.0722 * b2)

    mse = sq_err / max(1, n * 3)
    rmse = math.sqrt(mse)
    psnr = 99.99 if mse <= 1e-12 else 20.0 * math.log10(255.0 / rmse)
    changed_pct = 100.0 * changed / max(1, n)
    ssim = _compute_windowed_ssim(ref["width"], ref["height"], lums_r, lums_c, block=8)

    errors: list[str] = []
    if psnr < min_psnr_db:
        errors.append(f"PSNR {psnr:.2f} dB < minimum {min_psnr_db:.2f} dB")
    if ssim < min_ssim:
        errors.append(f"SSIM {ssim:.4f} < minimum {min_ssim:.4f}")
    if changed_pct > max_changed_pct:
        errors.append(f"Changed pixel area {changed_pct:.2f}% > maximum {max_changed_pct:.2f}%")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "width": ref["width"],
            "height": ref["height"],
            "rmse": round(rmse, 4),
            "psnr_db": round(psnr, 2),
            "ssim": round(ssim, 5),
            "changed_pixels_pct": round(changed_pct, 2),
        },
    }


def audit_frame_sequence(
    frames_dir: Path,
    *,
    min_max_luma: float = 5.0,
    min_consecutive_ssim: float = 0.85,
    max_chroma_jump: float = 40.0,
) -> dict[str, Any]:
    if not frames_dir.is_dir():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Frames directory not found: {frames_dir}"], "metrics": {}}

    frame_paths = sorted(
        (
            p for p in frames_dir.iterdir()
            if p.is_file() and p.suffix.lower() in (".png", ".ppm")
        ),
        key=lambda p: [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", p.name)],
    )
    if len(frame_paths) < 2:
        return {
            "schema_version": SCHEMA_VERSION,
            "valid": False,
            "errors": [f"Insufficient frames in {frames_dir} (found {len(frame_paths)}, need >= 2)"],
            "metrics": {"frames": len(frame_paths)},
        }

    errors: list[str] = []
    decoded_count = 0
    ref_w: int | None = None
    ref_h: int | None = None
    prev_name: str | None = None
    prev_img: dict[str, Any] | None = None
    prev_lums: list[float] | None = None
    min_frame_max_luma = 255.0
    max_magenta_ratio = 0.0
    min_pair_ssim = 1.0
    max_pair_chroma = 0.0
    zero_delta_pairs = 0
    total_pairs = 0

    # WHY(perf): Stream frame pairs with <=2 live decoded buffers (cut 20-frame P6 Python RAM from 5.27 MB to 0.54 MB).
    for fp in frame_paths:
        try:
            cur_img = decode_frame(fp)
        except Exception as exc:
            errors.append(f"{fp.name}: decode failed ({exc})")
            continue
        pixels = cur_img["pixels"]
        cur_lums = [0.2126 * r + 0.7152 * g + 0.0722 * b for (r, g, b, _a) in pixels]
        frame_max_luma = max(cur_lums) if cur_lums else 0.0
        min_frame_max_luma = min(min_frame_max_luma, frame_max_luma)
        if frame_max_luma < min_max_luma:
            errors.append(f"{fp.name}: all-black frame detected (max_luma={frame_max_luma:.2f} < {min_max_luma})")

        magenta_px = sum(1 for (r, g, b, _a) in pixels if r >= 220 and g <= 35 and b >= 220)
        magenta_ratio = magenta_px / max(1, len(pixels))
        max_magenta_ratio = max(max_magenta_ratio, magenta_ratio)
        if magenta_ratio >= 0.10:
            errors.append(
                f"{fp.name}: missing-shader/texture magenta spike detected ({magenta_ratio:.1%} pixels near #FF00FF)"
            )

        decoded_count += 1
        if ref_w is None or ref_h is None:
            ref_w, ref_h = cur_img["width"], cur_img["height"]
        elif prev_img is not None and prev_lums is not None and prev_name is not None:
            if cur_img["width"] != ref_w or cur_img["height"] != ref_h:
                errors.append(f"{fp.name}: resolution {cur_img['width']}x{cur_img['height']} != {ref_w}x{ref_h}")
            elif prev_img["width"] == ref_w and prev_img["height"] == ref_h:
                total_pairs += 1
                p_prev = prev_img["pixels"]
                n_px = max(1, len(pixels))
                any_diff = False
                chroma_sum = 0.0
                for idx, ((r1, g1, b1, _a1), (r2, g2, b2, _a2)) in enumerate(zip(p_prev, pixels)):
                    if r1 != r2 or g1 != g2 or b1 != b2:
                        any_diff = True
                    y1, y2 = prev_lums[idx], cur_lums[idx]
                    chroma_sum += max(abs((r1 - y1) - (r2 - y2)), abs((g1 - y1) - (g2 - y2)), abs((b1 - y1) - (b2 - y2)))
                if not any_diff:
                    zero_delta_pairs += 1
                pair_chroma = chroma_sum / n_px
                max_pair_chroma = max(max_pair_chroma, pair_chroma)
                if pair_chroma > max_chroma_jump:
                    errors.append(
                        f"{prev_name} -> {fp.name}: extreme chroma jump ({pair_chroma:.2f} > {max_chroma_jump:.1f}) indicates single-frame corruption/shader spike"
                    )
                pair_ssim = _compute_windowed_ssim(ref_w, ref_h, prev_lums, cur_lums, block=8)
                min_pair_ssim = min(min_pair_ssim, pair_ssim)
                if pair_ssim < min_consecutive_ssim:
                    errors.append(
                        f"{prev_name} -> {fp.name}: consecutive 8x8 MSSIM {pair_ssim:.4f} < {min_consecutive_ssim:.2f} (single-frame visual corruption spike)"
                    )

        prev_name, prev_img, prev_lums = fp.name, cur_img, cur_lums
        cur_img = None
        cur_lums = None

    prev_img = None
    prev_lums = None
    if decoded_count < 2 or ref_w is None or ref_h is None:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": errors, "metrics": {"frames": decoded_count}}

    if total_pairs > 0 and zero_delta_pairs == total_pairs:
        errors.append(
            f"Frozen/stalled render sequence detected: zero pixel delta across all {total_pairs} consecutive frame pairs"
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "frames": decoded_count,
            "width": ref_w,
            "height": ref_h,
            "min_frame_max_luma": round(min_frame_max_luma, 2),
            "min_consecutive_ssim": round(min_pair_ssim, 5),
            "max_chroma_jump": round(max_pair_chroma, 2),
            "max_magenta_ratio": round(max_magenta_ratio, 4),
            "zero_delta_pairs": zero_delta_pairs,
            "max_live_decoded_frames": min(2, decoded_count),
        },
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(math.ceil(pct * len(sorted_vals)) - 1)))
    return sorted_vals[idx]


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("expected a finite number")
    return number


def audit_frametimes(
    trace_path: Path,
    *,
    target_fps: int = 60,
    max_hitches_gt_33ms: int = 0,
    max_thermal_drift_pct: float = 15.0,
) -> dict[str, Any]:
    if target_fps <= 0:
        return {"valid": False, "errors": [f"target_fps must be > 0 (got {target_fps})"], "metrics": {}}
    ms_vals: list[float] = []
    if trace_path.suffix.lower() == ".json":
        try:
            doc = json.loads(trace_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return {"valid": False, "errors": [f"Invalid frametime JSON: {exc}"], "metrics": {}}
        raw_list = doc.get("frametimes_ms") if isinstance(doc, dict) else doc
        if not isinstance(raw_list, list):
            return {"valid": False, "errors": ["Expected an array of frametimes_ms"], "metrics": {}}
        for x in raw_list:
            if isinstance(x, bool):
                continue
            try:
                val = float(x)
                if math.isfinite(val) and val > 0:
                    ms_vals.append(val)
            except (TypeError, ValueError, OverflowError):
                continue
    else:
        with trace_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                for key in ("MsBetweenPresents", "FrameTime", "frametime_ms", "ms"):
                    if key in row and row[key]:
                        try:
                            val = float(row[key])
                            if math.isfinite(val) and val > 0:
                                ms_vals.append(val)
                        except (TypeError, ValueError):
                            pass
                        break

    if len(ms_vals) < 10:
        return {"valid": False, "errors": [f"Insufficient frametime samples ({len(ms_vals)} < 10)"], "metrics": {}}

    budget_ms = 1000.0 / float(target_fps)
    sorted_ms = sorted(ms_vals)
    p50 = _percentile(sorted_ms, 0.50)
    p95 = _percentile(sorted_ms, 0.95)
    p99 = _percentile(sorted_ms, 0.99)
    p999 = _percentile(sorted_ms, 0.999)
    avg_fps = 1000.0 / statistics.fmean(ms_vals)
    fps_1pct_low = 1000.0 / max(0.001, p99)
    fps_01pct_low = 1000.0 / max(0.001, p999)
    hitches = sum(1 for v in ms_vals if v > 33.33)

    seg = max(1, len(ms_vals) // 5)
    early_mean = statistics.fmean(ms_vals[:seg])
    late_mean = statistics.fmean(ms_vals[-seg:])
    drift_pct = ((late_mean - early_mean) / max(0.001, early_mean)) * 100.0

    errors: list[str] = []
    if p95 > budget_ms * 1.02:
        errors.append(f"P95 frametime {p95:.2f} ms exceeds {target_fps} Hz budget ({budget_ms:.2f} ms)")
    if hitches > max_hitches_gt_33ms:
        errors.append(f"Detected {hitches} PSO/GC hitches > 33.33 ms (budget <= {max_hitches_gt_33ms})")
    if drift_pct > max_thermal_drift_pct:
        errors.append(f"Thermal throttling drift +{drift_pct:.1f}% exceeds <= {max_thermal_drift_pct:.1f}% ceiling")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "samples": len(ms_vals),
            "target_fps": target_fps,
            "budget_ms": round(budget_ms, 2),
            "avg_fps": round(avg_fps, 2),
            "p50_ms": round(p50, 2),
            "p95_ms": round(p95, 2),
            "p99_ms": round(p99, 2),
            "fps_1pct_low": round(fps_1pct_low, 2),
            "fps_01pct_low": round(fps_01pct_low, 2),
            "hitches_gt_33ms": hitches,
            "thermal_drift_pct": round(drift_pct, 2),
        },
    }


def _replay_rows(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not text.strip():
            continue
        try:
            row = json.loads(text, parse_constant=_finite_float, parse_float=_finite_float)
        except ValueError as exc:
            raise ValueError(f"{path.name}:{line}: invalid replay JSON ({exc})") from exc
        if not isinstance(row, dict) or not row:
            raise ValueError(f"{path.name}:{line}: expected a non-empty replay tick object")
        if "tick" in row and (type(row["tick"]) is not int or row["tick"] < 0):
            raise ValueError(f"{path.name}:{line}: expected a non-negative integer tick")
        rows.append(row)
    return rows


def verify_replay_determinism(run_a_path: Path, run_b_path: Path) -> dict[str, Any]:
    try:
        rows_a, rows_b = _replay_rows(run_a_path), _replay_rows(run_b_path)
    except (OSError, ValueError) as exc:
        return {"valid": False, "errors": [str(exc)], "ticks_compared": 0, "first_desync": None}

    errors: list[str] = []
    first_desync: dict[str, Any] | None = None
    if not rows_a and not rows_b:
        errors.append("Empty replay captures: at least one tick is required")
    compared = 0
    for i, (left, right) in enumerate(zip(rows_a, rows_b)):
        compared += 1
        if left != right:
            first_desync = {"index": i, "tick": left.get("tick", i), "run_a": left, "run_b": right}
            errors.append(f"Simulation desync at tick {first_desync['tick']} (row {i})")
            break
    if not errors and len(rows_a) != len(rows_b):
        errors.append(f"Replay tick length mismatch: run_a={len(rows_a)} != run_b={len(rows_b)}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "ticks_compared": compared,
        "first_desync": first_desync,
    }


def _resolve_evidence_path(raw_path: str, manifest_dir: Path, base_dir: Path | None) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p
    if base_dir is not None:
        cand = base_dir / p
        if cand.is_file():
            return cand
    cand_manifest = manifest_dir / p
    if cand_manifest.is_file():
        return cand_manifest
    return Path.cwd() / p


def audit_milestone_gate(
    manifest_path: Path,
    *,
    base_dir: Path | None = None,
    require_grading: bool = False,
    pass_threshold: float | None = None,
    allow_single_family: bool = False,
    expected_reviewer_model: str | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    metrics: dict[str, Any] = {
        "commit_sha": None,
        "checks_total": 0,
        "checks_passed": 0,
        "artifacts_verified": 0,
    }

    def failure(message: str) -> dict[str, Any]:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "verdict": "FAIL", "errors": [message], "metrics": metrics}

    if not manifest_path.is_file():
        return failure(f"Gate manifest not found: {manifest_path}")
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return failure(f"Invalid gate manifest JSON: {exc}")
    if not isinstance(doc, dict):
        return failure("Gate manifest root must be a JSON object")

    commit_sha = doc.get("commit_sha")
    if not isinstance(commit_sha, str) or not commit_sha.strip() or commit_sha.strip().lower() in ("tbd", "unknown", "none", "n/a"):
        errors.append("Missing or placeholder 'commit_sha' (pinned commit SHA required)")
    elif not _PLAYTEST_COMMIT_RE.fullmatch(commit_sha):
        errors.append("Invalid 'commit_sha' (pinned 7-40 hex commit SHA required)")
    else:
        metrics["commit_sha"] = commit_sha

    declared_verdict = doc.get("verdict")
    if declared_verdict is not None and str(declared_verdict).upper() != "PASS":
        errors.append(f"Manifest declares non-PASS verdict '{declared_verdict}' (Default-FAIL enforced)")

    checks = doc.get("checks")
    if not isinstance(checks, list) or len(checks) == 0:
        errors.append("Gate manifest has empty or missing 'checks' array (prose-only summaries are rejected)")
        checks = []

    manifest_dir = manifest_path.resolve().parent
    artifacts_verified = 0
    checks_passed = 0
    attempted_paths: set[Path] = set()

    def _verify_disk_hash(label: str, raw_ap: Any, raw_sha: Any) -> bool:
        nonlocal artifacts_verified
        if not isinstance(raw_ap, str) or not raw_ap.strip():
            errors.append(f"{label}: missing artifact_path")
            return False
        resolved = _resolve_evidence_path(raw_ap.strip(), manifest_dir, base_dir)
        attempted_paths.add(resolved.resolve())
        if not isinstance(raw_sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", raw_sha.strip()):
            errors.append(f"{label}: invalid or missing 64-hex SHA-256 digest for '{raw_ap}'")
            return False
        if not resolved.is_file():
            errors.append(f"{label}: evidence artifact missing on disk: '{raw_ap}'")
            return False
        actual = _sha256_file(resolved)
        if actual.lower() != raw_sha.strip().lower():
            errors.append(
                f"{label}: SHA-256 tamper/drift mismatch on '{raw_ap}' (expected {raw_sha.strip().lower()[:16]}..., got {actual[:16]}...)"
            )
            return False
        artifacts_verified += 1
        return True

    check_paths_by_id: dict[str, str] = {}
    seen_check_ids: set[str] = set()
    duplicate_check_ids: set[str] = set()
    check_paths_by_name: dict[str, str] = {}
    seen_check_names: set[str] = set()
    ambiguous_check_names: set[str] = set()
    pending_coverage_checks: list[tuple[str, Any]] = []

    for idx, chk in enumerate(checks):
        if not isinstance(chk, dict):
            errors.append(f"checks[{idx}]: prose/non-object check entry rejected")
            continue
        cid_raw = chk.get("id")
        cname_raw = chk.get("name")
        identified = any(isinstance(key, str) and key.strip() for key in (cid_raw, cname_raw))
        if not identified:
            errors.append(f"checks[{idx}]: missing non-empty name or id")
        cname = str(cname_raw or cid_raw or f"check_{idx}")
        passed = chk.get("passed")
        exit_code = chk.get("exit_code")
        if passed is not True:
            errors.append(f"check '{cname}': passed={passed!r} (must be boolean true)")
        if isinstance(exit_code, bool) or not isinstance(exit_code, int) or exit_code != 0:
            errors.append(f"check '{cname}': exit_code={exit_code!r} (must be integer 0)")
        if identified and passed is True and type(exit_code) is int and exit_code == 0:
            checks_passed += 1

        chk_ap = chk.get("artifact_path", chk.get("path"))
        chk_ap_clean = chk_ap.strip() if isinstance(chk_ap, str) and chk_ap.strip() else None

        if isinstance(cid_raw, str) and cid_raw.strip():
            cid_clean = cid_raw.strip()
            if cid_clean in seen_check_ids:
                duplicate_check_ids.add(cid_clean)
                errors.append(f"check '{cname}': duplicate check id '{cid_clean}' is prohibited")
            else:
                seen_check_ids.add(cid_clean)
                if chk_ap_clean is not None:
                    check_paths_by_id[cid_clean] = chk_ap_clean
        if isinstance(cname_raw, str) and cname_raw.strip():
            cname_clean = cname_raw.strip()
            if cname_clean in seen_check_names:
                ambiguous_check_names.add(cname_clean)
            else:
                seen_check_names.add(cname_clean)
                if chk_ap_clean is not None:
                    check_paths_by_name[cname_clean] = chk_ap_clean

        has_ap_field = "artifact_path" in chk or "path" in chk
        has_sha_field = "sha256" in chk
        if has_sha_field:
            _verify_disk_hash(f"check '{cname}'", chk_ap, chk.get("sha256"))
        elif has_ap_field:
            pending_coverage_checks.append((f"check '{cname}'", chk_ap))

    ev_hashes = doc.get("evidence_hashes")
    if isinstance(ev_hashes, dict):
        for ap_key, exp_sha in ev_hashes.items():
            key_clean = ap_key.strip()
            if key_clean in duplicate_check_ids:
                errors.append(f"evidence_hashes['{ap_key}']: cannot resolve duplicate check id '{key_clean}'")
                continue
            if key_clean in check_paths_by_id:
                resolved_ap: Any = check_paths_by_id[key_clean]
            elif key_clean in ambiguous_check_names:
                errors.append(
                    f"evidence_hashes['{ap_key}']: ambiguous check name '{key_clean}' matches multiple checks"
                )
                continue
            else:
                resolved_ap = check_paths_by_name.get(key_clean, ap_key)
            _verify_disk_hash(f"evidence_hashes['{ap_key}']", resolved_ap, exp_sha)
    elif isinstance(ev_hashes, list):
        for idx, item in enumerate(ev_hashes):
            if not isinstance(item, dict):
                errors.append(f"evidence_hashes[{idx}]: expected object")
                continue
            raw_ap = item.get("artifact_path", item.get("path"))
            if raw_ap is None:
                ref_id = item.get("id", item.get("check_id", item.get("name")))
                if isinstance(ref_id, str) and ref_id.strip():
                    ref_clean = ref_id.strip()
                    if ref_clean in duplicate_check_ids:
                        errors.append(f"evidence_hashes[{idx}]: cannot resolve duplicate check id '{ref_clean}'")
                        continue
                    if ref_clean in check_paths_by_id:
                        raw_ap = check_paths_by_id[ref_clean]
                    elif ref_clean in ambiguous_check_names:
                        errors.append(
                            f"evidence_hashes[{idx}]: ambiguous check name '{ref_clean}' matches multiple checks"
                        )
                        continue
                    else:
                        raw_ap = check_paths_by_name.get(ref_clean)
            _verify_disk_hash(
                f"evidence_hashes[{idx}]",
                raw_ap,
                item.get("sha256"),
            )
    elif ev_hashes is not None:
        errors.append("evidence_hashes must be an object or list")

    top_artifacts = doc.get("artifacts")
    if isinstance(top_artifacts, list):
        for idx, item in enumerate(top_artifacts):
            if not isinstance(item, dict):
                errors.append(f"artifacts[{idx}]: expected object")
                continue
            _verify_disk_hash(
                f"artifacts[{idx}]",
                item.get("artifact_path", item.get("path")),
                item.get("sha256"),
            )
    elif top_artifacts is not None:
        errors.append("artifacts must be a list")

    for label, raw_ap in pending_coverage_checks:
        if not isinstance(raw_ap, str) or not raw_ap.strip():
            errors.append(f"{label}: missing artifact_path")
            continue
        resolved_norm = _resolve_evidence_path(raw_ap.strip(), manifest_dir, base_dir).resolve()
        if resolved_norm not in attempted_paths:
            _verify_disk_hash(label, raw_ap, None)

    has_grading = "grading_report" in doc and doc["grading_report"] is not None
    if require_grading and not has_grading:
        errors.append("--require-grading failed: milestone gate manifest is missing required 'grading_report'")
    if has_grading:
        gate_artifacts: list[str] = []
        if isinstance(top_artifacts, list):
            for item in top_artifacts:
                if isinstance(item, dict):
                    ap_val = item.get("artifact_path", item.get("path"))
                    if isinstance(ap_val, str) and ap_val.strip():
                        gate_artifacts.append(ap_val.strip())
                elif isinstance(item, str) and item.strip():
                    gate_artifacts.append(item.strip())
        gate_author = doc.get("author_role") if isinstance(doc.get("author_role"), str) else None
        for be in validate_grading_binding(
            doc["grading_report"],
            expected_author_role=gate_author,
            expected_artifacts=gate_artifacts if gate_artifacts else None,
            expected_commit_sha=commit_sha.strip() if isinstance(commit_sha, str) and commit_sha.strip() else None,
            expected_reviewer_model=expected_reviewer_model,
        ):
            errors.append(f"grading_report binding: {be}")
        gr_res = evaluate_grading_report(
            doc["grading_report"],
            pass_threshold=pass_threshold,
            require_cross_family=True,
            allow_single_family=allow_single_family,
            expected_reviewer_model=expected_reviewer_model,
        )
        metrics["grading_report"] = {
            "valid": gr_res.get("valid"),
            "verdict": gr_res.get("verdict"),
            "action": gr_res.get("action"),
            "final_score": gr_res.get("final_score"),
            "cross_family_verified": gr_res.get("cross_family_verified"),
            "trigger_deep_research": gr_res.get("trigger_deep_research"),
        }
        if not gr_res.get("valid"):
            for ge in gr_res.get("errors") or []:
                errors.append(f"grading_report: {ge}")
        elif gr_res.get("action") != "ACCEPT" or gr_res.get("verdict") != "PASS":
            errors.append(
                f"grading_report rejected PASS: action={gr_res.get('action')}, "
                f"final_score={gr_res.get('final_score')}/10, "
                f"trigger_deep_research={gr_res.get('trigger_deep_research')}"
            )

    metrics["checks_total"] = len(checks)
    metrics["checks_passed"] = checks_passed
    metrics["artifacts_verified"] = artifacts_verified

    valid = not errors and checks_passed > 0 and checks_passed == len(checks)
    return {
        "schema_version": SCHEMA_VERSION,
        "valid": valid,
        "verdict": "PASS" if valid else "FAIL",
        "errors": errors,
        "metrics": metrics,
    }


def audit_focus_graph(graph_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    if not graph_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Focus graph not found: {graph_path}"], "metrics": {}}
    try:
        doc = json.loads(graph_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Invalid focus graph JSON: {exc}"], "metrics": {}}

    if not isinstance(doc, dict):
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["Focus graph root must be a JSON object"], "metrics": {}}

    nodes = doc.get("nodes")
    if not isinstance(nodes, dict) or not nodes:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["Focus graph missing non-empty 'nodes' map"], "metrics": {}}

    entry = doc.get("entry")
    if not isinstance(entry, str) or entry not in nodes:
        errors.append(f"Focus graph entry '{entry}' is missing or not in nodes")

    raw_exits = doc.get("exit_nodes")
    if raw_exits is None and isinstance(doc.get("exit"), str):
        raw_exits = [doc["exit"]]
    exit_nodes: list[str] = []
    if not isinstance(raw_exits, list) or not raw_exits:
        errors.append("Focus graph missing non-empty 'exit_nodes' list")
    else:
        for ex in raw_exits:
            if not isinstance(ex, str) or ex not in nodes:
                errors.append(f"Focus graph exit node '{ex}' not found in nodes")
            else:
                exit_nodes.append(ex)

    adj: dict[str, set[str]] = {nid: set() for nid in nodes}
    rev_adj: dict[str, set[str]] = {nid: set() for nid in nodes}
    dangling_edges: list[str] = []

    for nid, spec in nodes.items():
        if isinstance(spec, dict):
            edge_dict = spec.get("edges") if isinstance(spec.get("edges"), dict) else spec
            for direction, target in edge_dict.items():
                if target is None or target == "":
                    continue
                if not isinstance(target, str) or target not in nodes:
                    msg = f"{nid} --({direction})--> {target}"
                    dangling_edges.append(msg)
                    errors.append(f"Dangling focus edge: {msg} (target node does not exist)")
                else:
                    adj[nid].add(target)
                    rev_adj[target].add(nid)
        elif isinstance(spec, list):
            for target in spec:
                if not isinstance(target, str) or target not in nodes:
                    msg = f"{nid} --> {target}"
                    dangling_edges.append(msg)
                    errors.append(f"Dangling focus edge: {msg} (target node does not exist)")
                else:
                    adj[nid].add(target)
                    rev_adj[target].add(nid)

    reachable: set[str] = set()
    if isinstance(entry, str) and entry in nodes:
        q = deque([entry])
        reachable.add(entry)
        while q:
            u = q.popleft()
            for v in adj[u]:
                if v not in reachable:
                    reachable.add(v)
                    q.append(v)

    orphans = sorted(set(nodes.keys()) - reachable)
    if orphans and isinstance(entry, str) and entry in nodes:
        errors.append(f"Unreachable orphan focus node(s) from entry '{entry}': {orphans}")

    can_exit: set[str] = set(exit_nodes)
    rq = deque(exit_nodes)
    while rq:
        v = rq.popleft()
        for u in rev_adj[v]:
            if u not in can_exit:
                can_exit.add(u)
                rq.append(u)

    trapped = sorted(set(nodes.keys()) - can_exit)
    if trapped and exit_nodes:
        errors.append(f"Absorbing focus-trap SCC/dead-end node(s) unable to reach exits {exit_nodes}: {trapped}")

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "node_count": len(nodes),
            "reachable_count": len(reachable),
            "can_exit_count": len(can_exit),
            "orphans": orphans,
            "trapped_nodes": trapped,
            "dangling_edges": dangling_edges,
        },
    }


def _exact_integer(value: Any) -> int | None:
    if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
        return None
    try:
        return int(value)
    except (ValueError, TypeError, OverflowError):
        return None


def _parse_grid_coord(raw: Any) -> tuple[int, int] | None:
    if isinstance(raw, dict):
        for row, col in (("row", "col"), ("r", "c"), ("y", "x")):
            if row in raw and col in raw:
                raw = (raw[row], raw[col])
                break
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        r, c = map(_exact_integer, raw)
        if r is not None and c is not None:
            return r, c
    return None


def audit_pcg_level(pcg_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    if not pcg_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"PCG file not found: {pcg_path}"], "metrics": {}}
    try:
        doc = json.loads(pcg_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Invalid PCG JSON: {exc}"], "metrics": {}}
    if not isinstance(doc, dict):
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["PCG root must be a JSON object"], "metrics": {}}

    grid = doc.get("grid")
    reachable = False
    shortest_path: int | None = None
    rows = cols = walkable_cells = 0

    if not isinstance(grid, list) or not grid or not all(isinstance(r, list) and len(r) > 0 for r in grid):
        errors.append("PCG missing valid non-empty 2D 'grid' (0=walkable, 1=wall)")
    else:
        rows = len(grid)
        cols = len(grid[0])
        if any(len(r) != cols for r in grid):
            errors.append("PCG 'grid' rows have inconsistent lengths")
        else:
            walkable_cells = sum(1 for r in grid for cell in r if cell == 0)
            spawn = _parse_grid_coord(doc.get("spawn"))
            goal = _parse_grid_coord(doc.get("goal"))
            if spawn is None or not (0 <= spawn[0] < rows and 0 <= spawn[1] < cols):
                errors.append(f"Invalid or out-of-bounds spawn coordinate: {doc.get('spawn')!r}")
            elif grid[spawn[0]][spawn[1]] != 0:
                errors.append(f"Spawn {spawn} lies on a wall cell (value={grid[spawn[0]][spawn[1]]})")

            if goal is None or not (0 <= goal[0] < rows and 0 <= goal[1] < cols):
                errors.append(f"Invalid or out-of-bounds goal coordinate: {doc.get('goal')!r}")
            elif grid[goal[0]][goal[1]] != 0:
                errors.append(f"Goal {goal} lies on a wall cell (value={grid[goal[0]][goal[1]]})")

            if not errors and spawn is not None and goal is not None:
                q: deque[tuple[int, int, int]] = deque([(spawn[0], spawn[1], 0)])
                visited: set[tuple[int, int]] = {spawn}
                while q:
                    r, c, d = q.popleft()
                    if (r, c) == goal:
                        reachable = True
                        shortest_path = d
                        break
                    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in visited and grid[nr][nc] == 0:
                            visited.add((nr, nc))
                            q.append((nr, nc, d + 1))
                if not reachable:
                    errors.append(f"PCG unsolvable: no 4-neighbor walkable path from spawn {spawn} to goal {goal}")

    corridor_w = doc.get("corridor_width", doc.get("min_corridor_width"))
    agent_r = doc.get("agent_radius")
    if corridor_w is not None and agent_r is not None:
        try:
            if isinstance(corridor_w, bool) or isinstance(agent_r, bool):
                raise ValueError("boolean not allowed")
            cw = float(corridor_w)
            ar = float(agent_r)
            if not (math.isfinite(cw) and math.isfinite(ar)):
                raise ValueError("non-finite")
        except (TypeError, ValueError):
            errors.append(f"Invalid corridor_width={corridor_w!r} or agent_radius={agent_r!r} (must be finite numbers)")
        else:
            if ar <= 0:
                errors.append(f"agent_radius must be > 0 (got {ar})")
            elif cw < 2.0 * ar:
                errors.append(
                    f"Corridor clearance violation: corridor_width={cw} < 2 * agent_radius ({2.0 * ar})"
                )

    active_att = doc.get("active_attackers")
    tok_cap = doc.get("token_cap", doc.get("aggression_token_cap"))
    if active_att is not None or tok_cap is not None:
        if active_att is None or tok_cap is None:
            errors.append("Both active_attackers and token_cap must be specified together")
        else:
            aa, tc = _exact_integer(active_att), _exact_integer(tok_cap)
            if aa is None or tc is None:
                errors.append("active_attackers and token_cap must be integers")
            elif tc <= 0:
                errors.append(f"token_cap must be > 0 (got {tc})")
            elif aa < 0:
                errors.append(f"active_attackers must be >= 0 (got {aa})")
            elif aa > tc:
                errors.append(f"Aggression-token cap breached: active_attackers={aa} > token_cap={tc}")

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "rows": rows,
            "cols": cols,
            "walkable_cells": walkable_cells,
            "reachable": reachable,
            "shortest_path_steps": shortest_path,
            "corridor_width": corridor_w,
            "agent_radius": agent_r,
            "active_attackers": active_att,
            "token_cap": tok_cap,
        },
    }


def audit_netcode_trace(trace_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    if not trace_path.is_file():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Netcode trace not found: {trace_path}"], "metrics": {}}
    try:
        doc = json.loads(trace_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Invalid netcode trace JSON: {exc}"], "metrics": {}}
    if not isinstance(doc, dict):
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": ["Netcode trace root must be a JSON object"], "metrics": {}}

    metrics: dict[str, Any] = {}
    checked_any = False

    if "input_to_ack_ms" in doc and doc["input_to_ack_ms"] is not None:
        checked_any = True
        raw_ack = doc["input_to_ack_ms"]
        if isinstance(raw_ack, list):
            vals = [float(x) for x in raw_ack if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))]
            if not vals or len(vals) != len(raw_ack):
                errors.append("input_to_ack_ms list contains invalid or empty values")
            else:
                max_ack = max(vals)
                metrics["input_to_ack_ms"] = max_ack
                if min(vals) < 0.0:
                    errors.append(f"Negative input_to_ack_ms detected ({min(vals)})")
                if max_ack > 50.0:
                    errors.append(f"Flash & Beep latency violation: input_to_ack_ms={max_ack} > 50.0 ms ceiling")
        else:
            try:
                ack = float(raw_ack)
                if isinstance(raw_ack, bool) or not math.isfinite(ack) or ack < 0.0:
                    raise ValueError("invalid")
                metrics["input_to_ack_ms"] = ack
                if ack > 50.0:
                    errors.append(f"Flash & Beep latency violation: input_to_ack_ms={ack} > 50.0 ms ceiling")
            except (TypeError, ValueError):
                errors.append(f"Invalid input_to_ack_ms: {raw_ack!r}")

    if "sv_maxunlag_ms" in doc and doc["sv_maxunlag_ms"] is not None:
        checked_any = True
        raw_unlag = doc["sv_maxunlag_ms"]
        try:
            unlag = float(raw_unlag)
            if isinstance(raw_unlag, bool) or not math.isfinite(unlag) or unlag < 0.0:
                raise ValueError("invalid")
            metrics["sv_maxunlag_ms"] = unlag
            if unlag > 200.0:
                errors.append(f"Lag-compensation anti-abuse violation: sv_maxunlag_ms={unlag} > 200.0 ms ceiling")
        except (TypeError, ValueError):
            errors.append(f"Invalid sv_maxunlag_ms: {raw_unlag!r}")

    if "replay_hashes" in doc and doc["replay_hashes"] is not None:
        checked_any = True
        hashes = doc["replay_hashes"]
        if not _is_nonempty_str_list(hashes):
            errors.append("replay_hashes must be a non-empty list of state digests")
        else:
            unique_hashes = sorted(set(hashes))
            metrics["replay_hash_count"] = len(hashes)
            metrics["unique_replay_hashes"] = len(unique_hashes)
            if len(unique_hashes) != 1:
                errors.append(
                    f"Determinism/rollback desync detected: {len(unique_hashes)} divergent replay_hashes ({unique_hashes[:4]})"
                )

    for key_3cs, lo_v, hi_v, desc_3cs in (
        ("coyote_ms", 80.0, 120.0, "studio [80, 120] ms forgiveness window"),
        ("jump_buffer_ms", 100.0, 150.0, "studio [100, 150] ms buffer window"),
        ("hitstop_ms", 0.0, 200.0, "studio [0, 200] ms hitstop range"),
    ):
        if key_3cs in doc and doc[key_3cs] is not None:
            raw_v = doc[key_3cs]
            try:
                if isinstance(raw_v, bool):
                    raise ValueError("bool")
                v = float(raw_v)
                if not math.isfinite(v):
                    raise ValueError("non-finite")
            except (TypeError, ValueError):
                errors.append(f"Invalid {key_3cs}={raw_v!r} (must be finite number)")
            else:
                metrics[key_3cs] = v
                if not (lo_v <= v <= hi_v):
                    errors.append(f"{key_3cs}={v} outside {desc_3cs}")

    if not checked_any:
        errors.append("Netcode trace contains none of required metrics (input_to_ack_ms, sv_maxunlag_ms, replay_hashes)")

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": metrics,
    }


PLAYTESTER_PERSONAS: dict[str, dict[str, str]] = {
    "playtester_genre_savant": {
        "competency_tier": "expert_mastery",
        "information_stance": "omniscient_mechanics",
    },
    "playtester_casual_newcomer": {
        "competency_tier": "novice_ftue",
        "information_stance": "blind_ftue",
    },
    "playtester_chaos_breaker": {
        "competency_tier": "adversarial_exploiter",
        "information_stance": "greybox_adversarial",
    },
    "playtester_story_explorer": {
        "competency_tier": "mid_narrative_explorer",
        "information_stance": "world_immersed",
    },
    "playtester_accessibility_ergonomist": {
        "competency_tier": "adaptive_constrained",
        "information_stance": "normative_ergonomic",
    },
}

_PLAYTEST_VERDICTS = frozenset({"FAIL", "HOLD", "PASS"})
_PLAYTEST_SEVERITIES = frozenset({"S0", "S1", "S2", "S3"})
_PLAYTEST_PRIORITIES = frozenset({"P0", "P1", "P2", "P3"})
_PLAYTEST_EVIDENCE_TYPES = frozenset({
    "deterministic_cli",
    "code_data_audit",
    "replay_trace",
    "synthetic_persona_heuristic",
})
_PLAYTEST_FINDING_STATUSES = frozenset({"open", "mitigated", "verified_closed"})
_PLAYTEST_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_PLAYTEST_MILESTONE_RE = re.compile(r"^M[0-7]$")
_PLAYTEST_PLACEHOLDER_GENRES = frozenset({"tbd", "<tbd>", "todo", "<todo>", "none", "n/a", "unknown", "placeholder"})
_PLAYTEST_PLACEHOLDER_PREFIX_RE = re.compile(r"^(?:tbd|todo|placeholder)(?:\b|[\s:—\-/])", re.IGNORECASE)
_PLAYTEST_SESSION_KEYS = frozenset({
    "schema_version",
    "persona_id",
    "competency_tier",
    "information_stance",
    "genre_context",
    "commit_sha",
    "build_id",
    "milestone",
    "reviewer_role_id",
    "mechanics_audited",
    "genre_benchmarks",
    "spoiler_docs_consulted",
    "constraints_tested",
    "findings",
    "open_items",
    "grading_report",
    "verdict",
})
_PLAYTEST_PANEL_KEYS = frozenset({
    "schema_version",
    "panel_id",
    "genre_context",
    "commit_sha",
    "milestone",
    "reviewer_role_id",
    "sessions",
    "open_items",
    "grading_report",
    "verdict",
})
_PLAYTEST_FINDING_KEYS = frozenset({
    "id",
    "title",
    "severity",
    "priority",
    "category",
    "evidence_type",
    "repro_or_evidence",
    "affected_mechanic",
    "owner_role",
    "status",
})


def _is_placeholder_text(val: str) -> bool:
    s = val.strip()
    if not s:
        return True
    low = s.lower()
    if low in _PLAYTEST_PLACEHOLDER_GENRES:
        return True
    if s.startswith("<") and s.endswith(">"):
        return True
    return bool(_PLAYTEST_PLACEHOLDER_PREFIX_RE.match(s))


def _normalize_genre(val: str) -> str:
    return " ".join(val.split()).lower()


def _is_nonempty_str_list(val: Any, *, reject_placeholders: bool = False) -> bool:
    if not isinstance(val, list) or len(val) == 0:
        return False
    for x in val:
        if not isinstance(x, str) or not x.strip():
            return False
        if reject_placeholders and _is_placeholder_text(x):
            return False
    return True


def _validate_playtest_session(
    doc: Any, prefix: str, *, pass_threshold: float | None = None,
    allow_single_family: bool = False, expected_reviewer_model: str | None = None,
) -> tuple[list[str], dict[str, Any]]:
    errors: list[str] = []
    stats: dict[str, Any] = {
        "persona_id": None,
        "verdict": "FAIL",
        "findings_total": 0,
        "open_blockers": 0,
        "finding_ids": [],
    }
    if not isinstance(doc, dict):
        return [f"{prefix}: session must be a JSON object"], stats

    extra_keys = sorted(set(doc.keys()) - _PLAYTEST_SESSION_KEYS)
    if extra_keys:
        errors.append(f"{prefix}: unexpected session field(s): {extra_keys}")

    if doc.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"{prefix}: schema_version must be '{SCHEMA_VERSION}' (got {doc.get('schema_version')!r})")

    persona = doc.get("persona_id")
    if not isinstance(persona, str) or persona not in PLAYTESTER_PERSONAS:
        errors.append(
            f"{prefix}: invalid persona_id {persona!r} (expected one of {sorted(PLAYTESTER_PERSONAS)})"
        )
    else:
        stats["persona_id"] = persona
        expected_spec = PLAYTESTER_PERSONAS[persona]
        if doc.get("competency_tier") != expected_spec["competency_tier"]:
            errors.append(
                f"{prefix}: {persona} requires competency_tier={expected_spec['competency_tier']!r} "
                f"(got {doc.get('competency_tier')!r})"
            )
        if doc.get("information_stance") != expected_spec["information_stance"]:
            errors.append(
                f"{prefix}: {persona} requires information_stance={expected_spec['information_stance']!r} "
                f"(got {doc.get('information_stance')!r})"
            )

    genre_ctx = doc.get("genre_context")
    if (
        not isinstance(genre_ctx, str)
        or len(genre_ctx.strip()) < 3
        or _is_placeholder_text(genre_ctx)
    ):
        errors.append(f"{prefix}: genre_context must specify a concrete target genre (got {genre_ctx!r})")

    commit_sha = doc.get("commit_sha")
    if not isinstance(commit_sha, str) or not _PLAYTEST_COMMIT_RE.match(commit_sha):
        errors.append(f"{prefix}: commit_sha must be a 7-40 hex commit SHA without whitespace (got {commit_sha!r})")

    if "build_id" in doc:
        if not isinstance(doc["build_id"], str) or not doc["build_id"].strip():
            errors.append(f"{prefix}: build_id must be a non-empty string (got {doc['build_id']!r})")

    if "milestone" in doc:
        if not isinstance(doc["milestone"], str) or not _PLAYTEST_MILESTONE_RE.match(doc["milestone"]):
            errors.append(f"{prefix}: invalid milestone {doc['milestone']!r} (expected M0-M7)")

    if "reviewer_role_id" in doc:
        if doc["reviewer_role_id"] != "qa_lead":
            errors.append(f"{prefix}: reviewer_role_id must be 'qa_lead' (got {doc['reviewer_role_id']!r})")

    if not _is_nonempty_str_list(doc.get("mechanics_audited"), reject_placeholders=True):
        errors.append(f"{prefix}: mechanics_audited must be a non-empty list of concrete mechanic/system names")

    open_items = doc.get("open_items")
    if (
        not isinstance(open_items, list)
        or not all(isinstance(x, str) and bool(x.strip()) and not _is_placeholder_text(x) for x in open_items)
    ):
        errors.append(f"{prefix}: open_items must be a list of non-empty concrete strings")

    for opt_list_field in ("genre_benchmarks", "spoiler_docs_consulted", "constraints_tested"):
        if opt_list_field in doc:
            raw_opt = doc[opt_list_field]
            if not isinstance(raw_opt, list) or not all(isinstance(x, str) and bool(x.strip()) for x in raw_opt):
                errors.append(f"{prefix}: {opt_list_field} must be a list of non-empty strings")

    if persona == "playtester_genre_savant":
        if not _is_nonempty_str_list(doc.get("genre_benchmarks"), reject_placeholders=True):
            errors.append(
                f"{prefix}: playtester_genre_savant must declare non-empty concrete genre_benchmarks for the target genre"
            )
    elif persona == "playtester_casual_newcomer":
        spoilers = doc.get("spoiler_docs_consulted")
        if not isinstance(spoilers, list):
            errors.append(
                f"{prefix}: playtester_casual_newcomer must attest spoiler_docs_consulted as [] (blind FTUE)"
            )
        elif len(spoilers) > 0:
            errors.append(
                f"{prefix}: blind FTUE contamination — playtester_casual_newcomer consulted spoiler_docs_consulted={spoilers!r}"
            )
    elif persona == "playtester_accessibility_ergonomist":
        if not _is_nonempty_str_list(doc.get("constraints_tested"), reject_placeholders=True):
            errors.append(
                f"{prefix}: playtester_accessibility_ergonomist must declare non-empty concrete constraints_tested"
            )

    findings = doc.get("findings")
    open_blockers = 0
    if not isinstance(findings, list):
        errors.append(f"{prefix}: findings must be a list")
    else:
        seen_finding_ids: set[str] = set()
        for idx, fobj in enumerate(findings):
            flabel = f"{prefix}.findings[{idx}]"
            if not isinstance(fobj, dict):
                errors.append(f"{flabel}: expected object")
                continue
            f_extra = sorted(set(fobj.keys()) - _PLAYTEST_FINDING_KEYS)
            if f_extra:
                errors.append(f"{flabel}: unexpected finding field(s): {f_extra}")
            fid = fobj.get("id")
            if not isinstance(fid, str) or not fid.strip():
                errors.append(f"{flabel}: missing non-empty id")
            elif fid.strip() in seen_finding_ids:
                errors.append(f"{flabel}: duplicate finding id '{fid.strip()}'")
            else:
                seen_finding_ids.add(fid.strip())
                stats["finding_ids"].append(fid.strip())
            if not isinstance(fobj.get("title"), str) or not fobj["title"].strip():
                errors.append(f"{flabel}: missing non-empty title")
            for opt_str_field in ("category", "affected_mechanic", "owner_role"):
                if opt_str_field in fobj:
                    if not isinstance(fobj[opt_str_field], str) or not fobj[opt_str_field].strip():
                        errors.append(f"{flabel}: invalid {opt_str_field} {fobj[opt_str_field]!r}")
            sev = fobj.get("severity")
            if not isinstance(sev, str) or sev not in _PLAYTEST_SEVERITIES:
                errors.append(f"{flabel}: invalid severity {sev!r} (expected S0-S3)")
            pri = fobj.get("priority")
            if not isinstance(pri, str) or pri not in _PLAYTEST_PRIORITIES:
                errors.append(f"{flabel}: invalid priority {pri!r} (expected P0-P3)")
            ev_type = fobj.get("evidence_type")
            if not isinstance(ev_type, str) or ev_type not in _PLAYTEST_EVIDENCE_TYPES:
                if isinstance(ev_type, str) and "human" in ev_type.lower():
                    errors.append(
                        f"{flabel}: synthetic playtester cannot emit evidence_type={ev_type!r} (must never forge human participant data)"
                    )
                else:
                    errors.append(
                        f"{flabel}: invalid evidence_type {ev_type!r} (expected one of {sorted(_PLAYTEST_EVIDENCE_TYPES)})"
                    )
            if not isinstance(fobj.get("repro_or_evidence"), str) or not fobj["repro_or_evidence"].strip():
                errors.append(f"{flabel}: missing non-empty repro_or_evidence")
            status = fobj.get("status")
            if not isinstance(status, str) or status not in _PLAYTEST_FINDING_STATUSES:
                errors.append(f"{flabel}: invalid status {status!r} (expected open|mitigated|verified_closed)")
            if sev in ("S0", "S1") and status != "verified_closed":
                open_blockers += 1
        stats["findings_total"] = len(findings)
        stats["open_blockers"] = open_blockers

    verdict = doc.get("verdict")
    if not isinstance(verdict, str) or verdict not in _PLAYTEST_VERDICTS:
        errors.append(f"{prefix}: verdict must be FAIL, HOLD, or PASS (got {verdict!r})")
    else:
        stats["verdict"] = verdict
        if verdict == "PASS":
            if open_blockers > 0:
                errors.append(
                    f"{prefix}: Default-FAIL violation — verdict='PASS' prohibited with {open_blockers} unclosed S0/S1 blocker(s)"
                )
            if isinstance(open_items, list) and len(open_items) == 0:
                errors.append(
                    f"{prefix}: synthetic persona honesty violation — verdict='PASS' requires non-empty open_items recording unverified human/hardware gaps"
                )

    if doc.get("grading_report") is not None:
        sess_sha = doc.get("commit_sha") if isinstance(doc.get("commit_sha"), str) else None
        sess_author = doc.get("author_role") if isinstance(doc.get("author_role"), str) else None
        for be in validate_grading_binding(
            doc["grading_report"],
            expected_author_role=sess_author,
            expected_commit_sha=sess_sha,
            expected_reviewer_model=expected_reviewer_model,
        ):
            errors.append(f"{prefix}.grading_report binding: {be}")
        gr_res = evaluate_grading_report(
            doc["grading_report"],
            pass_threshold=pass_threshold,
            require_cross_family=(verdict == "PASS"),
            allow_single_family=allow_single_family,
            expected_reviewer_model=expected_reviewer_model,
        )
        if not gr_res.get("valid"):
            for ge in gr_res.get("errors") or []:
                errors.append(f"{prefix}.grading_report: {ge}")
        elif verdict == "PASS" and (gr_res.get("action") != "ACCEPT" or gr_res.get("verdict") != "PASS"):
            errors.append(
                f"{prefix}.grading_report blocks PASS: action={gr_res.get('action')}, "
                f"final_score={gr_res.get('final_score')}/10"
            )

    return errors, stats


def audit_playtest_report(
    report_path: Path,
    *,
    require_full_panel: bool = False,
    require_pass: bool = False,
    require_grading: bool = False,
    pass_threshold: float | None = None,
    allow_single_family: bool = False,
    expected_reviewer_model: str | None = None,
) -> dict[str, Any]:
    errors: list[str] = []

    def failure(message: str) -> dict[str, Any]:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "verdict": "FAIL", "errors": [message], "metrics": {}}

    if not report_path.is_file():
        return failure(f"Playtest report not found: {report_path}")
    try:
        doc = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return failure(f"Invalid playtest JSON: {exc}")
    if not isinstance(doc, dict):
        return failure("Playtest report root must be a JSON object")

    is_panel = "sessions" in doc
    if require_full_panel and not is_panel:
        errors.append("--require-full-panel requires a playtest panel bundle containing 'sessions' for all 5 personas")

    def validate_session(session: Any, prefix: str) -> tuple[list[str], dict[str, Any]]:
        return _validate_playtest_session(
            session, prefix, pass_threshold=pass_threshold, allow_single_family=allow_single_family,
            expected_reviewer_model=expected_reviewer_model,
        )

    if not is_panel:
        sess_errs, stats = validate_session(doc, "session")
        errors.extend(sess_errs)
        raw_verdict = doc.get("verdict")
        if require_grading and doc.get("grading_report") is None:
            errors.append("--require-grading failed: playtest session is missing required 'grading_report'")
        if require_pass and raw_verdict != "PASS":
            errors.append(f"--require-pass failed: session verdict is {raw_verdict!r}")
        valid = len(errors) == 0
        return {
            "schema_version": SCHEMA_VERSION,
            "valid": valid,
            "verdict": raw_verdict if (valid and raw_verdict in _PLAYTEST_VERDICTS) else "FAIL",
            "errors": errors,
            "metrics": {
                "mode": "single_session",
                "personas_present": [stats["persona_id"]] if stats["persona_id"] else [],
                "findings_total": stats["findings_total"],
                "open_blockers": stats["open_blockers"],
            },
        }

    extra_panel_keys = sorted(set(doc.keys()) - _PLAYTEST_PANEL_KEYS)
    if extra_panel_keys:
        errors.append(f"panel: unexpected field(s): {extra_panel_keys}")
    if doc.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"panel: schema_version must be '{SCHEMA_VERSION}' (got {doc.get('schema_version')!r})")
    if not isinstance(doc.get("panel_id"), str) or not doc["panel_id"].strip():
        errors.append("panel: missing non-empty panel_id")
    panel_genre = doc.get("genre_context")
    if (
        not isinstance(panel_genre, str)
        or len(panel_genre.strip()) < 3
        or _is_placeholder_text(panel_genre)
    ):
        errors.append(f"panel: genre_context must specify a concrete target genre (got {panel_genre!r})")
    panel_sha = doc.get("commit_sha")
    if not isinstance(panel_sha, str) or not _PLAYTEST_COMMIT_RE.match(panel_sha):
        errors.append(f"panel: commit_sha must be a 7-40 hex commit SHA without whitespace (got {panel_sha!r})")
    if doc.get("reviewer_role_id") != "qa_lead":
        errors.append(f"panel: reviewer_role_id must be 'qa_lead' (got {doc.get('reviewer_role_id')!r})")
    if "milestone" in doc:
        if not isinstance(doc["milestone"], str) or not _PLAYTEST_MILESTONE_RE.match(doc["milestone"]):
            errors.append(f"panel: invalid milestone {doc['milestone']!r} (expected M0-M7)")
    if "open_items" in doc:
        if (
            not isinstance(doc["open_items"], list)
            or not all(isinstance(x, str) and bool(x.strip()) and not _is_placeholder_text(x) for x in doc["open_items"])
        ):
            errors.append("panel: open_items must be a list of non-empty concrete strings")

    sessions = doc.get("sessions")
    personas_seen: list[str] = []
    total_findings = 0
    total_open_blockers = 0
    non_pass_sessions: list[str] = []
    panel_finding_owners: dict[str, str] = {}

    if not isinstance(sessions, list) or len(sessions) == 0:
        errors.append("panel: sessions must be a non-empty list")
    else:
        seen_set: set[str] = set()
        for idx, sess in enumerate(sessions):
            s_errs, s_stats = validate_session(sess, f"sessions[{idx}]")
            errors.extend(s_errs)
            pid = s_stats["persona_id"]
            sess_label = pid or f"sessions[{idx}]"
            if pid:
                if pid in seen_set:
                    errors.append(f"panel: duplicate playtester persona '{pid}' in sessions")
                else:
                    seen_set.add(pid)
                    personas_seen.append(pid)
            for fid in s_stats["finding_ids"]:
                if fid in panel_finding_owners:
                    errors.append(
                        f"panel: duplicate finding id '{fid}' across sessions ({panel_finding_owners[fid]} and {sess_label})"
                    )
                else:
                    panel_finding_owners[fid] = sess_label
            if isinstance(sess, dict) and isinstance(panel_sha, str) and _PLAYTEST_COMMIT_RE.match(panel_sha):
                sess_sha = sess.get("commit_sha")
                if isinstance(sess_sha, str) and _PLAYTEST_COMMIT_RE.match(sess_sha) and sess_sha.lower() != panel_sha.lower():
                    errors.append(
                        f"sessions[{idx}]: commit_sha {sess_sha!r} != panel commit_sha {panel_sha!r}"
                    )
            if isinstance(sess, dict) and isinstance(panel_genre, str) and len(panel_genre.strip()) >= 3 and not _is_placeholder_text(panel_genre):
                sg = sess.get("genre_context")
                if isinstance(sg, str) and _normalize_genre(sg) != _normalize_genre(panel_genre):
                    errors.append(
                        f"sessions[{idx}]: genre_context {sg!r} != panel genre_context {panel_genre!r}"
                    )
            total_findings += s_stats["findings_total"]
            total_open_blockers += s_stats["open_blockers"]
            if s_stats["verdict"] != "PASS":
                non_pass_sessions.append(sess_label)

    missing_personas = sorted(set(PLAYTESTER_PERSONAS.keys()) - set(personas_seen))
    if require_full_panel and missing_personas:
        errors.append(f"panel: missing required playtester persona(s): {missing_personas}")

    panel_verdict = doc.get("verdict")
    if not isinstance(panel_verdict, str) or panel_verdict not in _PLAYTEST_VERDICTS:
        errors.append(f"panel: verdict must be FAIL, HOLD, or PASS (got {panel_verdict!r})")
    elif panel_verdict == "PASS":
        if total_open_blockers > 0:
            errors.append(
                f"panel: Default-FAIL violation — panel verdict='PASS' prohibited with {total_open_blockers} unclosed S0/S1 blocker(s)"
            )
        if non_pass_sessions:
            errors.append(
                f"panel: Default-FAIL violation — panel verdict='PASS' prohibited while session(s) did not pass: {non_pass_sessions}"
            )

    has_panel_grading = "grading_report" in doc and doc["grading_report"] is not None
    if require_grading and not has_panel_grading:
        errors.append("--require-grading failed: playtest panel is missing required 'grading_report'")
    if has_panel_grading:
        panel_author = doc.get("author_role") if isinstance(doc.get("author_role"), str) else None
        for be in validate_grading_binding(
            doc["grading_report"],
            expected_author_role=panel_author,
            expected_commit_sha=panel_sha if isinstance(panel_sha, str) else None,
            expected_reviewer_model=expected_reviewer_model,
        ):
            errors.append(f"panel.grading_report binding: {be}")
        gr_res = evaluate_grading_report(
            doc["grading_report"],
            pass_threshold=pass_threshold,
            require_cross_family=(panel_verdict == "PASS"),
            allow_single_family=allow_single_family,
            expected_reviewer_model=expected_reviewer_model,
        )
        if not gr_res.get("valid"):
            for ge in gr_res.get("errors") or []:
                errors.append(f"panel.grading_report: {ge}")
        elif panel_verdict == "PASS" and (gr_res.get("action") != "ACCEPT" or gr_res.get("verdict") != "PASS"):
            errors.append(
                f"panel.grading_report blocks PASS: action={gr_res.get('action')}, "
                f"final_score={gr_res.get('final_score')}/10"
            )

    if require_pass and panel_verdict != "PASS":
        errors.append(f"--require-pass failed: panel verdict is {panel_verdict!r}")

    valid = len(errors) == 0
    final_verdict = panel_verdict if (valid and panel_verdict in _PLAYTEST_VERDICTS) else "FAIL"
    return {
        "schema_version": SCHEMA_VERSION,
        "valid": valid,
        "verdict": final_verdict,
        "errors": errors,
        "metrics": {
            "mode": "panel",
            "personas_present": sorted(personas_seen),
            "missing_personas": missing_personas,
            "full_panel_complete": len(missing_personas) == 0,
            "findings_total": total_findings,
            "open_blockers": total_open_blockers,
        },
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="engine_qa_pipeline.py", description="Engine QA harness, frame-diff, PresentMon & determinism CLI.")
    sub = p.add_subparsers(dest="command", required=True)

    vg = sub.add_parser("verify-godot", help="Audit Godot 4.7+ project scenes, res:// links & colliders.")
    vg.add_argument("project_dir", type=Path)

    vu = sub.add_parser("verify-unity", help="Audit Unity 6 ProjectSettings, pinned packages & .meta sidecars.")
    vu.add_argument("project_dir", type=Path)

    vue = sub.add_parser("verify-unreal", help="Audit Unreal Engine 5 .uproject, Config/*.ini & C++ modules.")
    vue.add_argument("project_dir", type=Path)

    vw = sub.add_parser("verify-web", help="Audit Three.js / TypeScript / Vite / WebGL2 / WebGPU project structure & strict config.")
    vw.add_argument("project_dir", type=Path)

    vc = sub.add_parser("verify-custom", help="Audit self-made / custom engine build files & engine_manifest.json contract.")
    vc.add_argument("project_dir", type=Path)

    df = sub.add_parser("diff-frames", help="Compare candidate PNG/P6 PPM render against M0 reference PNG/P6 PPM.")
    df.add_argument("reference_png", type=Path)
    df.add_argument("candidate_png", type=Path)
    df.add_argument("--min-psnr", type=_finite_float, default=30.0)
    df.add_argument("--min-ssim", type=_finite_float, default=0.92)
    df.add_argument("--max-changed-pct", type=_finite_float, default=5.0)

    aseq = sub.add_parser("audit-sequence", help="Audit sorted PNG/PPM frames dir for black/frozen renders and corruption/magenta spikes.")
    aseq.add_argument("frames_dir", type=Path)
    aseq.add_argument("--min-luma", type=_finite_float, default=5.0)
    aseq.add_argument("--min-ssim", type=_finite_float, default=0.85)
    aseq.add_argument("--max-chroma-jump", type=_finite_float, default=40.0)

    af = sub.add_parser("audit-frametimes", help="Audit PresentMon CSV or JSON frametime trace.")
    af.add_argument("trace_path", type=Path)
    af.add_argument("--target-fps", type=int, default=60)
    af.add_argument("--max-hitches", type=int, default=0)
    af.add_argument("--max-thermal-drift-pct", type=_finite_float, default=15.0)

    vr = sub.add_parser("verify-replay", help="Verify tick-by-tick replay determinism across two JSONL traces.")
    vr.add_argument("run_a", type=Path)
    vr.add_argument("run_b", type=Path)

    ag = sub.add_parser("audit-gate", help="Validate Default-FAIL milestone gate JSON with on-disk SHA-256 verification.")
    ag.add_argument("manifest", type=Path)
    ag.add_argument("--base-dir", type=Path, default=None)
    ag.add_argument("--require-grading", action="store_true", help="Require an attached market-calibrated grading_report with cross-family ACCEPT.")
    ag.add_argument("--pass-threshold", type=_finite_float, default=None, help="Override grading_report pass threshold in [8.5, 10.0].")
    ag.add_argument("--allow-single-family", action="store_true", help="Explicitly allow attested single-family review for grading_report.")
    ag.add_argument("--expected-reviewer-model", default=None, help="Verify grading_report reviewer_model matches runtime reviewer model.")

    afg = sub.add_parser("audit-focus-graph", help="Verify UI focus graph via forward/reverse BFS (orphans, dangling edges, traps).")
    afg.add_argument("graph_json", type=Path)

    apcg = sub.add_parser("audit-pcg", help="Verify PCG grid 4-neighbor BFS spawn->goal, corridor clearance & aggression token cap.")
    apcg.add_argument("pcg_json", type=Path)

    anet = sub.add_parser("audit-netcode", help="Verify Flash & Beep <=50ms ack, sv_maxunlag <=200ms, replay consensus & 3Cs trace.")
    anet.add_argument("trace_json", type=Path)

    aplay = sub.add_parser("audit-playtest", help="Validate Default-FAIL playtester session or 5-persona panel JSON report.")
    aplay.add_argument("report_json", type=Path)
    aplay.add_argument("--require-full-panel", action="store_true", help="Require all 5 canonical playtester personas in a panel bundle.")
    aplay.add_argument("--require-pass", action="store_true", help="Fail unless audited session/panel verdict is PASS.")
    aplay.add_argument("--require-grading", action="store_true", help="Require an attached market-calibrated grading_report with cross-family ACCEPT.")
    aplay.add_argument("--pass-threshold", type=_finite_float, default=None, help="Override grading_report pass threshold in [8.5, 10.0].")
    aplay.add_argument("--allow-single-family", action="store_true", help="Explicitly allow attested single-family review for grading_report.")
    aplay.add_argument("--expected-reviewer-model", default=None, help="Verify grading_report reviewer_model matches runtime reviewer model.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "verify-godot":
        res = verify_godot_project(args.project_dir)
    elif args.command == "verify-unity":
        res = verify_unity_project(args.project_dir)
    elif args.command == "verify-unreal":
        res = verify_unreal_project(args.project_dir)
    elif args.command == "verify-web":
        res = verify_web_project(args.project_dir)
    elif args.command == "verify-custom":
        res = verify_custom_project(args.project_dir)
    elif args.command == "diff-frames":
        res = diff_frames(
            args.reference_png,
            args.candidate_png,
            min_psnr_db=args.min_psnr,
            min_ssim=args.min_ssim,
            max_changed_pct=args.max_changed_pct,
        )
    elif args.command == "audit-sequence":
        res = audit_frame_sequence(
            args.frames_dir,
            min_max_luma=args.min_luma,
            min_consecutive_ssim=args.min_ssim,
            max_chroma_jump=args.max_chroma_jump,
        )
    elif args.command == "audit-frametimes":
        res = audit_frametimes(
            args.trace_path,
            target_fps=args.target_fps,
            max_hitches_gt_33ms=args.max_hitches,
            max_thermal_drift_pct=args.max_thermal_drift_pct,
        )
    elif args.command == "verify-replay":
        res = verify_replay_determinism(args.run_a, args.run_b)
    elif args.command == "audit-gate":
        res = audit_milestone_gate(
            args.manifest,
            base_dir=args.base_dir,
            require_grading=bool(args.require_grading),
            pass_threshold=args.pass_threshold,
            allow_single_family=bool(args.allow_single_family),
            expected_reviewer_model=args.expected_reviewer_model,
        )
    elif args.command == "audit-focus-graph":
        res = audit_focus_graph(args.graph_json)
    elif args.command == "audit-pcg":
        res = audit_pcg_level(args.pcg_json)
    elif args.command == "audit-netcode":
        res = audit_netcode_trace(args.trace_json)
    elif args.command == "audit-playtest":
        res = audit_playtest_report(
            args.report_json,
            require_full_panel=args.require_full_panel,
            require_pass=args.require_pass,
            require_grading=bool(args.require_grading),
            pass_threshold=args.pass_threshold,
            allow_single_family=bool(args.allow_single_family),
            expected_reviewer_model=args.expected_reviewer_model,
        )
    else:
        return 2
    print(json.dumps(res, indent=2))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
