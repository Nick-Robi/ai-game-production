from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.ue_version_guards import audit_unreal_version_and_acp

THINKING_LEVEL_ORDER = ("low", "medium", "high", "xhigh")
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

TRIPO_FREE_MODEL: dict[str, Any] = {
    "runtime": "free_web_prototype",
    "license": "Tripo-Free-ToS-5.2.1-CC-BY-4.0-Prototype-Only",
    "domain": "3d_prototype_standin",
    "min_vram_gb": 0,
    "note": "Free Tripo tier ONLY ($0): Smart UV <=80k before texturing, Remove Lighting On, UE5 Mannequin preset for greybox/prototype stand-ins only; Tripo retains IP under ToS §5.2.1 / public models — require policy_analyst legal clearance or replace before commercial shipping",
}

TRIPO_BLOCKED_MODELS: dict[str, str] = {
    "tripo-3.0": "Paid Tripo plans/API are disabled by studio Free-Tripo-only policy; use tripo-free ($0 prototype/greybox stand-ins only), Option 1 MIT pixal3d-cpp / TRELLIS.2, or Option 3 on-hold hi3d-v3.0 / meshy-7.5 / hy-3d-3.6.",
    "tripo-paid": "Paid Tripo plans/API are disabled by studio Free-Tripo-only policy; use tripo-free ($0 prototype/greybox stand-ins only), Option 1 MIT pixal3d-cpp / TRELLIS.2, or Option 3 on-hold hi3d-v3.0 / meshy-7.5 / hy-3d-3.6.",
}


def next_thinking_level(level: str) -> str:
    if level in THINKING_LEVEL_ORDER:
        idx = THINKING_LEVEL_ORDER.index(level)
        return THINKING_LEVEL_ORDER[min(idx + 1, len(THINKING_LEVEL_ORDER) - 1)]
    return "high"


def select_engine_references(
    catalog: dict[str, Any],
    matcher: Any,
    role_id: str,
    engine: str | None,
    allow_paid_api: bool,
    skip_dim: str,
) -> list[dict[str, Any]]:
    raw_refs = [x for x in (catalog.get("studio_engine_references") or []) if matcher(x, role_id, engine, allow_paid_api, skip_dim)]
    return [
        {
            "id": str(item.get("id", "")),
            "name": str(item.get("name", "")),
            "relative_path": str(item.get("relative_path", "")),
            "when_to_use": str(item.get("when_to_use", "")),
            "engine": str(item.get("engine", "all")),
        }
        for item in raw_refs
    ]


def apply_brief_guards(
    negative_scope: list[str],
    *,
    engine: str | None,
    locked_assets: list[str] | None,
    effort_tier: str,
    resolved: dict[str, Any],
    max_web_searches: int,
) -> tuple[list[str], list[str], dict[str, Any]]:
    cleaned_locks = [str(item).strip() for item in (locked_assets or []) if str(item).strip()]
    updated = list(negative_scope) + [
        "NO SILENT WORKAROUNDS: If a requested MCP tool, engine feature, PCG graph, or asset pipeline fails, STOP and return verdict HOLD/FAIL with exact blockers instead of silently substituting fake meshes, stubs, or alternate mechanics.",
        "BUG-FIX ROOT-CAUSE FIRST: On any defect/regression task, log exact repro steps + expected vs actual and prove root cause via read-only log/Blueprint/source inspection BEFORE mutating any file or asset.",
    ]
    if cleaned_locks:
        updated.append("LOCKED ASSETS (Do NOT move, rewire, rename, or mutate): " + ", ".join(cleaned_locks) + ".")
    if engine and engine.strip().lower() == "unreal":
        updated.append(
            "UE 5.8 LIVE-MCP GUARD (.agents/rules/unreal-mcp.md & .agents/skills/engine-harness-engineer/references/ue58-live-workflow.md): "
            "commit/shelve VCS before live edits; read-only MCP ping first; Stop PIE before writes; serialize asset/Blueprint writes per asset; "
            "keep Enhanced Input core in C++ + smoke-test after control edits (Puget guard); use 3-plugin scoped toolsets + separate read-only PIE probes (NeoStack parity)."
        )
    part_6: dict[str, Any] = {
        "max_retry_loops": 2,
        "max_web_searches_per_track": max_web_searches,
        "default_thinking_level": resolved["thinking_level"],
        "escalation_thinking_level": resolved["escalation_thinking_level"],
        "wall_clock_timebox_min": 30 if effort_tier == "Tier 3" else 20,
        "manual_task_heuristic": "Do <=5-minute single-actor/scalar editor nudges by hand instead of running multi-turn MCP prompts.",
        "stop_and_escalate_rule": (
            "TWO-STRIKE ROLLBACK + RECOVERY: Stop immediately after 2 consecutive failed attempts; "
            "revert dirty binary/asset edits to the last clean commit, then either split into a smaller atomic prompt "
            "or spike thinking_level once to escalation_thinking_level (dropping back afterward) instead of stacking fix #3."
        ),
    }
    return cleaned_locks, updated, part_6


def format_effort_and_refs(p1: dict[str, Any], p6: dict[str, Any]) -> str:
    d_thk = p6.get("default_thinking_level", p1["thinking_level"])
    e_thk = p6.get("escalation_thinking_level", p1.get("escalation_thinking_level", "high"))
    return (
        f"6. **Effort Budget & Stop Rule**: Max retries `{p6['max_retry_loops']}`, "
        f"time-box `{p6.get('wall_clock_timebox_min', 20)} min`, max web searches/track `{p6['max_web_searches_per_track']}`, "
        f"thinking `{d_thk}` (spike `{e_thk}` for 1 stubborn task then drop back). "
        f"{p6.get('manual_task_heuristic', '')} {p6['stop_and_escalate_rule']}"
    )


def append_engine_refs_markdown(lines: list[str], tk: dict[str, Any]) -> None:
    refs_list = tk.get("engine_references") or []
    if not refs_list:
        return
    lines.append("- **Engine Playbooks & References**:")
    for rf in refs_list:
        lines.append(f"  - `{rf['relative_path']}` (`{rf['name']}`): {rf['when_to_use']}")


def audit_unreal_ue58_extensions(
    project_dir: Path,
    enabled_plugins: set[str],
    module_names: list[str],
    de_text: str | None,
    engine_association: str = "",
) -> tuple[list[str], list[str], dict[str, Any]]:
    return audit_unreal_version_and_acp(project_dir, enabled_plugins, module_names, de_text, engine_association)
