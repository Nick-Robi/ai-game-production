#!/usr/bin/env python3

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from html import escape as html_escape
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import done_contract as dc
from scripts import grading_rubric as gr
from scripts.mobile_audit_helpers import apply_mobile_bootstrap
from scripts import visual_pipeline as vp

SCHEMA_VERSION = "1.0.0"
GAME_DIRS = ("game/src", "game/assets/provenance", "game/data", "game/evidence/cards", "game/tests")
ENGINE_LANGUAGES = {"godot": "GDScript", "unity": "C#", "unreal": "C++ / Python", "web": "TypeScript / JavaScript", "custom": "Python / C++"}
DEFAULT_FEATURES = (("F001_boot_metric_gym", "Boot Metric Gym"), ("F002_core_30s_loop", "Core 30-second playable loop"), ("F003_atomic_save_reload", "Atomic save and reload parity"))
SPANNERCG_DEFAULT_EXCLUDES: tuple[str, ...] = (
    ".agents/skills/**", ".archive/**", "artifacts/**", "TestResults/**", "Library/**", "Temp/**", "Logs/**", "locked/**",
    "tools/3d-pipeline/**", "tools/gamedev-ecosystem/**", "tools/rehab/**", "wiki/**",
)


def build_spannercg_config() -> dict[str, Any]:
    return {"exclude": list(SPANNERCG_DEFAULT_EXCLUDES)}


def build_environment_ps1(workspace_root: str) -> str:
    cleaned = workspace_root.strip().rstrip("\\/")
    if not cleaned or any(ch.isspace() for ch in cleaned):
        raise ValueError("Environment.ps1 workspace root must be non-empty and space-free (apkanalyzer breaks on spaces)")
    if cleaned.upper().startswith("C:"):
        raise ValueError("Environment.ps1 workspace root must stay off C: drive to avoid system-volume exhaustion")
    esc = cleaned.replace('"', '`"')
    lines = [
        f'$homeDir = "{esc}"', '$env:TEMP = "$homeDir\\Temp"', '$env:TMP = $env:TEMP',
        '$env:PYTHONPYCACHEPREFIX = "$env:TEMP\\pycache"', '$env:PYTHONDONTWRITEBYTECODE = "1"',
        '$env:DOTNET_CLI_HOME = "$homeDir\\Tools\\cli"', '$env:NUGET_PACKAGES = "$env:DOTNET_CLI_HOME\\.nuget\\packages"',
        '$env:ANDROID_HOME = "$homeDir\\Tools\\android-sdk"', '$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME',
        '$env:ANDROID_AVD_HOME = "$homeDir\\Tools\\avds"', '$env:GRADLE_USER_HOME = "$homeDir\\AndroidBuild\\gradle"',
        '$env:DOTNET_CLI_TELEMETRY_OPTOUT = "1"', '$env:DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE = "1"',
    ]
    return "\n".join(lines) + "\n"


def _engine_files(title: str, engine: str, tick_hz: int) -> dict[str, str]:
    gd_title = title.replace("\\", "\\\\").replace('"', '\\"')
    if engine == "godot":
        return {
            "game/project.godot": f'config_version=5\n\n[application]\n\nconfig/name="{gd_title}"\nconfig/features=PackedStringArray("4.7", "Forward Plus")\n\n[physics]\n\ncommon/physics_ticks_per_second={tick_hz}\n',
            "game/src/metric_gym.gd": f'extends Node\n\nconst TICK_HZ: int = {tick_hz}\nvar tick_count: int = 0\nvar player_x: float = 0.0\nvar score: int = 0\n\nfunc step_tick(move_dir: float = 1.0) -> Dictionary:\n\tvar dt: float = 1.0 / float(TICK_HZ)\n\ttick_count += 1\n\tplayer_x += move_dir * 4.0 * dt\n\tif tick_count % TICK_HZ == 0:\n\t\tscore += 1\n\treturn {{"tick": tick_count, "player_x": player_x, "score": score}}\n',
            "game/tests/smoke_test.gd": f'extends SceneTree\n\nfunc _init() -> void:\n\tvar gym_script := load("res://src/metric_gym.gd")\n\tvar gym = gym_script.new()\n\tvar state: Dictionary = {{}}\n\tfor i in range({tick_hz}):\n\t\tstate = gym.step_tick(1.0)\n\tif int(state.get("tick", 0)) != {tick_hz}:\n\t\tpush_error("MetricGym tick mismatch")\n\t\tquit(1)\n\t\treturn\n\tprint(JSON.stringify({{"ok": true, "engine": "godot", "state": state}}))\n\tquit(0)\n',
        }
    if engine == "web":
        return {
            "game/web/index.html": f'<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8"><title>{html_escape(title)}</title></head>\n<body>\n  <canvas id="metric-gym" width="640" height="360"></canvas>\n  <pre id="metric-gym-status"></pre>\n  <script type="module" src="./main.js"></script>\n</body>\n</html>\n',
            "game/web/main.js": f'export function createMetricGym(tickHz = {tick_hz}) {{\n  return {{ tickHz, tick: 0, playerX: 0, score: 0 }};\n}}\nexport function stepTick(state, moveDir = 1) {{\n  const dt = 1 / state.tickHz;\n  state.tick += 1;\n  state.playerX += moveDir * 4 * dt;\n  if (state.tick % state.tickHz === 0) state.score += 1;\n  return state;\n}}\nif (typeof document !== "undefined") {{\n  const el = document.getElementById("metric-gym-status");\n  const sim = createMetricGym();\n  stepTick(sim, 1);\n  if (el) el.textContent = JSON.stringify(sim);\n}}\n',
            "game/tests/smoke_test.mjs": 'import assert from "node:assert/strict";\nimport { createMetricGym, stepTick } from "../web/main.js";\n\nconst sim = createMetricGym();\nfor (let i = 0; i < sim.tickHz; i += 1) stepTick(sim, 1);\nassert.equal(sim.tick, sim.tickHz);\nassert.equal(sim.score, 1);\nconsole.log(JSON.stringify({ ok: true, engine: "web", state: sim }));\n',
        }
    if engine == "unity":
        return {
            "game/Assets/Scripts/MetricGymController.cs": f'using UnityEngine;\n\nnamespace GameBootstrap {{\n    public sealed class MetricGymController : MonoBehaviour {{\n        public int TickHz = {tick_hz};\n        public int TickCount {{ get; private set; }}\n        public float PlayerX {{ get; private set; }}\n        public int Score {{ get; private set; }}\n        public void StepTick(float moveDir = 1.0f) {{\n            float dt = 1.0f / TickHz;\n            TickCount += 1;\n            PlayerX += moveDir * 4.0f * dt;\n            if (TickCount % TickHz == 0) Score += 1;\n        }}\n        private void FixedUpdate() {{ StepTick(1.0f); }}\n    }}\n}}\n',
            "game/Assets/Tests/SmokeHarness.cs": 'using NUnit.Framework;\nusing UnityEngine;\n\nnamespace GameBootstrap.Tests {\n    public sealed class SmokeHarness {\n        [Test]\n        public void MetricGymAdvancesFixedTicks() {\n            var go = new GameObject("MetricGym");\n            var gym = go.AddComponent<MetricGymController>();\n            for (int i = 0; i < gym.TickHz; i++) gym.StepTick(1.0f);\n            Assert.AreEqual(gym.TickHz, gym.TickCount);\n            Assert.AreEqual(1, gym.Score);\n            Object.DestroyImmediate(go);\n        }\n    }\n}\n',
        }
    return {
        "game/src/sim_tick.py": f'from __future__ import annotations\n\nfrom dataclasses import dataclass\n\n\n@dataclass\nclass MetricGymState:\n    tick_hz: int = {tick_hz}\n    tick: int = 0\n    player_x: float = 0.0\n    score: int = 0\n\n\ndef step_tick(state: MetricGymState, move_dir: float = 1.0) -> MetricGymState:\n    dt = 1.0 / float(state.tick_hz)\n    state.tick += 1\n    state.player_x += move_dir * 4.0 * dt\n    if state.tick % state.tick_hz == 0:\n        state.score += 1\n    return state\n',
        "game/tests/smoke_test.py": 'from __future__ import annotations\n\nfrom pathlib import Path\nimport sys\nimport unittest\n\nROOT = Path(__file__).resolve().parents[1]\nif str(ROOT) not in sys.path:\n    sys.path.insert(0, str(ROOT))\n\nfrom src.sim_tick import MetricGymState, step_tick\n\n\nclass SmokeTest(unittest.TestCase):\n    def test_metric_gym_fixed_tick(self) -> None:\n        state = MetricGymState()\n        for _ in range(state.tick_hz):\n            step_tick(state, 1.0)\n        self.assertEqual(state.tick, state.tick_hz)\n        self.assertEqual(state.score, 1)\n\n\nif __name__ == "__main__":\n    unittest.main()\n',
    }


def _update_production_md(root: Path, *, title: str, mode: str, engine: str, seed: str, genre: str, tick_hz: int, force: bool, dry_run: bool, planned: list[str], written: list[str], skipped: list[str]) -> None:
    prod_path = root / "PRODUCTION.md"
    if not prod_path.is_file():
        return
    replacements = {
        "- **Title / working codename:**": f"`{title}`",
        "- **Studio Autonomy & AI-Provenance Mode:**": f"`{mode}`",
        "- **Owner Creative Seed / Writing Brief:**": seed,
        "- **Engine, fixed-tick rate & primary language:**": f"`{engine}` ({tick_hz} Hz fixed tick, {ENGINE_LANGUAGES[engine]})",
    }
    if genre:
        replacements["- **Genre, 30-second loop & experience model (`MDA + DDE`):**"] = genre
    out_lines, changed, matched = [], False, False
    for line in prod_path.read_text(encoding="utf-8").splitlines(keepends=True):
        ending, stripped, out_line = ("\n" if line.endswith("\n") else ""), line.rstrip("\r\n"), line
        for prefix, val in replacements.items():
            if stripped.startswith(prefix):
                matched = True
                if force or stripped[len(prefix) :].strip().strip("`").startswith("<TBD"):
                    updated = f"{prefix} {val}"
                    if updated != stripped:
                        out_line, changed = updated + ending, True
                break
        out_lines.append(out_line)
    if changed:
        planned.append("PRODUCTION.md")
        if not dry_run:
            prod_path.write_text("".join(out_lines), encoding="utf-8")
            written.append("PRODUCTION.md")
    elif matched:
        skipped.append("PRODUCTION.md")


def init_game(project_root: Path, *, title: str, mode: str, engine: str, seed: str, genre: str = "", tick_hz: int = 60, mobile: bool = False, env_root: str | None = None, write_spannercg: bool = False, dry_run: bool = False, force: bool = False) -> dict[str, Any]:
    root = project_root.resolve()
    clean_title, clean_seed, clean_genre = title.strip(), seed.strip(), genre.strip()
    if not clean_title or not clean_seed or tick_hz <= 0 or engine not in ENGINE_LANGUAGES:
        raise ValueError("init-game requires non-empty --title/--seed, --tick-hz > 0, and a valid --engine")

    ledger = {
        "schema_version": SCHEMA_VERSION, "title": clean_title, "studio_mode": mode, "engine": engine,
        "genre": clean_genre, "seed": clean_seed, "tick_hz": tick_hz,
        "features": [{"id": fid, "title": ftitle, "passes": False, "evidence": []} for fid, ftitle in DEFAULT_FEATURES],
    }
    files: dict[str, str] = {"game/feature_ledger.json": json.dumps(ledger, indent=2) + "\n", **_engine_files(clean_title, engine, tick_hz)}
    if env_root is not None:
        files["Environment.ps1"] = build_environment_ps1(env_root)
    if write_spannercg:
        files["spannercg.json"] = json.dumps(build_spannercg_config(), indent=2) + "\n"
    mobile_prerequisites = apply_mobile_bootstrap(clean_title, engine, ledger, files) if mobile else []
    if not dry_run:
        for rel_dir in GAME_DIRS:
            (root / rel_dir).mkdir(parents=True, exist_ok=True)

    planned, written, skipped = [], [], []
    for rel, content in files.items():
        target = root / rel
        if target.exists() and not force:
            skipped.append(rel)
            continue
        planned.append(rel)
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            written.append(rel)

    _update_production_md(root, title=clean_title, mode=mode, engine=engine, seed=clean_seed, genre=clean_genre, tick_hz=tick_hz, force=force, dry_run=dry_run, planned=planned, written=written, skipped=skipped)
    res: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "valid": True, "dry_run": dry_run, "title": clean_title, "mode": mode, "engine": engine, "mobile": mobile, "genre": clean_genre, "seed": clean_seed, "tick_hz": tick_hz, "planned_files": planned, "written": written, "skipped": skipped}
    if mobile:
        res["mobile_setup_prerequisites"] = mobile_prerequisites
    return res


def _resolve_commit_sha(root: Path, explicit_sha: str | None) -> str:
    if explicit_sha is not None:
        cleaned = explicit_sha.strip()
        if not gr.GIT_SHA_RE.match(cleaned):
            raise ValueError(f"--commit-sha must be a 7-40 hex Git SHA (got {explicit_sha!r})")
        return cleaned
    try:
        proc = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=15, check=False)
        out = proc.stdout.strip()
        if proc.returncode == 0 and gr.GIT_SHA_RE.match(out):
            return out
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "0" * 40


def scaffold_evidence(project_root: Path, *, node_id: str, reviewer: str | None = None, domain: str = "engineering_code", commit_sha: str | None = None, overwrite: bool = False) -> dict[str, Any]:
    root = project_root.resolve()
    if not (root / dc.CONTRACT_RELPATH).is_file():
        raise ValueError(f"Missing done contract: {dc.CONTRACT_RELPATH}")
    nodes = dc.load_contract(root).get("nodes")
    if not isinstance(nodes, dict) or node_id not in nodes:
        raise ValueError(f"Unknown done node '{node_id}' in {dc.CONTRACT_RELPATH}")

    node = nodes[node_id]
    owner = str(node.get("owner") or "").strip()
    if not owner:
        raise ValueError(f"Node '{node_id}' has no owner")
    if reviewer is None:
        chosen_reviewer = "production_orchestrator" if gr.normalize_role(owner) == "qa_lead" else "qa_lead"
    else:
        chosen_reviewer = reviewer.strip()
        if not gr._is_ascii_role(chosen_reviewer):
            raise ValueError(f"Invalid --reviewer role {reviewer!r}")
        if gr.normalize_role(chosen_reviewer) == gr.normalize_role(owner):
            raise ValueError(f"Self-review forbidden: reviewer '{chosen_reviewer}' matches node owner '{owner}'")
    if domain not in gr.DOMAIN_ANCHORS:
        raise ValueError(f"Unknown --domain '{domain}' (valid: {list(gr.VALID_DOMAINS)})")

    sha = _resolve_commit_sha(root, commit_sha)
    written, skipped = [], []
    for crit in node.get("criteria") or []:
        if not isinstance(crit, dict):
            continue
        ctype, rel = crit.get("type"), crit.get("path")
        if ctype not in ("handoff", "grade") or not isinstance(rel, str) or not rel.strip():
            continue
        target = dc._resolve_in_root(root, rel)
        if target is None:
            raise ValueError(f"Criterion path escapes project root: {rel!r}")
        if target.exists() and not overwrite:
            skipped.append(rel)
            continue
        if ctype == "handoff":
            payload: dict[str, Any] = {
                "schema_version": SCHEMA_VERSION, "handoff_id": f"{node_id}-{owner}-to-{chosen_reviewer}-001",
                "done_node_id": node_id, "from_role": owner, "to_role": chosen_reviewer, "commit_sha": sha,
                "artifacts": [], "checks_run": [{"command": f"python scripts/done_contract.py evaluate --node {node_id}", "exit_code": 1}], "verdict": "FAIL",
            }
        else:
            payload = gr.build_scaffold(domain)
            payload.update({"grading_id": f"grade-{node_id}-001", "done_node_id": node_id, "verdict": "FAIL", "author_role": owner, "reviewer_role": chosen_reviewer, "commit_sha": sha})
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        written.append(rel)

    return {"schema_version": SCHEMA_VERSION, "valid": True, "node_id": node_id, "author_role": owner, "reviewer_role": chosen_reviewer, "domain": domain, "commit_sha": sha, "written": written, "skipped": skipped}


def _load_existing_map(path: Path, rel: str, list_key: str, errors: list[str]) -> dict[str, dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return items
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        raw = doc.get(list_key) if isinstance(doc, dict) else None
        if not isinstance(doc, dict) or (raw is not None and not isinstance(raw, list)):
            errors.append(f"{rel}: expected object with list '{list_key}'")
            return items
        for row in raw or []:
            if isinstance(row, dict) and isinstance(row.get("asset_id"), str) and row["asset_id"].strip():
                items[row["asset_id"].strip()] = row
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{rel}: invalid JSON ({exc})")
    return items


def _load_shard(root: Path, shard_path: Path, errors: list[str]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    rel = shard_path.relative_to(root).as_posix()
    try:
        doc = json.loads(shard_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{rel}: invalid JSON ({exc})")
        return [], {}
    if not isinstance(doc, dict):
        errors.append(f"{rel}: shard must be a JSON object")
        return [], {}
    raw_entries = doc.get("ledger_entries") if isinstance(doc.get("ledger_entries"), list) else doc.get("entries")
    entries_by_id = {e["asset_id"].strip(): e for e in (raw_entries if isinstance(raw_entries, list) else []) if isinstance(e, dict) and isinstance(e.get("asset_id"), str)}
    shard_role = doc.get("shard_role") if isinstance(doc.get("shard_role"), str) else ""
    if "records" not in doc:
        recs = [doc]
    elif not isinstance(doc["records"], list):
        errors.append(f"{rel}: 'records' must be a list")
        return [], entries_by_id
    else:
        recs = [r for r in doc["records"] if isinstance(r, dict)]
    if shard_role:
        recs = [{**r, "shard_role": r.get("shard_role") or shard_role} for r in recs]
    return recs, entries_by_id


def merge_provenance(project_root: Path, *, mode: str = "ai_first_autonomous", require_c2pa: bool = False, dry_run: bool = False) -> dict[str, Any]:
    root = project_root.resolve()
    prov_dir = root / "game/assets/provenance"
    shard_files = sorted(prov_dir.rglob("*.provenance.json")) if prov_dir.is_dir() else []
    errors: list[str] = []
    prov_out, ledger_out = root / "game/assets/visual_provenance.json", root / "game/compliance/human_authorship_ledger.json"
    merged = _load_existing_map(prov_out, "game/assets/visual_provenance.json", "records", errors)
    existing_ledger = _load_existing_map(ledger_out, "game/compliance/human_authorship_ledger.json", "entries", errors)
    shard_entries, seen_ids = {}, set()
    for shard_path in shard_files:
        rel_shard = shard_path.relative_to(root).as_posix()
        recs, entries_by_id = _load_shard(root, shard_path, errors)
        shard_entries.update(entries_by_id)
        for rec in recs:
            aid = str(rec.get("asset_id") or "").strip()
            if not aid:
                errors.append(f"{rel_shard}: provenance record missing asset_id")
            elif aid in seen_ids:
                errors.append(f"{rel_shard}: duplicate asset_id '{aid}' in provenance shards")
            else:
                seen_ids.add(aid)
                merged[aid] = rec
    now_iso, validated_records, validated_entries = datetime.now(UTC).isoformat(), [], []
    for aid in sorted(merged.keys()):
        rec = merged[aid]
        if mode == "human_only":
            errors.append(f"{aid}: AI visual asset prohibited under studio_mode='human_only'")
            continue
        model, weight_file = str(rec.get("generator_model") or ""), str(rec.get("weight_file") or "")
        check = vp.check_visual_model(model, weight_file=weight_file)
        if not check.allowed:
            errors.append(f"{aid}: {check.reason}")
        rel_asset = str(rec.get("path") or "").strip()
        fpath = dc._resolve_in_root(root, rel_asset) if rel_asset else None
        if fpath is None or not fpath.is_file():
            errors.append(f"{aid}: missing asset on disk: {rel_asset}")
        elif not rec.get("sha256") or vp.sha256_file(fpath) != rec.get("sha256"):
            errors.append(f"{aid}: SHA-256 drift on {rel_asset}")
        if require_c2pa and rec.get("c2pa_signed") is not True:
            errors.append(f"{aid}: missing EU AI Act Art. 50 C2PA provenance signature")

        recorded_at = str(rec.get("recorded_at_utc") or now_iso)
        clean_rec: dict[str, Any] = {
            "asset_id": aid, "path": rel_asset, "sha256": str(rec.get("sha256") or ""), "generator_model": model,
            "model_license": check.license if check.allowed else str(rec.get("model_license") or ""),
            "runtime": check.runtime if check.allowed else str(rec.get("runtime") or ""), "weight_file": weight_file,
            "prompt_sha256": str(rec.get("prompt_sha256") or ""), "seed": rec.get("seed", 0),
            "c2pa_signed": rec.get("c2pa_signed") is True, "recorded_at_utc": recorded_at,
        }
        if isinstance(rec.get("shard_role"), str) and rec["shard_role"].strip():
            clean_rec["shard_role"] = rec["shard_role"].strip()
        validated_records.append(clean_rec)

        raw_actions = rec.get("human_authorship_actions")
        if raw_actions is None:
            for ledger in (shard_entries, existing_ledger):
                entry = ledger.get(aid)
                if entry and entry.get("sha256") == clean_rec["sha256"] and entry.get("path") == rel_asset:
                    raw_actions = entry.get("human_authorship_actions")
                    break
        actions = [a.strip() for a in raw_actions if isinstance(a, str) and a.strip()] if isinstance(raw_actions, list) else []
        validated_entries.append({
            "asset_id": aid, "path": rel_asset, "sha256": str(rec.get("sha256") or ""), "ai_assisted": True,
            "generator_model": model, "human_authorship_actions": actions,
            "copyrightable_human_selection_or_edit": len(actions) > 0, "recorded_at_utc": recorded_at,
        })

    if not errors and not dry_run:
        prov_out.parent.mkdir(parents=True, exist_ok=True)
        prov_out.write_text(json.dumps({"schema_version": SCHEMA_VERSION, "records": validated_records}, indent=2) + "\n", encoding="utf-8")
        ledger_out.parent.mkdir(parents=True, exist_ok=True)
        ledger_out.write_text(json.dumps({"schema_version": SCHEMA_VERSION, "entries": validated_entries}, indent=2) + "\n", encoding="utf-8")

    return {"schema_version": SCHEMA_VERSION, "valid": len(errors) == 0, "dry_run": dry_run, "studio_mode": mode, "shard_count": len(shard_files), "record_count": len(validated_records), "outputs": ["game/assets/visual_provenance.json", "game/compliance/human_authorship_ledger.json"], "errors": errors}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="game_bootstrap.py", description="Game bootstrap, evidence scaffolder, and provenance merger CLI.")
    sub = p.add_subparsers(dest="command", required=True)
    ig = sub.add_parser("init-game", help="Initialize game/ layout, feature_ledger.json, PRODUCTION.md vision, and Metric Gym.")
    ig.add_argument("--project-root", type=Path, default=Path("."))
    ig.add_argument("--title", required=True)
    ig.add_argument("--mode", choices=("ai_first_autonomous", "hybrid_ai", "human_only"), required=True)
    ig.add_argument("--engine", choices=tuple(ENGINE_LANGUAGES.keys()), required=True)
    ig.add_argument("--seed", required=True)
    ig.add_argument("--genre", default="")
    ig.add_argument("--tick-hz", type=int, default=60)
    ig.add_argument("--mobile", action="store_true", help="Scaffold iOS/Android mobile targets and list per-project SDK, device, and store prerequisites.")
    ig.add_argument("--env-root", default=None, help="Space-free off-C: workspace root for optional Environment.ps1 cache/SDK isolation.")
    ig.add_argument("--spannercg", action="store_true", help="Scaffold spannercg.json with Unity/Godot/test artifact exclusions.")
    ig.add_argument("--dry-run", action="store_true")
    ig.add_argument("--force", action="store_true")
    se = sub.add_parser("scaffold-evidence", help="Write Default-FAIL handoff.json and grade.json skeletons for a done_contract.json node.")
    se.add_argument("--project-root", type=Path, default=Path("."))
    se.add_argument("--node", required=True)
    se.add_argument("--reviewer", default=None)
    se.add_argument("--domain", choices=list(gr.VALID_DOMAINS), default="engineering_code")
    se.add_argument("--commit-sha", default=None)
    se.add_argument("--overwrite", action="store_true")
    mp = sub.add_parser("merge-provenance", help="Validate and deterministically merge provenance shards.")
    mp.add_argument("--project-root", type=Path, default=Path("."))
    mp.add_argument("--mode", choices=("ai_first_autonomous", "hybrid_ai", "human_only"), default="ai_first_autonomous")
    mp.add_argument("--require-c2pa", action="store_true")
    mp.add_argument("--dry-run", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init-game":
            res = init_game(args.project_root, title=args.title, mode=args.mode, engine=args.engine, seed=args.seed, genre=args.genre, tick_hz=args.tick_hz, mobile=bool(args.mobile), env_root=args.env_root, write_spannercg=bool(args.spannercg), dry_run=bool(args.dry_run), force=bool(args.force))
        elif args.command == "scaffold-evidence":
            res = scaffold_evidence(args.project_root, node_id=args.node, reviewer=args.reviewer, domain=args.domain, commit_sha=args.commit_sha, overwrite=bool(args.overwrite))
        elif args.command == "merge-provenance":
            res = merge_provenance(args.project_root, mode=args.mode, require_c2pa=bool(args.require_c2pa), dry_run=bool(args.dry_run))
        else:
            return 2
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "valid": False, "errors": [str(exc)]}, indent=2))
        return 1
    print(json.dumps(res, indent=2))
    return 0 if res.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
