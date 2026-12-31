from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from scripts.repository_frontmatter import parse_frontmatter

SCHEMA_VERSION = "1.0.0"

NEG_CLAUSE_RE = re.compile(
    r"\b(?:not\s+for|do\s+not\s+use\s+(?:for|when)|skip\s+(?:for|when)|instead\s+of|never\s+use\s+for)\b.*?(?:\.(?=\s|$)|\n|$)",
    re.I | re.S,
)
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_+#/-]{2,}")

GENERIC_TOKENS = frozenset((
    "about across action actions add after against agent agents all always and any app apps are asset assets audit audits "
    "bakery based before benchmark benchmarks best better between billing build builds can cart character characters check checks checkout code "
    "config control controls core create custom data default design docs does done each end engine engines ensure evaluate evaluation even every "
    "file files first fix flow flows for format frame frames from full game games get guide guides have help how input inputs "
    "into issue issues its jump jumps keep landing level levels local login make main many mobile mode model models more most "
    "multi must need needs never new not online only other our out output outputs over own page pages part parts passkey "
    "payment payments performance pipeline pipelines plan platform platforms player players please project projects real refund refunds "
    "reliability remote report reports review role roles run running same scene scenes script scripts see set setup shop should single "
    "site sites skill skills source spec specs state step steps store studio such support supports system systems target "
    "targets team teams test tests testing than that the their them then there these they this through time tool tools under "
    "until update updates use used user users uses using verify version via vision want wants way web what when where which while who "
    "why will with without work workflow workflows working works world write writing you your"
).split())

CATALOG_SECTIONS = (
    ("upstream_skills", "upstream_skill"),
    ("workspace_skills", "workspace_skill"),
    ("ecosystem_tools", "ecosystem_tool"),
    ("global_skills_and_clis", "global_skill"),
)

HARNESS_TOOL_MAP = {
    "read_file": {"gemini": "read_file", "claude": "Read / Grep / Glob", "openai_codex": "shell (read) / file read"},
    "edit_file": {"gemini": "edit_file", "claude": "Edit", "openai_codex": "apply_patch"},
    "write_file": {"gemini": "write_file", "claude": "Write", "openai_codex": "apply_patch"},
    "run_command": {"gemini": "run_command", "claude": "Bash / PowerShell", "openai_codex": "shell"},
    "search_web": {"gemini": "search_web", "claude": "WebSearch / WebFetch", "openai_codex": "web_search"},
    "generate_image": {"gemini": "generate_image", "claude": "HOLD (hand back to image-capable role)", "openai_codex": "HOLD (hand back to image-capable role)"},
}


def strip_negative_clauses(text: str) -> str:
    return re.sub(r"\s+", " ", NEG_CLAUSE_RE.sub(" ", text or "")).strip()


def _tokenize(text: str) -> set[str]:
    out: set[str] = set()
    for raw in TOKEN_RE.findall((text or "").lower()):
        tok = raw.strip("._-/")
        if len(tok) < 3 or tok.isdigit() or tok in GENERIC_TOKENS:
            continue
        out.add(tok)
        if "/" in tok or "-" in tok:
            for part in re.split(r"[/-]+", tok):
                part = part.strip("._")
                if len(part) >= 4 and not part.isdigit() and part not in GENERIC_TOKENS:
                    out.add(part)
    return out


def _skill_md_meta(skill_md: Path) -> tuple[str, str]:
    try:
        parsed = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return skill_md.parent.name, ""
    if not parsed:
        return skill_md.parent.name, ""
    data, _ = parsed
    return str(data.get("name") or skill_md.parent.name).strip(), str(data.get("description") or "").strip()


def _resolve_owners(agents: dict[str, Any], sname: str, catalog_roles: list[str] | None = None) -> tuple[list[str], str]:
    slug_role = sname.replace("-", "_")
    raw = [rid for rid, rec in sorted(agents.items()) if rid != "production_orchestrator" and (sname in getattr(rec, "skills", ()) or rid == slug_role)]
    if not raw and catalog_roles:
        raw = [r for r in catalog_roles if r in agents and r != "production_orchestrator"]
    if not raw and (po := agents.get("production_orchestrator")) is not None and (sname in getattr(po, "skills", ()) or sname == "production-orchestrator"):
        raw = ["production_orchestrator"]
    ordered = sorted(
        dict.fromkeys(raw),
        key=lambda r: (0 if r == slug_role else 1, 1 if r in ("ci_expert", "studio_curator") else 0, 1 if getattr(agents[r], "read_only", False) else 0, r),
    )
    return ordered, (ordered[0] if ordered else "")


def _iter_mounted_skill_dirs(root: Path) -> list[Path]:
    skills_json = root / ".agents/skills.json"
    if not skills_json.is_file():
        return []
    try:
        entries = json.loads(skills_json.read_text(encoding="utf-8")).get("entries") or []
    except (OSError, json.JSONDecodeError):
        return []
    dirs: list[Path] = []
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("path"):
            continue
        base = root / str(entry["path"])
        if not base.is_dir():
            continue
        inc = entry.get("include_only")
        if isinstance(inc, list) and inc:
            dirs.extend(base / str(x) for x in inc if (base / str(x) / "SKILL.md").is_file())
        elif (base / "SKILL.md").is_file():
            dirs.append(base)
        else:
            dirs.extend(sorted(p for p in base.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()))
    return dirs


def load_skill_index(root: Path, agents: dict[str, Any], toolkit_catalog: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}

    def _register(sname: str, source: str, rel_path: str, desc: str, *, cat_roles: list[str] | None = None, engine: str = "all", api_gate: str = "none") -> None:
        key = sname.strip().lower()
        if not key:
            return
        if key in index:
            if engine.lower() not in {"", "all", "multi"}:
                index[key]["engine"] = engine.lower()
            if api_gate and api_gate != "none":
                index[key]["api_gate"] = api_gate
            if not index[key]["bound_roles"] and cat_roles:
                owners, primary = _resolve_owners(agents, key, cat_roles)
                index[key]["bound_roles"], index[key]["primary_owner"] = owners, primary
            return
        owners, primary = _resolve_owners(agents, key, cat_roles)
        clean_desc = strip_negative_clauses(desc)
        index[key] = {
            "skill": key, "source": source, "relative_path": rel_path, "description": desc,
            "clean_description": clean_desc, "tokens": _tokenize(clean_desc), "bound_roles": owners,
            "primary_owner": primary, "engine": (engine or "all").lower(), "api_gate": api_gate or "none",
        }

    skills_dir = root / ".agents/skills"
    if skills_dir.is_dir():
        for sdir in sorted(p for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()):
            _, desc = _skill_md_meta(sdir / "SKILL.md")
            _register(sdir.name, "local_skill", f".agents/skills/{sdir.name}/SKILL.md", desc)

    for mdir in _iter_mounted_skill_dirs(root):
        skill_md = mdir / "SKILL.md"
        name, desc = _skill_md_meta(skill_md)
        try:
            rel = skill_md.relative_to(root).as_posix()
        except ValueError:
            rel = skill_md.as_posix()
        _register(mdir.name or name, "mounted_skill", rel, desc)

    if isinstance(toolkit_catalog, dict):
        for section, src_kind in CATALOG_SECTIONS:
            for item in toolkit_catalog.get(section) or []:
                if not isinstance(item, dict):
                    continue
                raw_name = str(item.get("name") or item.get("id") or "").strip()
                if not raw_name:
                    continue
                rel = str(item.get("relative_path") or "")
                sname = Path(rel).parent.name.lower() if rel.endswith("/SKILL.md") else raw_name.lower().replace(" ", "-")
                desc = str(item.get("when_to_use") or item.get("why_useful") or "")
                _register(
                    sname, src_kind, rel, desc,
                    cat_roles=[str(r) for r in (item.get("roles") or []) if str(r).strip()],
                    engine=str(item.get("engine") or item.get("platform") or "all"),
                    api_gate=str(item.get("api_gate") or "none"),
                )
    return index


def _engine_allowed(entry_engine: str, target_engine: str | None) -> bool:
    if not target_engine:
        return True
    eng, val = target_engine.strip().lower(), (entry_engine or "all").strip().lower()
    return val in ("all", "multi", "", eng) or (val in ("blender", "dcc") and eng in ("godot", "unity", "unreal", "web", "custom"))


def match_skills_for_prompt(
    root: Path,
    prompt: str,
    agents: dict[str, Any],
    *,
    toolkit_catalog: dict[str, Any] | None = None,
    engine: str | None = None,
    explicit_skills: list[str] | None = None,
    require_keyword_hit_for_coowners: bool = False,
    keyword_hit_roles: set[str] | None = None,
) -> dict[str, Any]:
    index = load_skill_index(root, agents, toolkit_catalog)
    doc_freq: dict[str, int] = {}
    local_df: dict[str, int] = {}
    for entry in index.values():
        is_local = entry["source"] in ("local_skill", "mounted_skill")
        for tok in entry["tokens"]:
            doc_freq[tok] = doc_freq.get(tok, 0) + 1
            if is_local:
                local_df[tok] = local_df.get(tok, 0) + 1

    prompt_clean = (prompt or "").strip()
    prompt_lower, prompt_tokens = prompt_clean.lower(), _tokenize(prompt_clean)
    allow_paid = "scenario api" in prompt_lower or "paid scenario" in prompt_lower
    explicit_set = {s.strip().lower() for s in (explicit_skills or []) if s and s.strip()}

    matched: list[dict[str, Any]] = []
    for sname, entry in index.items():
        is_flag = sname in explicit_set
        if not is_flag and ((entry["api_gate"] == "paid_scenario_api_m0_required" and not allow_paid) or not _engine_allowed(entry["engine"], engine)):
            continue
        score, reason = 0, ""
        if is_flag:
            score, reason = 20, "explicit_flag"
        else:
            slug_hit = re.search(rf"(?<![a-z0-9_-]){re.escape(sname)}(?![a-z0-9_-])", prompt_lower)
            parts = [p for p in sname.split("-") if p]
            phrase_hit = entry["source"] == "local_skill" and len(parts) >= 2 and all(len(p) >= 3 for p in parts) and " ".join(parts) in prompt_lower
            if slug_hit or phrase_hit:
                score, reason = 14, "explicit_mention"
            elif entry["source"] in ("local_skill", "mounted_skill"):
                hits = prompt_tokens & entry["tokens"]
                rare_hits = sorted(t for t in hits if doc_freq.get(t, 99) <= 4)
                tok_score = sum(4 if doc_freq.get(t, 99) == 1 and len(t) >= 5 else (3 if doc_freq.get(t, 99) == 1 else 2) for t in rare_hits)
                if len(rare_hits) >= 2 or (any(doc_freq.get(t, 99) == 1 and len(t) >= 9 for t in rare_hits) and tok_score >= 4):
                    score, reason = min(10, tok_score), "description_trigger:" + ",".join(rare_hits[:3])
                elif rare_hits:
                    local_hits = sorted(t for t in hits if local_df.get(t, 99) <= 3)
                    if len(local_hits) >= 3:
                        score = min(10, sum(3 if local_df.get(t, 99) == 1 else 2 for t in local_hits))
                        reason = "description_trigger:" + ",".join(local_hits[:3])
        if score <= 0:
            continue
        matched.append({
            "skill": sname, "source": entry["source"], "relative_path": entry["relative_path"],
            "bound_roles": list(entry["bound_roles"]), "primary_owner": entry["primary_owner"],
            "match_reason": reason, "score": score, "explicit": is_flag or reason == "explicit_mention",
        })

    matched.sort(key=lambda m: (-int(m["score"]), 0 if m["source"] == "local_skill" else 1, m["skill"]))
    selected = [m for m in matched if m["explicit"]] + [m for m in matched if not m["explicit"]][:6]

    role_boosts: dict[str, int] = {}
    role_matched_skills: dict[str, list[str]] = {}
    implicit_boosts: dict[str, int] = {}
    for m in selected:
        for rid in m["bound_roles"]:
            if not m["explicit"] and require_keyword_hit_for_coowners and rid != m["primary_owner"] and keyword_hit_roles is not None and rid not in keyword_hit_roles:
                continue
            if m["explicit"]:
                role_boosts[rid] = min(24, role_boosts.get(rid, 0) + 14)
            else:
                prev = implicit_boosts.get(rid, 0)
                nxt = min(10, prev + (6 if rid == m["primary_owner"] else 4))
                implicit_boosts[rid] = nxt
                role_boosts[rid] = min(24, role_boosts.get(rid, 0) + (nxt - prev))
            if m["skill"] not in role_matched_skills.setdefault(rid, []):
                role_matched_skills[rid].append(m["skill"])

    return {"matched_skills": [{k: v for k, v in item.items() if k != "explicit"} for item in selected], "role_boosts": role_boosts, "role_matched_skills": role_matched_skills}


def cross_harness_tool_map(tools: tuple[str, ...]) -> dict[str, dict[str, str]]:
    return {t: HARNESS_TOOL_MAP[t] for t in tools if t in HARNESS_TOOL_MAP}


def _dispatch_plan_for_role(role_id: str, rec: Any, role_skills: list[dict[str, str]], objective: str, parallel_writers: bool) -> dict[str, Any]:
    skill_csv = ",".join(s["skill"] for s in role_skills)
    skill_paths = ", ".join(s["relative_path"] or s["skill"] for s in role_skills)
    reviewer = rec.independent_reviewers[0] if rec.independent_reviewers else ("game_director" if role_id == "qa_lead" else "qa_lead")
    safe_obj = objective.replace('"', "'") or f"Execute {skill_csv or role_id} task"
    role_slug = role_id.replace("_", "-")
    swarm_ws = "inherit" if rec.read_only else ("share" if parallel_writers else "inherit")
    brief_cmd = f'python scripts/studio_orchestrator.py build-brief --role {role_id} --objective "{safe_obj}"' + (f" --skills {skill_csv}" if skill_csv else "") + " --format markdown"
    return {
        "role_id": role_id, "agent_profile": f".gemini/agents/{role_id}.md", "activated_skills": role_skills,
        "read_only": rec.read_only, "write_globs": list(rec.write_globs), "independent_reviewer": reviewer, "brief_command": brief_cmd,
        "channels": {
            "gemini": f"`@{role_id}` or `invoke_subagent` using `.gemini/agents/{role_id}.md` and {skill_paths}",
            "claude": f"`Agent(subagent_type=\"{role_slug}\")` loading `.gemini/agents/{role_id}.md` and {skill_paths}",
            "openai_codex": f"`spawn_agent` using role `{role_id}` (`.gemini/agents/{role_id}.md`) and {skill_paths}",
            "cross_provider_t3": f"`delegate_task` with generated 7-part brief (`{role_id}`, {skill_paths})",
            "swarm": f"`swarm` worker `{role_slug}` (`workspace: \"{swarm_ws}\"`) with profile, {skill_paths}, write_globs, and reviewer `{reviewer}` in public brief",
            "boost_and_workflow": f"Bind track to owning agent `{role_id}` loading {skill_paths} with reviewer `{reviewer}`",
        },
    }


def resolve_skill_owners(
    root: Path, agents: dict[str, Any], schedule_wave_fn: Any, *,
    skills: list[str] | None = None, query: str = "", toolkit_catalog: dict[str, Any] | None = None, engine: str | None = None,
) -> dict[str, Any]:
    index = load_skill_index(root, agents, toolkit_catalog)
    requested = [s.strip().lower() for s in (skills or []) if s and s.strip()]
    unknown, known_req = [s for s in requested if s not in index], [s for s in requested if s in index]
    matched = match_skills_for_prompt(root, query, agents, toolkit_catalog=toolkit_catalog, engine=engine, explicit_skills=known_req)["matched_skills"]
    owning_roles, skills_by_role = [], {}
    for item in matched:
        owners = item["bound_roles"]
        targets = ([item["primary_owner"]] + [r for r in owners if r != item["primary_owner"]]) if (item["skill"] in known_req and item["primary_owner"]) else ([item["primary_owner"]] if item["primary_owner"] else owners)
        for rid in targets:
            if rid not in agents:
                continue
            if rid not in owning_roles:
                owning_roles.append(rid)
            rlist = skills_by_role.setdefault(rid, [])
            if not any(x["skill"] == item["skill"] for x in rlist):
                rlist.append({"skill": item["skill"], "relative_path": item["relative_path"], "match_reason": item["match_reason"]})
    wave_plan = schedule_wave_fn(root, owning_roles) if owning_roles else {"valid": True, "has_writer_conflicts": False, "conflicts": [], "scheduled_waves": [], "recommended_independent_reviewers": []}
    obj, writer_count = query.strip() or f"Execute {', '.join(known_req) or 'matched skills'}", sum(1 for r in owning_roles if not agents[r].read_only)
    return {"schema_version": SCHEMA_VERSION, "requested_skills": requested, "query": query.strip(), "unknown_skills": unknown, "matched_skills": matched, "owning_roles": owning_roles, "wave_plan": wave_plan, "dispatch_plans": [_dispatch_plan_for_role(r, agents[r], skills_by_role.get(r, []), obj, writer_count > 1) for r in owning_roles]}


def resolve_brief_skills(
    root: Path, role_id: str, objective: str, agents: dict[str, Any], *,
    requested_skills: list[str] | None = None, toolkit_catalog: dict[str, Any] | None = None, engine: str | None = None,
) -> list[dict[str, str]]:
    index = load_skill_index(root, agents, toolkit_catalog)
    activated: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in requested_skills or []:
        sname = raw.strip().lower()
        if not sname:
            continue
        entry = index.get(sname)
        if entry is None:
            raise ValueError(f"Unknown skill '{sname}'")
        if entry["bound_roles"] and role_id not in entry["bound_roles"]:
            raise ValueError(f"Skill '{sname}' is bound to {', '.join(entry['bound_roles'])}, not '{role_id}'; delegate to an owning agent instead")
        if sname not in seen:
            seen.add(sname)
            activated.append({"skill": sname, "relative_path": entry["relative_path"], "reason": "explicit_flag"})
    for item in match_skills_for_prompt(root, objective, agents, toolkit_catalog=toolkit_catalog, engine=engine)["matched_skills"]:
        sname = item["skill"]
        if sname not in seen and (role_id in item["bound_roles"] or not item["bound_roles"]):
            seen.add(sname)
            activated.append({"skill": sname, "relative_path": item["relative_path"], "reason": item["match_reason"]})
    return activated


def format_route_skill_markdown(result: dict[str, Any]) -> str:
    lines = ["# Skill-to-Agent Resolution", "", f"- **Requested Skills**: {', '.join(f'`{s}`' for s in result['requested_skills']) or 'none'} · **Owning Roles**: {', '.join(f'`{r}`' for r in result['owning_roles']) or 'none'}"]
    if result["unknown_skills"]:
        lines.append(f"- **Unknown Skills**: {', '.join(f'`{s}`' for s in result['unknown_skills'])}")
    if result["matched_skills"]:
        lines.extend(["", "## Matched Skills", ""])
        for m in result["matched_skills"]:
            lines.append(f"- **`{m['skill']}`** (`{m['relative_path']}` · `{m['match_reason']}`): owners={', '.join(f'`{r}`' for r in m['bound_roles']) or 'unassigned'}")
    if result["dispatch_plans"]:
        lines.extend(["", "## Multi-Provider Dispatch Plans", ""])
        for p in result["dispatch_plans"]:
            lines.extend([f"### `{p['role_id']}` (reviewer: `{p['independent_reviewer']}`)", f"- **Brief**: `{p['brief_command']}`"])
            for ch, text in p["channels"].items():
                lines.append(f"- **{ch}**: {text}")
    return "\n".join(lines)
