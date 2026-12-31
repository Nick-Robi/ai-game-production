import argparse
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.check_repository import CORE_SHARED_STUDIO_SKILLS, VENDORED_STUDIO_SKILLS, parse_frontmatter

SCHEMA_VERSION = "1.0.0"
INDEX_PAGE = "COMMANDS_AND_SKILL_CALLS.md"
CATALOG_PAGE = "AGENT_CATALOG.md"
HOME_SOURCE = "README.md"
HOME_PAGE = "home"
SIDEBAR_PAGE = "_sidebar.md"
GITHUB_HOME_PAGE = "Home"
GITHUB_SIDEBAR_PAGE = "_Sidebar.md"
WIKI_PLATFORMS = {"gitlab": (HOME_PAGE, SIDEBAR_PAGE, "/-"), "github": (GITHUB_HOME_PAGE, GITHUB_SIDEBAR_PAGE, "")}
DEFAULT_BRANCH = "main"
PURPOSE_LIMIT = 240
SYNC_AUTHOR_NAME = "studio-wiki-sync"
SYNC_AUTHOR_EMAIL = "studio-wiki-sync@noreply.invalid"
DIRTY_SUFFIX = "+dirty"

GENERATED_BLOCK_RE = re.compile(r"(<!-- BEGIN GENERATED:([a-z0-9-]+) -->\n)(.*?)(<!-- END GENERATED:\2 -->)", re.DOTALL)
MD_LINK_RE = re.compile(r"(!?\[(?:[^\[\]]|\[[^\[\]]*\])*\])\(([^()\s]+)(\s+\"[^\"]*\")?\)")
FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
NAV_ROW_RE = re.compile(r"^\|\s*\[\*\*(.+?)\*\*\]\(([A-Za-z0-9_.-]+\.md)\)")
ACT_AS_RE = re.compile(r"Act as `([a-z0-9_]+)`")
SKILL_PATH_RE = re.compile(r"\.agents/skills/([a-z0-9-]+)/SKILL\.md")
SCRIPT_FALLBACK_PURPOSE = {
    "check_repository.py": "Validate repository structure, agent/skill/roster parity, wiki indexes, CLI references, and studio governance invariants.",
}
LIBRARY_MODULES = frozenset({"ai_asset_metrics.py", "asset_kit_retarget.py", "asset_kit_transforms.py", "blender_character_worker.py", "calibration_diff_oracle.py", "character_face_wrap.py", "character_mesh_segment.py", "character_retopo_guards.py", "check_telemetry_schema.py", "colab_compute_guards.py", "contract_reader.py", "desktop_computer_use_guards.py", "desktop_computer_use_win32.py", "done_delivery_gates.py", "extended_3d_guards.py", "gameplay_benchmark_ext.py", "humanoit_cleanroom_paths.py", "jump_physics.py", "mcp_fixtures.py", "memory_store_io.py", "memory_tx_io.py", "mobile_audit_helpers.py", "modular_character_guards.py", "modular_cloth_motion.py", "modular_garment_worker.py", "modular_hair_worker.py", "optimizer_identity.py", "option1_3d_guards.py", "outline_and_material_baker.py", "parametric_3d_dsl.py", "perception_io.py", "persistent_world_sim.py", "pipeline_asset_capabilities.py", "pipeline_color_metrics.py", "pipeline_cube_lut.py", "pipeline_experiment_stats.py", "pipeline_flash_duration.py", "pipeline_gltf_container.py", "pipeline_hunyuan_regions.py", "pipeline_mesh_checks.py", "pipeline_mesh_order.py", "pipeline_message_syntax.py", "pipeline_mobile_soak.py", "pipeline_pcm_wav.py", "pipeline_release_packaging.py", "pipeline_shader_checks.py", "pipeline_voice_qc.py", "pipeline_vork_scene.py", "playtest_oracles.py", "playtest_sim.py", "reference_image_audit.py", "repository_discovery.py", "repository_frontmatter.py", "routing_guards.py", "skeleton_canonical_56.py", "skill_routing.py", "studio_benchmark_fixtures.py", "studio_shell_commands.py", "tool_references.py", "ue58_guards.py", "ue_version_guards.py", "vocab_guards.py", "vocab_hook.py", "vocab_matcher.py", "vocab_retrieval.py", "vocab_translator.py", "vrm1_rig_guards.py", "vrm_neck_vertices.py"})
GITLAB_RESERVED_KEYS = frozenset({"variables", "workflow", "stages", "default", "include", "image", "services", "cache", "before_script", "after_script"})


def _cell(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value)).replace("|", "\\|").strip()


def summarize(text: str, limit: int = PURPOSE_LIMIT) -> str:
    clean = re.sub(r"\s+", " ", (text or "").replace("%%", "%")).strip()
    if len(clean) <= limit:
        return clean
    cut = clean[:limit]
    stop = max(cut.rfind(". "), cut.rfind("; "))
    if stop >= limit // 3:
        return cut[: stop + 1]
    return cut.rsplit(" ", 1)[0].rstrip(",;:") + "…"


def load_agents(root: Path) -> list[dict[str, Any]]:
    agents: list[dict[str, Any]] = []
    for profile in sorted((root / ".gemini/agents").glob("*.md")):
        parsed = parse_frontmatter(profile.read_text(encoding="utf-8"))
        meta = parsed[0] if parsed else {}
        skills = [str(s).strip() for s in meta.get("skills") or [] if str(s).strip()]
        tools = [str(t).strip() for t in meta.get("tools") or [] if str(t).strip()]
        mcp = [str(m).strip() for m in meta.get("mcp") or [] if str(m).strip()]
        write_globs = [str(g).strip() for g in meta.get("write_globs") or [] if str(g).strip()]
        agents.append({
            "id": str(meta.get("name") or profile.stem), "description": str(meta.get("description") or ""),
            "model": str(meta.get("model") or ""), "capability_tier": str(meta.get("capability_tier") or ""),
            "thinking_level": str(meta.get("thinking_level") or ""), "read_only": str(meta.get("read_only")).lower() == "true",
            "skills": skills, "tools": tools, "mcp": mcp, "write_globs": write_globs,
            "path": profile.relative_to(root).as_posix(),
        })
    return agents


def load_commands(root: Path) -> list[dict[str, Any]]:
    commands: list[dict[str, Any]] = []
    for toml_path in sorted((root / ".gemini/commands").glob("*.toml")):
        doc = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        prompt = str(doc.get("prompt") or "")
        role = ACT_AS_RE.search(prompt)
        commands.append({
            "command": f"/{toml_path.stem}", "description": str(doc.get("description") or ""),
            "role": role.group(1) if role else "", "skills": sorted(set(SKILL_PATH_RE.findall(prompt))),
            "path": toml_path.relative_to(root).as_posix(),
        })
    return commands


def load_skills(root: Path) -> list[dict[str, Any]]:
    skills: list[dict[str, Any]] = []
    for skill_md in sorted((root / ".agents/skills").glob("*/SKILL.md")):
        parsed = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        meta = parsed[0] if parsed else {}
        skills.append({"name": skill_md.parent.name, "description": str(meta.get("description") or ""), "path": skill_md.relative_to(root).as_posix()})
    return skills


def skill_category(name: str, role_skill_names: set[str]) -> str:
    if name in role_skill_names:
        return "role"
    if name in CORE_SHARED_STUDIO_SKILLS:
        return "core"
    if name in VENDORED_STUDIO_SKILLS:
        return "vendored"
    return "other"


def load_cli_commands(root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    scripts_dir = root / "scripts"
    for script in sorted(scripts_dir.glob("*.py")):
        if script.name.startswith("test_") or script.name == "__init__.py" or script.name in LIBRARY_MODULES:
            continue
        rel = f"scripts/{script.name}"
        parser = None
        if (root / "scripts").resolve() == (REPO_ROOT / "scripts").resolve():
            module = importlib.import_module(f"scripts.{script.stem}")
            builder = getattr(module, "build_parser", None)
            parser = builder() if callable(builder) else None
        if parser is None:
            rows.append({"script": rel, "subcommand": "", "purpose": SCRIPT_FALLBACK_PURPOSE.get(script.name, "")})
            continue
        sub_action = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
        if sub_action is None:
            rows.append({"script": rel, "subcommand": "", "purpose": parser.description or SCRIPT_FALLBACK_PURPOSE.get(script.name, "")})
            continue
        helps = {a.dest: a.help or "" for a in sub_action._choices_actions}
        for name, sub_parser in sub_action.choices.items():
            rows.append({"script": rel, "subcommand": name, "purpose": helps.get(name) or sub_parser.description or parser.description or ""})
    return rows


def load_ci_entry_points(root: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for wf in sorted((root / ".github/workflows").glob("*.yml")):
        text = wf.read_text(encoding="utf-8")
        name_m = re.search(r"^name:\s*['\"]?(.+?)['\"]?\s*$", text, re.MULTILINE)
        triggers = [t for t in ("push", "pull_request", "merge_group", "schedule", "workflow_dispatch") if re.search(rf"^\s{{2}}{t}:", text, re.MULTILINE)]
        rows.append({"system": "GitHub Actions", "entry": name_m.group(1) if name_m else wf.stem, "file": wf.relative_to(root).as_posix(), "trigger": ", ".join(triggers)})
    gitlab = root / ".gitlab-ci.yml"
    if gitlab.is_file():
        text = gitlab.read_text(encoding="utf-8")
        for match in re.finditer(r"^([A-Za-z0-9_][A-Za-z0-9_-]*):[ \t]*\n((?:[ \t].*(?:\n|$)|\n)*)", text + "\n", re.MULTILINE):
            job, block = match.groups()
            if job in GITLAB_RESERVED_KEYS:
                continue
            stage = re.search(r"^\s+stage:\s*(\S+)", block, re.MULTILINE)
            notes = [f"stage `{stage.group(1) if stage else 'test'}`"]
            mode_rule = re.search(r"\$PIPELINE_MODE == \"([a-z-]+)\"'\s*\n\s+when:\s*(\w+)", block)
            if mode_rule and mode_rule.group(2) == "never":
                notes.append(f"skipped when `PIPELINE_MODE={mode_rule.group(1)}`")
            elif mode_rule:
                notes.append(f"selected by `PIPELINE_MODE={mode_rule.group(1)}`, schedules, and scoped MRs")
            if "$WIKI_PUSH_TOKEN" in block:
                notes.append("default branch with `WIKI_PUSH_TOKEN` set")
            if re.search(r"when:\s*manual", block):
                notes.append("manual otherwise")
            rows.append({"system": "GitLab CI", "entry": job, "file": ".gitlab-ci.yml", "trigger": "; ".join(notes)})
    return rows


def build_index_blocks(root: Path) -> dict[str, str]:
    agents = load_agents(root)
    commands = load_commands(root)
    skills = load_skills(root)
    role_skill_names = {a["id"].replace("_", "-") for a in agents}
    routed: dict[str, list[str]] = {}
    for agent in agents:
        primary = agent["id"].replace("_", "-")
        for sk in [primary, *agent["skills"]]:
            routed.setdefault(sk, [])
            if agent["id"] not in routed[sk]:
                routed[sk].append(agent["id"])
    command_for_skill: dict[str, list[str]] = {}
    for cmd in commands:
        for sk in cmd["skills"]:
            command_for_skill.setdefault(sk, []).append(cmd["command"])

    slash = ["| Command | Acts as | Loads | Purpose |", "|---|---|---|---|"]
    for cmd in commands:
        loads = ", ".join(f"`{s}`" for s in cmd["skills"]) or "-"
        slash.append(f"| [`{cmd['command']}`](../{cmd['path']}) | `@{cmd['role']}` | {loads} | {_cell(summarize(cmd['description']))} |")

    agent_rows = ["| Call | Default model | Mode | Primary skill | Also loads | Purpose |", "|---|---|---|---|---|---|"]
    for agent in agents:
        primary = agent["id"].replace("_", "-")
        extra = ", ".join(f"`{s}`" for s in agent["skills"] if s != primary) or "-"
        mode = "read-only" if agent["read_only"] else "writer"
        agent_rows.append(f"| [`@{agent['id']}`](../{agent['path']}) | `{agent['model']}` | {mode} | `{primary}` | {extra} | {_cell(summarize(agent['description']))} |")

    cli_commands = load_cli_commands(root)
    cli_rows = ["| Command | Purpose |", "|---|---|"]
    for row in cli_commands:
        call = f"python {row['script']}" + (f" {row['subcommand']}" if row["subcommand"] else "")
        cli_rows.append(f"| `{call}` | {_cell(summarize(row['purpose']))} |")

    groups = {"role": [], "core": [], "vendored": [], "other": []}
    for skill in skills:
        groups[skill_category(skill["name"], role_skill_names)].append(skill)
    titles = {"role": "Role Discipline Playbooks", "core": "Core Shared Studio Workflows", "vendored": "Vendored Third-Party Skills", "other": "Other Skills"}
    skill_lines: list[str] = []
    for key in ("role", "core", "vendored", "other"):
        if not groups[key]:
            continue
        skill_lines += [f"#### {titles[key]} ({len(groups[key])})", "", "| Skill | Call via | Loaded by | Purpose |", "|---|---|---|---|"]
        for skill in groups[key]:
            agents_for = routed.get(skill["name"], [])
            calls = [f"`{c}`" for c in command_for_skill.get(skill["name"], [])]
            if skill["name"] in role_skill_names:
                calls.insert(0, f"`@{skill['name'].replace('-', '_')}`")
            elif agents_for:
                calls.append(f"`@{agents_for[0]}`")
            loaded_by = ", ".join(f"`{a}`" for a in agents_for[:6]) + (f" (+{len(agents_for) - 6})" if len(agents_for) > 6 else "")
            skill_lines.append(f"| [`{skill['name']}`](../{skill['path']}) | {' · '.join(calls) or '-'} | {loaded_by or '-'} | {_cell(summarize(skill['description']))} |")
        skill_lines.append("")

    ci_rows = ["| System | Entry point | Trigger | File |", "|---|---|---|---|"]
    for row in load_ci_entry_points(root):
        ci_rows.append(f"| {row['system']} | `{_cell(row['entry'])}` | {_cell(row['trigger'])} | [`{row['file']}`](../{row['file']}) |")

    counts = f"**{len(commands)}** slash commands · **{len(agents)}** agent calls · **{len(cli_commands)}** CLI commands · **{len(skills)}** skills"
    return {"counts": counts, "slash-commands": "\n".join(slash), "agent-calls": "\n".join(agent_rows), "cli-commands": "\n".join(cli_rows), "skill-calls": "\n".join(skill_lines).rstrip(), "ci-entry-points": "\n".join(ci_rows)}


def render_index(page_text: str, blocks: dict[str, str]) -> tuple[str, list[str]]:
    complete = {m.group(2) for m in GENERATED_BLOCK_RE.finditer(page_text)}
    missing = [k for k in blocks if k not in complete]

    def repl(m: re.Match[str]) -> str:
        key = m.group(2)
        return f"{m.group(1)}{blocks[key]}\n{m.group(4)}" if key in blocks else m.group(0)

    return GENERATED_BLOCK_RE.sub(repl, page_text), missing


def _load_pod_definitions() -> dict[str, dict[str, Any]]:
    try:
        mod = importlib.import_module("scripts.studio_orchestrator")
        pods = getattr(mod, "POD_DEFINITIONS", None)
        if isinstance(pods, dict):
            return pods
    except Exception:
        return {}
    return {}


def _load_tier_gemini_models(root: Path) -> dict[str, str]:
    catalog_path = root / "studio/model_catalog.json"
    if not catalog_path.is_file():
        return {}
    try:
        doc = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    profiles = doc.get("task_profiles")
    if not isinstance(profiles, dict):
        return {}
    out: dict[str, str] = {}
    for tier, cfg in profiles.items():
        if isinstance(cfg, dict) and isinstance(cfg.get("default_gemini_model"), str):
            out[str(tier)] = cfg["default_gemini_model"].strip()
    return out


def _render_agent_catalog_table(agents: list[dict[str, Any]], tier_models: dict[str, str]) -> list[str]:
    rows = ["| Role | Mode | Tier · Thinking | Advisory Gemini | Primary skill | Also loads | MCPs | Purpose |", "|---|---|---|---|---|---|---|---|"]
    for agent in agents:
        rid = agent["id"]
        mode = "read-only" if agent["read_only"] else "writer"
        tier = agent.get("capability_tier") or "-"
        thinking = agent.get("thinking_level") or "-"
        tier_col = f"`{tier}` · `{thinking}`" if tier != "-" or thinking != "-" else "-"
        advisory = tier_models.get(tier, agent.get("model") or "inherit")
        primary = rid.replace("_", "-")
        primary_col = f"`{primary}`" if primary in agent["skills"] else (f"`{agent['skills'][0]}`" if agent["skills"] else "-")
        extra = ", ".join(f"`{s}`" for s in agent["skills"] if s != primary) or "-"
        mcps = ", ".join(f"`{m}`" for m in agent.get("mcp") or []) or "-"
        rows.append(f"| [`{rid}`](../{agent['path']}) | {mode} | {tier_col} | `{advisory}` | {primary_col} | {extra} | {mcps} | {_cell(summarize(agent['description'], 110))} |")
    return rows


def build_agent_catalog_block(root: Path) -> str:
    agents = load_agents(root)
    by_id = {a["id"]: a for a in agents}
    tier_models = _load_tier_gemini_models(root)
    pods = _load_pod_definitions()
    lines: list[str] = [f"**{len(agents)}** studio agents in [`.gemini/agents/`](../.gemini/agents/).", ""]
    assigned: set[str] = set()
    for pod_info in pods.values():
        roles = [by_id[r] for r in pod_info.get("roles") or () if r in by_id]
        if not roles:
            continue
        lines.append(f"## {pod_info.get('label', 'Studio Pod')}")
        lines.append("")
        lines.extend(_render_agent_catalog_table(roles, tier_models))
        lines.append("")
        assigned.update(r["id"] for r in roles)
    remaining = [a for a in agents if a["id"] not in assigned]
    if remaining:
        if assigned:
            lines.extend(["## Additional Roles", ""])
        lines.extend(_render_agent_catalog_table(remaining, tier_models))
        lines.append("")
    return "\n".join(lines).rstrip()


def update_index(root: Path, *, write: bool) -> dict[str, Any]:
    page = root / "wiki" / INDEX_PAGE
    current = page.read_text(encoding="utf-8")
    rendered, missing = render_index(current, build_index_blocks(root))
    index_stale = rendered != current
    if write and index_stale:
        page.write_text(rendered, encoding="utf-8")

    cat_page = root / "wiki" / CATALOG_PAGE
    cat_stale = False
    cat_missing: list[str] = []
    if cat_page.is_file():
        cat_current = cat_page.read_text(encoding="utf-8")
        cat_rendered, cat_missing = render_index(cat_current, {"agent-catalog": build_agent_catalog_block(root)})
        cat_stale = cat_rendered != cat_current
        if write and cat_stale:
            cat_page.write_text(cat_rendered, encoding="utf-8")

    any_stale = index_stale or cat_stale
    result: dict[str, Any] = {
        "page": page.relative_to(root).as_posix(),
        "stale": any_stale and not write,
        "updated": any_stale and write,
        "missing_blocks": [*missing, *cat_missing],
    }
    if cat_page.is_file():
        result["catalog_page"] = cat_page.relative_to(root).as_posix()
    return result


def _platform_spec(platform: str) -> tuple[str, str, str]:
    if platform not in WIKI_PLATFORMS:
        raise ValueError(f"unsupported wiki platform: {platform}")
    return WIKI_PLATFORMS[platform]


def page_name_for(md_name: str, home_page: str = HOME_PAGE) -> str:
    return home_page if md_name == HOME_SOURCE else md_name[:-3]


def rewrite_link(target: str, source_dir: Path, root: Path, project_url: str, branch: str, *, platform: str = "gitlab", raw: bool = False) -> str:
    if re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|//)", target, re.IGNORECASE):
        return target
    home_page, _, url_mid = _platform_spec(platform)
    path_part, sep, anchor = target.partition("#")
    if not path_part:
        return target
    wiki_dir = (root / "wiki").resolve()
    resolved = (source_dir / path_part).resolve()
    if resolved.parent == wiki_dir and resolved.suffix == ".md" and resolved.is_file():
        return page_name_for(resolved.name, home_page) + (f"#{anchor}" if sep else "")
    try:
        rel = resolved.relative_to(root.resolve()).as_posix()
    except ValueError:
        return target
    kind = "tree" if resolved.is_dir() or path_part.endswith("/") else ("raw" if raw and platform == "github" else "blob")
    url = f"{project_url}{url_mid}/{kind}/{branch}/{rel}".rstrip("/")
    return url + (f"#{anchor}" if sep else "")


def rewrite_markdown_links(text: str, source_dir: Path, root: Path, project_url: str, branch: str, *, platform: str = "gitlab") -> str:
    out: list[str] = []
    fence: str | None = None
    for line in text.split("\n"):
        if fence is not None:
            if re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + r",}[ \t]*", line):
                fence = None
            out.append(line)
            continue
        if fm := FENCE_RE.match(line):
            fence = fm.group(1)
            out.append(line)
            continue
        out.append(MD_LINK_RE.sub(lambda m: f"{m.group(1)}({rewrite_link(m.group(2), source_dir, root, project_url, branch, platform=platform, raw=m.group(1).startswith('!'))}{m.group(3) or ''})", line))
    return "\n".join(out)


def build_sidebar(root: Path, *, platform: str = "gitlab") -> str:
    home_page, _, _ = _platform_spec(platform)
    wiki_dir = root / "wiki"
    order: list[tuple[str, str]] = [(home_page, "Home")]
    seen = {HOME_SOURCE}
    home = wiki_dir / HOME_SOURCE
    if home.is_file():
        for line in home.read_text(encoding="utf-8").splitlines():
            m = NAV_ROW_RE.match(line)
            if m and (wiki_dir / m.group(2)).is_file() and m.group(2) not in seen:
                seen.add(m.group(2))
                order.append((page_name_for(m.group(2), home_page), m.group(1)))
    for md in sorted(wiki_dir.glob("*.md")):
        if md.name not in seen:
            title_m = re.search(r"^#\s+(.+)$", md.read_text(encoding="utf-8"), re.MULTILINE)
            order.append((page_name_for(md.name, home_page), title_m.group(1).strip() if title_m else md.stem))
    return "### Studio Wiki\n\n" + "\n".join(f"- [{title}]({page})" for page, title in order) + "\n"


def _render_pages(root: Path, project_url: str, branch: str = DEFAULT_BRANCH, commit: str = "", *, platform: str = "gitlab") -> dict[str, str]:
    home_page, sidebar_page, url_mid = _platform_spec(platform)
    project_url = normalize_project_url(project_url)
    wiki_dir = root / "wiki"
    pages: dict[str, str] = {}
    for md in sorted(wiki_dir.glob("*.md")):
        body = rewrite_markdown_links(md.read_text(encoding="utf-8").replace("\r\n", "\n"), wiki_dir, root, project_url, branch, platform=platform).rstrip("\n")
        source_url = f"{project_url}{url_mid}/blob/{branch}/wiki/{md.name}"
        stamp = f" at `{commit_label(commit)}`" if commit else ""
        footer = f"\n\n---\n\n_Synced from [`wiki/{md.name}`]({source_url}){stamp} by `scripts/wiki_sync.py`. Edit the repository copy; direct wiki edits are overwritten on the next sync._\n"
        pages[f"{page_name_for(md.name, home_page)}.md"] = body + footer
    pages[sidebar_page] = build_sidebar(root, platform=platform)
    return pages


def render_gitlab_pages(root: Path, project_url: str, branch: str = DEFAULT_BRANCH, commit: str = "") -> dict[str, str]:
    return _render_pages(root, project_url, branch, commit, platform="gitlab")


def render_github_pages(root: Path, project_url: str, branch: str = DEFAULT_BRANCH, commit: str = "") -> dict[str, str]:
    return _render_pages(root, project_url, branch, commit, platform="github")


def _git(args: list[str], cwd: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    proc = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=300, check=False)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {proc.stderr.strip()[:400]}")
    return proc


def normalize_project_url(remote: str) -> str:
    url = (remote or "").strip()
    ssh = re.match(r"^(?:ssh://)?git@([^:/]+)[:/](.+?)(?:\.git)?/?$", url)
    if ssh:
        url = f"https://{ssh.group(1)}/{ssh.group(2)}"
    url = re.sub(r"(?i)^((?:https?|ssh|git)://)[^/?#]*@", r"\1", url)
    return re.sub(r"\.git/?$", "", url).rstrip("/")


def detect_project_url(root: Path) -> str:
    env_url = os.environ.get("CI_PROJECT_URL", "").strip()
    if env_url:
        return normalize_project_url(env_url)
    gh_srv, gh_repo = os.environ.get("GITHUB_SERVER_URL", "").strip(), os.environ.get("GITHUB_REPOSITORY", "").strip()
    if gh_srv and gh_repo:
        return f"{gh_srv.rstrip('/')}/{gh_repo.strip('/')}"
    proc = _git(["remote", "get-url", "origin"], root, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise ValueError("cannot detect project URL; pass --project-url")
    return normalize_project_url(proc.stdout)


def detect_commit(root: Path) -> str:
    env_sha = os.environ.get("CI_COMMIT_SHA", "").strip()
    if env_sha:
        return env_sha
    proc = _git(["rev-parse", "HEAD"], root, check=False)
    if proc.returncode != 0:
        return ""
    dirty = _git(["status", "--porcelain", "--", "wiki"], root, check=False).stdout.strip()
    return proc.stdout.strip() + (DIRTY_SUFFIX if dirty else "")


def commit_label(commit: str) -> str:
    if commit.endswith(DIRTY_SUFFIX):
        return f"uncommitted changes on top of {commit[:12]}"
    return commit[:12]


def _publish_wiki(root: Path, *, project_url: str, wiki_url: str, branch: str = DEFAULT_BRANCH, push: bool = False, prune: bool = False, message: str | None = None, platform: str = "gitlab") -> dict[str, Any]:
    project_url = normalize_project_url(project_url)
    commit = detect_commit(root)
    pages = _render_pages(root, project_url, branch, commit, platform=platform)
    with tempfile.TemporaryDirectory(prefix="wiki-sync-") as tmp:
        clone = Path(tmp) / "wiki"
        _git(["clone", "-q", "--depth", "1", wiki_url, str(clone)], Path(tmp))
        _git(["config", "core.autocrlf", "false"], clone)
        removed: list[str] = []
        existing = {p.name for p in clone.glob("*.md")}
        for stale in sorted(existing - set(pages)):
            if prune:
                (clone / stale).unlink()
                removed.append(stale)
        for name, text in pages.items():
            (clone / name).write_bytes(text.encode("utf-8"))
        _git(["add", "-A"], clone)
        status = _git(["status", "--porcelain"], clone).stdout.splitlines()
        changed = sorted(line[3:] for line in status if line.strip())
        result: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION, "wiki_url": re.sub(r"//[^/?#]*@", "//", wiki_url),
            "project_url": project_url, "source_commit": commit, "pages": sorted(pages),
            "changed": changed, "unmanaged_pages": sorted(existing - set(pages) - set(removed)),
            "removed": removed, "pushed": False,
        }
        if not changed or not push:
            return result
        has_email = bool(_git(["config", "user.email"], clone, check=False).stdout.strip())
        identity = [] if has_email else ["-c", f"user.name={SYNC_AUTHOR_NAME}", "-c", f"user.email={SYNC_AUTHOR_EMAIL}"]
        commit_msg = message or f"Sync studio wiki from repository wiki/ @ {commit_label(commit) or 'working tree'}"
        _git([*identity, "commit", "-q", "-m", commit_msg], clone)
        _git(["push", "-q", "origin", "HEAD"], clone)
        result["pushed"] = True
        return result


def publish_gitlab(root: Path, *, project_url: str, wiki_url: str, branch: str = DEFAULT_BRANCH, push: bool = False, prune: bool = False, message: str | None = None) -> dict[str, Any]:
    return _publish_wiki(root, project_url=project_url, wiki_url=wiki_url, branch=branch, push=push, prune=prune, message=message, platform="gitlab")


def publish_github(root: Path, *, project_url: str, wiki_url: str, branch: str = DEFAULT_BRANCH, push: bool = False, prune: bool = False, message: str | None = None) -> dict[str, Any]:
    return _publish_wiki(root, project_url=project_url, wiki_url=wiki_url, branch=branch, push=push, prune=prune, message=message, platform="github")


def _add_common_wiki_args(p: argparse.ArgumentParser, label: str) -> None:
    p.add_argument("--project-url", help=f"{label} project URL (default: CI_PROJECT_URL, GITHUB_REPOSITORY, or origin remote)")
    p.add_argument("--branch", default=DEFAULT_BRANCH, help="Branch used for repository file links")
    p.add_argument("--root", default=str(REPO_ROOT), help="Studio repository root")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wiki_sync.py", description="Generate the commands & skill-calls wiki index and render/publish wiki/ to GitLab or GitHub project wikis.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_index = sub.add_parser("index", help="Regenerate the generated blocks of wiki/COMMANDS_AND_SKILL_CALLS.md and wiki/AGENT_CATALOG.md (or --check for drift)")
    p_index.add_argument("--check", action="store_true", help="Exit 1 when the index is stale instead of writing it")
    p_index.add_argument("--root", default=str(REPO_ROOT), help="Studio repository root")
    for cmd, label, home_name, side_name in (("build-gitlab", "GitLab", "home.md", "_sidebar.md"), ("build-github", "GitHub", "Home.md", "_Sidebar.md")):
        p_build = sub.add_parser(cmd, help=f"Render wiki/ into {label} wiki pages ({home_name}, {side_name}, rewritten links) in an output directory")
        p_build.add_argument("--out", required=True, help="Output directory (created if missing)")
        _add_common_wiki_args(p_build, label)
    for cmd, label in (("publish-gitlab", "GitLab"), ("publish-github", "GitHub")):
        p_pub = sub.add_parser(cmd, help=f"Clone the {label} project wiki, sync rendered pages, and push only with --push")
        p_pub.add_argument("--wiki-url", help="Wiki git URL (default: <project-url>.wiki.git)")
        p_pub.add_argument("--push", action="store_true", help="Commit and push changes (otherwise dry run)")
        p_pub.add_argument("--prune", action="store_true", help="Delete wiki pages that no longer exist in wiki/")
        p_pub.add_argument("--fail-on-drift", action="store_true", help="Exit 1 on a dry run when the published wiki differs")
        p_pub.add_argument("--message", help="Wiki commit message")
        _add_common_wiki_args(p_pub, label)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    root = Path(args.root).resolve()
    try:
        if args.command == "index":
            result = update_index(root, write=not args.check)
            print(json.dumps(result, indent=2))
            return 1 if result["missing_blocks"] or result["stale"] else 0
        if args.command.startswith("build-"):
            plat = args.command.split("-", 1)[1]
            project_url = args.project_url or detect_project_url(root)
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            pages = _render_pages(root, project_url, args.branch, detect_commit(root), platform=plat)
            for name, text in pages.items():
                (out / name).write_bytes(text.encode("utf-8"))
            print(json.dumps({"out": str(out), "pages": sorted(pages)}, indent=2))
            return 0
        if args.command.startswith("publish-"):
            plat = args.command.split("-", 1)[1]
            project_url = (args.project_url or detect_project_url(root)).rstrip("/")
            wiki_url = args.wiki_url or f"{project_url}.wiki.git"
            result = _publish_wiki(root, project_url=project_url, wiki_url=wiki_url, branch=args.branch, push=args.push, prune=args.prune, message=args.message, platform=plat)
            print(json.dumps(result, indent=2))
            return 1 if args.fail_on_drift and result["changed"] and not result["pushed"] else 0
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
