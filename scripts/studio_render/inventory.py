import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
MATRIX = Path(__file__).with_name("capabilities.json")
GUARDED = ("guarded-0.5.0", "guarded-0.6.0")
SOURCES = (*GUARDED, "blender_cli")
NATIVE = {"load", "inspect", "render", "turntable", "batch"}
MOTION = {"animation sampling", "evaluated mesh", "skin and shape key playback",
          "baked rigid-body playback", "animated previews"}
PREVIEWS = {"render-time Blender snapshot": "guarded", "shadowed preview": "native",
            "snapshot replay": "native", "Blender visual reference": "guarded",
            "packed Principled materials": "guarded", "textured material sampling": "native",
            "metallic-roughness lighting": "native", "antialiased color": "native"}
REOPENED = {"faces": 12, "uv": "UVMap", "modifier": "BEVEL", "segments": 2, "material": "Indigo",
            "rgb": [.2, .4, .8], "keys": [[0, 0, 0], [1, 0, 0]], "frames": [1, 12], "fps": 24,
            "camera": "Stage_Camera", "resolution": [96, 96], "baked": [64, 64]}
SAVED_SUMMARIES = {"datablocks", "missing_files", "of_linked_libraries", "path_info", "usage_guess"}
LOOKUP = {
    "bridges": r"rust_blender|blender_cli|rust-blender-mcp|blender-mcp|_for_cli\b|inspect_scene|write_fixture_marker",
    "scripts": r"\bblender\b|bpy\b|\bbmesh\b|\.blend\b|BLENDER_(BIN|PATH|EXE)|gltfpack|asset[-_]qa|animation[-_](audit|qa)",
    "pipeline": r"rig_pipeline|blender-asset-qa|blender-animation|blender-workflow-recipes|blender-rendering",
}
DIRECT = re.compile(r"bpy\.ops\.([a-z_]+\.[a-z_0-9]+)")
EXCLUDED = (":!scripts/studio_render/**", ":!scripts/test_studio_render.py", ":!.rehab/defects/studio-render-*",
            ":!.rehab/defects/studio-motion-*")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def scan():
    refs = {}
    for domain, pattern in LOOKUP.items():
        locations = ["scripts"] if domain == "scripts" else ["."]
        command = ["git", "grep", "-nI", "-iE", pattern, "--", *locations, *EXCLUDED]
        lines = subprocess.check_output(command, cwd=ROOT).decode("utf8", errors="replace").splitlines()
        for line in lines:
            path, number, body = line.split(":", 2)
            record = refs.setdefault(path, {})
            record.setdefault(domain, []).append(int(number))
            for operator in DIRECT.findall(body):
                record.setdefault("operators", {}).setdefault(operator, []).append(int(number))
    for path in ("scripts/rig_pipeline.py", "scripts/character_studio/uv_metrics.py",
                 "scripts/character_studio/rig_solvers.py", "scripts/character_studio/poses.json",
                 "scripts/closed_loop_3d_driver.py", "scripts/calibration_diff_oracle.py",
                 "scripts/engine_qa_pipeline.py", "scripts/character_mesh_segment.py",
                 "scripts/test_mcp_evidence_scope.py", "scripts/test_mcp_reliability.py"):
        if (ROOT / path).is_file():
            refs.setdefault(path, {})["oracle"] = True
    return dict(sorted(refs.items()))


def contract(schema):
    properties = schema["properties"]
    names = ("action", "op", "method", "view", "shading", "profile", "backend", "pass")
    enums = {}
    for name in names:
        field = properties.get(name, {})
        if "$ref" in field:
            field = schema["$defs"][field["$ref"].split("/")[-1]]
        if "enum" in field:
            enums[name] = field["enum"]
    encoded = json.dumps(schema, sort_keys=True, separators=(",", ":")).encode()
    return {"keys": sorted(properties), "required": sorted(schema.get("required", [])),
            "choices": enums, "schema_sha256": hashlib.sha256(encoded).hexdigest()}


def has_text(response, token):
    field = re.compile(r"(?<![\w.+-])" + re.escape(token) + r"(?!\w|\.\d)")
    return any(field.search(part["text"]) for part in response["content"] if part["type"] == "text")


def validate_reopened(actual):
    if not REOPENED.items() <= actual.items():
        raise ValueError("reopened authoring fixture mismatch")
    if not (.48 <= actual["bake_peak"] <= .52 and actual["wire_range"] > .2 and min(actual["wire"]) >= 96):
        raise ValueError("invalid bake or wireframe pixels")


def validate_fixture(name, fixture):
    if fixture["render"]["unique_colors"] < 10 or fixture["render"]["size"] != [96, 96]:
        raise ValueError("no validated fixture render")
    if name in GUARDED:
        if not fixture["stale_rejected"] or fixture["triangles"] != 12 or fixture["policy"] != "guarded":
            raise ValueError("incomplete guarded fixture")
        validate_reopened(fixture["reopened"])
    elif (not fixture["source_unchanged"] or fixture["property_type"] != "FLOAT[3]"
          or set(fixture["verified_summaries"]) != SAVED_SUMMARIES):
        raise ValueError("saved fixture mutation or missing introspection")


def observation(directory):
    data = {}
    for name in SOURCES:
        probe = read(directory / f"{name}.json")
        validate_fixture(name, probe["fixture"])
        data[name] = {key: probe[key] for key in ("server", "protocol")}
        data[name]["tools"] = {tool: contract(schema) for tool, schema in sorted(probe["tools"].items())}
    return data


def validate(matrix, observed=None):
    if matrix["schema_version"] != 1 or matrix["revision"] != "0.2.0" or set(matrix["discovery"]) != set(SOURCES):
        raise ValueError("unknown matrix version")
    if observed is not None and observed != matrix["discovery"]:
        raise ValueError("live input schema or server drift")
    if matrix.get("preview_revision") != 1:
        raise ValueError("unknown preview contract")
    if matrix.get("material_revision") != 1:
        raise ValueError("unknown material contract")
    if matrix.get("sampling_revision") != 1:
        raise ValueError("unknown sampling contract")
    records = matrix["routes"]
    for name, source in matrix["discovery"].items():
        validate_fixture(name, matrix["fixtures"][name])
        tools = source["tools"]
        family = "rust_blender" if name in GUARDED else "blender_cli"
        if len(tools) != (21 if name in GUARDED else 31) or set(tools) != set(records[family]):
            raise ValueError("missing discovery row or workflow")
        if set(tools) & {"inspect_scene", "write_fixture_marker"}:
            raise ValueError("synthetic scorecard names")
        for tool, schema in tools.items():
            if not set(schema["required"]) <= set(schema["keys"]):
                raise ValueError("required keys not declared")
            if len(schema["schema_sha256"]) != 64:
                raise ValueError("incomplete schema digest")
            if not records[family][tool]["invariant"] or not records[family][tool]["evidence"]:
                raise ValueError("missing expectation")
    if set(records["studio-render"]) != NATIVE or set(matrix["native_signatures"]) != {"cpu", "gpu"}:
        raise ValueError("incomplete native routes")
    for profile, signatures in matrix["native_signatures"].items():
        expected = ["cpu", "gpu"] if profile == "gpu" else ["cpu"]
        if set(signatures) != NATIVE or signatures["render"]["choices"]["backend"] != expected:
            raise ValueError("native build profile mismatch")
        if signatures["load"]["keys"] != ["materials", "path"] or signatures["load"]["required"] != ["path"]:
            raise ValueError("native material load contract mismatch")
        for tool in ("render", "turntable"):
            if "antialias" not in signatures[tool]["keys"] or "antialias" in signatures[tool]["required"]:
                raise ValueError("native sampling contract mismatch")
            if signatures[tool]["choices"].get("shading") != ["flat", "lit", "shadowed"]:
                raise ValueError("unexpected native shading contract")
        for name, signature in signatures.items():
            if len(signature["schema_sha256"]) != 64:
                raise ValueError("incomplete native schema digest")
            fields = {"animation", "time"} if name in {"inspect", "render", "turntable"} else set()
            if name == "inspect":
                fields.add("mesh_node")
            if (set(signature["keys"]) & {"animation", "time", "mesh_node"} != fields
                    or fields.intersection(signature["required"])):
                raise ValueError("native motion fields mismatch")
    workflows = matrix["workflows"]
    calls = {row["call"] for row in workflows}
    named = MOTION | PREVIEWS.keys()
    if len(calls) != 22 + len(named) or len(workflows) != len(calls) or not named <= calls:
        raise ValueError("incomplete workflow inventory")
    for row in matrix["workflows"]:
        if row["call"] in PREVIEWS and row["backend"] != PREVIEWS[row["call"]]:
            raise ValueError("preview workflow mismatch")
        if row["call"] in MOTION and row["backend"] != "native":
            raise ValueError("native motion workflow mismatch")
        if not row["invariant"] or row["backend"] not in ("native", "guarded", "missing"):
            raise ValueError("incomplete workflow")
        if not row["evidence"] or not row["parameters"] or not row["call"]:
            raise ValueError("missing regression mapping")
    registry = read(ROOT / "studio/mcp_registry.json")["servers"]
    pinned = {r["id"]: r["pinned_version"] for r in registry if r["id"] in ("rust_blender", "blender_cli")}
    if pinned != matrix["registry"]:
        raise ValueError("review registry drift")
    live = read(ROOT / ".agents/plugins/blender-studio/mcp_config.json")["mcpServers"]
    if live["rust_blender"]["args"] != ["--exec", "guarded"] or live["blender_cli"]["command"] != "uvx":
        raise ValueError("review launch drift")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--observed", type=Path)
    args = parser.parse_args()
    inventory = scan()
    if args.check:
        document = read(MATRIX)
        validate(document, observation(args.observed) if args.observed else None)
        if document["references"] != inventory:
            raise SystemExit("review changed Blender references using inventory.py")
        print(f"PASS {len(inventory)} reference files, 21 + 21 guarded and 31 fallback signatures")
    else:
        print(json.dumps(inventory, sort_keys=True, indent=2))
