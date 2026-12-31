from __future__ import annotations

import json, re
from pathlib import Path
from typing import Any

from scripts import routing_guards as rg, vocab_translator as vt
from scripts.repository_frontmatter import parse_frontmatter

SCHEMA_VERSION = "1.0.0"
NEG_CLAUSE_RE = re.compile(r"\b(?:not\s+for|do\s+not\s+use\s+(?:for|when)|skip\s+(?:for|when)|instead\s+of|never\s+use\s+for)\b.*?(?:\.(?=\s|$)|\n|$)", re.I | re.S)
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

CATALOG_SECTIONS = (("upstream_skills", "upstream_skill"), ("workspace_skills", "workspace_skill"), ("ecosystem_tools", "ecosystem_tool"), ("global_skills_and_clis", "global_skill"))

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
    parsed = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
    if not parsed or parsed[0].get("name") != skill_md.parent.name:
        raise ValueError(f"{skill_md}: invalid skill metadata or mismatched name")
    data, _ = parsed
    desc = data.get("description")
    if not isinstance(desc, str) or not desc.strip():
        raise ValueError(f"{skill_md}: invalid skill description")
    return data["name"], desc.strip()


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
    if sname == "deep-research" and "studio_curator" in ordered:
        ordered.remove("studio_curator")
        ordered.insert(0, "studio_curator")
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
    return list(dict.fromkeys(dirs))


def load_skill_index(root: Path, agents: dict[str, Any], toolkit_catalog: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}

    def _register(sname: str, source: str, rel_path: str, desc: str, *, cat_roles: list[str] | None = None, engine: str = "all", api_gate: str = "none") -> None:
        key = sname.strip().lower()
        if not key:
            return
        if not re.fullmatch(r"[a-z0-9][a-z0-9_+-]*", key):
            raise ValueError(f"Invalid skill slug {key!r}")
        if rel_path and (rel_path.startswith(("/", "\\")) or ":" in rel_path or ".." in rel_path.replace("\\", "/").split("/")):
            raise ValueError(f"Skill path must be repository relative: {rel_path}")
        if key in index:
            if index[key]["source"] == "mounted_skill" and index[key]["relative_path"] == rel_path:
                index[key]["tokens"] = _tokenize(strip_negative_clauses(desc))
            if engine.lower() not in {"", "all", "multi"}:
                index[key]["engine"] = engine.lower()
            if api_gate and api_gate != "none":
                index[key]["api_gate"] = api_gate
            if not index[key]["bound_roles"] and cat_roles and index[key]["source"] != "local_skill":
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
        if mdir.name.lower() in index:
            continue
        skill_md = (mdir / "SKILL.md").resolve()
        rel = skill_md.relative_to(root.resolve()).as_posix()
        _register(mdir.name, "mounted_skill", rel, "")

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


def _requested_keys(requests: list[str] | None, index: dict[str, dict[str, Any]]) -> list[str]:
    names = {}
    for raw in requests or []:
        name = raw.strip().lower()
        if name:
            literal = name.replace("-", "_")
            names[literal if name not in index and literal in index else name] = None
    return list(names)


def _engine_allowed(entry_engine: str, target_engine: str | None) -> bool:
    if not target_engine:
        return True
    eng, val = target_engine.strip().lower(), (entry_engine or "all").strip().lower()
    return val in ("all", "multi", "", eng) or (val in ("blender", "dcc") and eng in ("godot", "unity", "unreal", "web", "custom"))


def match_skills_for_prompt(
    root: Path, prompt: str, agents: dict[str, Any], *,
    toolkit_catalog: dict[str, Any] | None = None, engine: str | None = None,
    explicit_skills: list[str] | None = None, index: dict[str, dict[str, Any]] | None = None,
    translation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if index is None:
        index = load_skill_index(root, agents, toolkit_catalog)
    prompt_clean = (prompt or "").strip()
    prompt_lower = prompt_clean.lower()
    requested = _requested_keys(explicit_skills, index)
    if unknown := [s for s in requested if s not in index]:
        raise ValueError(f"Unknown skills: {', '.join(unknown)}")
    precise = rg.precise_production_skill(translation or vt.translate(prompt_clean, root=root), index) if prompt_clean and not requested else ""
    candidates = requested or ([precise] if precise else index)
    prompt_tokens = _tokenize(prompt_clean)
    doc_freq: dict[str, int] = {}
    local_df: dict[str, int] = {}
    if not requested and not precise:
        for entry in index.values():
            is_local = entry["source"] == "local_skill"
            for tok in prompt_tokens & entry["tokens"]:
                doc_freq[tok] = doc_freq.get(tok, 0) + 1
                if is_local:
                    local_df[tok] = local_df.get(tok, 0) + 1

    matched: list[dict[str, Any]] = []
    for sname in candidates:
        entry = index[sname]
        if not requested and not _engine_allowed(entry["engine"], engine):
            continue
        score, reason = 0, ""
        if requested:
            score, reason = 20, "explicit_flag"
        elif precise:
            score, reason = 18, "production_vocabulary"
        else:
            literal = sname.replace("_", "-")
            slug = re.escape(sname) if literal in index else re.escape(sname).replace("_", "[-_]")
            slug_hit = re.search(rf"(?<![a-z0-9_-]){slug}(?![a-z0-9_-])", prompt_lower)
            parts = [p for p in sname.split("-") if p]
            phrase_hit = entry["source"] == "local_skill" and len(parts) >= 2 and all(len(p) >= 3 for p in parts) and " ".join(parts) in prompt_lower
            if sname == "scenario" and not ("scenario api" in prompt_lower or "paid scenario" in prompt_lower):
                continue
            if slug_hit or phrase_hit:
                score, reason = 14, "explicit_mention"
            elif entry["source"] == "local_skill":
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
        named = rg.choose_owner(entry["bound_roles"], "", prompt_clean)
        matched.append({
            "skill": sname, "source": entry["source"], "relative_path": entry["relative_path"],
            "bound_roles": list(entry["bound_roles"]), "api_gate": entry["api_gate"],
            "primary_owner": named or entry["primary_owner"],
            "team_signal": not named and not requested and not precise and (sname.isalnum() or reason != "explicit_mention"),
            "match_reason": reason, "score": score, "explicit": bool(requested) or reason == "explicit_mention",
        })

    matched.sort(key=lambda m: (-int(m["score"]), 0 if m["source"] == "local_skill" else 1, m["skill"]))
    selected = [m for m in matched if m["explicit"]] or matched[:6]

    role_boosts: dict[str, int] = {}
    role_signals: dict[str, list[str]] = {}
    role_matched_skills: dict[str, list[str]] = {}
    for m in selected:
        owner = m["primary_owner"]
        if not owner or m["api_gate"] != "none":
            continue
        role_matched_skills.setdefault(owner, []).append(m["skill"])
        for rid in m["bound_roles"] if m["team_signal"] else (owner,):
            boost = 14 if m["explicit"] else (6 if rid == owner else 4)
            role_boosts[rid] = min(24 if m["explicit"] else 10, role_boosts.get(rid, 0) + boost)
            role_signals.setdefault(rid, []).append(m["skill"])

    return {
        "matched_skills": [{k: v for k, v in item.items() if k not in ("explicit", "team_signal")} for item in selected],
        "role_boosts": role_boosts, "role_signals": role_signals, "role_matched_skills": role_matched_skills,
    }


def cross_harness_tool_map(tools: tuple[str, ...]) -> dict[str, dict[str, str]]:
    return {t: HARNESS_TOOL_MAP[t] for t in tools if t in HARNESS_TOOL_MAP}


def read_first(role_id: str, activated: list[dict[str, str]]) -> list[str]:
    return [f".gemini/agents/{role_id}.md", *(item["relative_path"] or item["skill"] for item in activated)]


def _dispatch_plan_for_role(role_id: str, rec: Any, role_skills: list[dict[str, str]], objective: str, reviewer: str, parallel_writers: bool) -> dict[str, Any]:
    names = [s["skill"] for s in role_skills]
    skill_csv, skill_paths = ",".join(names), ", ".join(s["relative_path"] or s["skill"] for s in role_skills)
    safe_obj = objective or f"Execute {', '.join(names)}"
    role_slug = role_id.replace("_", "-")
    swarm_ws = "inherit" if rec.read_only else ("share" if parallel_writers else "inherit")
    brief_cmd = f'python scripts/studio_orchestrator.py build-brief --role {role_id} --reviewer {reviewer} --objective "{safe_obj}"' + (f" --skills {skill_csv}" if skill_csv else "") + " --format markdown"
    return {
        "role_id": role_id, "agent_profile": f".gemini/agents/{role_id}.md", "activated_skills": role_skills,
        "read_first": read_first(role_id, role_skills), "read_only": rec.read_only, "write_globs": list(rec.write_globs),
        "independent_reviewer": reviewer, "brief_command": brief_cmd,
        "channels": {
            "gemini": f"`@{role_id}` or `invoke_subagent` using `.gemini/agents/{role_id}.md` and {skill_paths}",
            "claude": f"`Agent(subagent_type=\"{role_slug}\")` loading `.gemini/agents/{role_id}.md` and {skill_paths}",
            "openai_codex": f"`spawn_agent` using role `{role_id}` (`.gemini/agents/{role_id}.md`) and {skill_paths}",
            "cross_provider_t3": f"`delegate_task` with generated 7-part brief (`{role_id}`, {skill_paths})",
            "swarm": f"`swarm` worker `{role_slug}` (`workspace: \"{swarm_ws}\"`) with profile, {skill_paths}, write_globs, and reviewer `{reviewer}` in public brief",
            "boost_and_workflow": f"Bind track to owning agent `{role_id}` loading {skill_paths} with reviewer `{reviewer}`",
        },
    }


def _single_query_context(query: str, matches: list[dict[str, Any]], index: dict[str, Any], agents: dict[str, Any]) -> str:
    sentence = r"[A-Za-z0-9](?:[A-Za-z0-9 ]|(?<! )[/-](?=[A-Za-z0-9])|(?<=\d)\.(?=\d))*\.?"
    ambiguous = r"\b(?:scenario|paid|and|or|then|also|plus|but|while|before|after|next|meanwhile)\b"
    if len(matches) != 1 or len(query) > 240 or not re.fullmatch(sentence, query) or re.search(ambiguous, query, re.I):
        return ""

    def label(name: str) -> str:
        return " " + " ".join(re.findall("[a-z0-9]+", name.lower())) + " "

    context = label(query).replace(label(matches[0]["skill"]), " ", 1)
    return "" if any(label(name) in context for name in index.keys() | agents.keys()) else query.strip()


def resolve_skill_owners(
    root: Path, agents: dict[str, Any], schedule_wave_fn: Any, *,
    skills: list[str] | None = None, query: str = "", toolkit_catalog: dict[str, Any] | None = None, engine: str | None = None,
) -> dict[str, Any]:
    index = load_skill_index(root, agents, toolkit_catalog)
    requested = _requested_keys(skills, index)
    unknown = [s for s in requested if s not in index]
    matches = [] if unknown else match_skills_for_prompt(
        root, query, agents, engine=engine, explicit_skills=requested, index=index,
    )["matched_skills"]
    skills_by_role: dict[str, list[dict[str, str]]] = {}
    for item in matches:
        rid = item["primary_owner"]
        if rid in agents and item["api_gate"] == "none":
            skills_by_role.setdefault(rid, []).append({k: item[k] for k in ("skill", "relative_path", "match_reason")})
    roles = list(skills_by_role)
    wave_plan = schedule_wave_fn(root, roles, agents=agents) if roles else {
        "schema_version": SCHEMA_VERSION, "valid": True, "requested_roles": [], "unknown_roles": [], "has_writer_conflicts": False,
        "conflicts": [], "scheduled_waves": [], "reviewer_by_role": {}, "recommended_independent_reviewers": [],
    }
    parallel = {r for wave in wave_plan["scheduled_waves"] if wave["workspace_isolation"] == "share" for r in wave["roles"]}
    objective = "" if requested else _single_query_context(query, matches, index, agents)
    return {
        "schema_version": SCHEMA_VERSION, "requested_skills": requested, "query": query.strip(), "unknown_skills": unknown,
        "matched_skills": matches, "owning_roles": roles, "wave_plan": wave_plan,
        "dispatch_plans": [_dispatch_plan_for_role(r, agents[r], skills_by_role[r], objective, wave_plan["reviewer_by_role"][r], r in parallel) for r in roles],
    }


def resolve_brief_skills(
    root: Path, role_id: str, objective: str, agents: dict[str, Any], *,
    requested_skills: list[str] | None = None, toolkit_catalog: dict[str, Any] | None = None,
    engine: str | None = None, translation: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    matches = match_skills_for_prompt(root, objective, agents, toolkit_catalog=toolkit_catalog, engine=engine,
                                      explicit_skills=requested_skills, translation=translation)["matched_skills"]
    activated = []
    for item in matches:
        name, owners = item["skill"], item["bound_roles"]
        if item["api_gate"] != "none":
            if requested_skills:
                raise ValueError(f"{name} is advisory only. Require M0 budget, license approval and --confirm-m0-paid-api")
            continue
        if role_id not in owners:
            if requested_skills:
                raise ValueError(f"Skill '{name}' is bound to {', '.join(owners) or 'no studio role'}, not '{role_id}'")
            continue
        activated.append({"skill": name, "relative_path": item["relative_path"], "reason": item["match_reason"]})
    return activated


def format_route_skill_markdown(result: dict[str, Any]) -> str:
    lines = ["# Skill-to-Agent Resolution", "", f"- **Requested Skills**: {', '.join(f'`{s}`' for s in result['requested_skills']) or 'none'} · **Owning Roles**: {', '.join(f'`{r}`' for r in result['owning_roles']) or 'none'}"]
    if result["unknown_skills"]:
        lines.append(f"- **Unknown Skills**: {', '.join(f'`{s}`' for s in result['unknown_skills'])}")
    if result["matched_skills"]:
        lines.extend(["", "## Matched Skills", ""])
        for m in result["matched_skills"]:
            gate = "" if m["api_gate"] == "none" else f" (advisory only, {m['api_gate']})"
            lines.append(f"- **`{m['skill']}`** (`{m['relative_path']}` · `{m['match_reason']}`): owners={', '.join(f'`{r}`' for r in m['bound_roles']) or 'unassigned'}{gate}")
    if result["dispatch_plans"]:
        lines.extend(["", "## Multi-Provider Dispatch Plans", ""])
        for p in result["dispatch_plans"]:
            lines.extend([
                f"### `{p['role_id']}` (reviewer: `{p['independent_reviewer']}`)",
                f"- **Brief**: `{p['brief_command']}`",
                "- **Read first** " + ", ".join(f"`{path}`" for path in p["read_first"]),
                *(f"- **{ch}**: {text}" for ch, text in p["channels"].items()),
            ])
    return "\n".join(lines)
