from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _collect_scene_nodes_and_files(
    nodes: list[Any],
    *,
    named_nodes: list[str],
    subject_nodes: list[str],
    file_refs: list[str],
) -> None:
    for item in nodes:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        ntype = str(item.get("type") or "")
        if isinstance(name, str) and name.strip():
            named_nodes.append(name)
            if ntype in ("mesh", "asset", "node", "text", "path") and name != "floor":
                subject_nodes.append(name)
        if isinstance(item.get("file"), str) and item["file"].strip():
            file_refs.append(item["file"].strip())
        audio = item.get("audio")
        if isinstance(audio, dict) and isinstance(audio.get("file"), str) and audio["file"].strip():
            file_refs.append(audio["file"].strip())
        children = item.get("children")
        if isinstance(children, list):
            _collect_scene_nodes_and_files(
                children,
                named_nodes=named_nodes,
                subject_nodes=subject_nodes,
                file_refs=file_refs,
            )


def inspect_scene_static(scene_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    named_nodes: list[str] = []
    subject_nodes: list[str] = []
    file_refs: list[str] = []

    if not scene_path.is_file():
        return {
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": [f"Scene file not found: {scene_path}"],
            "warnings": [],
            "named_nodes": [],
            "subject_nodes": [],
            "missing_files": [],
        }

    try:
        doc = json.loads(scene_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": [f"Invalid JSON in {scene_path}: {exc}"],
            "warnings": [],
            "named_nodes": [],
            "subject_nodes": [],
            "missing_files": [],
        }

    if not isinstance(doc, dict):
        errors.append("Scene root must be a JSON object.")
        return {
            "verdict": "FAIL",
            "scene": str(scene_path),
            "errors": errors,
            "warnings": warnings,
            "named_nodes": named_nodes,
            "subject_nodes": subject_nodes,
            "missing_files": [],
        }

    if doc.get("version") != 2:
        errors.append(f"Expected scene version 2, got {doc.get('version')!r}.")

    nodes = doc.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        errors.append("Scene must contain a non-empty 'nodes' array.")
    else:
        _collect_scene_nodes_and_files(
            nodes,
            named_nodes=named_nodes,
            subject_nodes=subject_nodes,
            file_refs=file_refs,
        )

    for table_key in ("images", "buffers"):
        table = doc.get(table_key)
        if isinstance(table, dict):
            for entry in table.values():
                if isinstance(entry, dict) and isinstance(entry.get("file"), str) and entry["file"].strip():
                    file_refs.append(entry["file"].strip())

    missing_files: list[str] = []
    base_dir = scene_path.parent
    for ref in file_refs:
        ref_path = (base_dir / ref)
        if not ref_path.is_file():
            missing_files.append(ref)
            errors.append(f"Missing referenced scene file: {ref}")

    if file_refs and not (base_dir / "CREDITS.json").is_file() and not (base_dir / "CREDITS").is_file():
        warnings.append("Scene references external file(s) without a companion CREDITS.json or CREDITS file.")

    render_cfg = doc.get("render")
    if isinstance(render_cfg, dict) and render_cfg.get("root"):
        warnings.append("render.root is set: remember std/path refuses subtree renders; use std/final without DOF/path-only effects.")

    return {
        "verdict": "FAIL" if errors else ("WARN" if warnings else "PASS"),
        "scene": str(scene_path),
        "version": doc.get("version"),
        "is_2d_canvas": isinstance(doc.get("composition"), dict) and doc["composition"].get("space") == "2d",
        "named_nodes": named_nodes,
        "subject_nodes": subject_nodes,
        "referenced_files": file_refs,
        "missing_files": missing_files,
        "errors": errors,
        "warnings": warnings,
    }
