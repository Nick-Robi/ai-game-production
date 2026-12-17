import json, posixpath, re, subprocess, sys, tomllib
from collections import deque
from pathlib import Path
from typing import Any
from urllib.parse import unquote

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.option1_3d_guards import load_all_mcp_servers
from scripts.repository_discovery import (
    PINNED_MODEL_RE,
    GENERIC_MODEL_ID_RE,
    DEPRECATED_GEMINI_RE,
    VALID_CAPABILITY_TIERS,
    VALID_PROVIDER_POLICIES,
    CORE_SHARED_STUDIO_SKILLS,
    VENDORED_STUDIO_SKILLS,
    _extract_flag_literals,
    _is_argparser_call,
    _is_add_help_false,
    _resolve_loop_subcmds,
    _scan_helper_stmts,
    _iter_function_defs,
    _collect_parser_helper_flags,
    _walk_cli_scope,
    _discover_script_cli_specs,
    _strip_inline_comment,
    _unquote,
    parse_frontmatter,
)

GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")

SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)

VALID_THINKING_LEVELS = frozenset({"low", "medium", "high", "xhigh"})
ALLOWED_SWARM_PROVIDERS = frozenset({"claude", "openai", "xai"})

REQUIRED_ROLE_SKILL_SECTIONS = (
    "Scope",
    "Raw Starting Material",
    "Core Frameworks & Mental Models",
    "Unprompted Expert Practices",
    "Workflow & Processes",
    "Industry Tools & Standards",
    "Studio Standards",
    "Verify",
)

RAW_MATERIAL_RE = re.compile(r"raw\s+starting\s+material", re.IGNORECASE)
UNPROMPTED_PRACTICES_RE = re.compile(r"unprompted\s+expert\s+practices", re.IGNORECASE)
EXTERNAL_ORACLE_RE = re.compile(r"external\s+ground[- ]truth\s+oracle", re.IGNORECASE)
SCRIPT_REF_RE = re.compile(r"(?<![A-Za-z0-9_./-])scripts/([A-Za-z0-9_-]+\.py)\b")
NODE_SCRIPT_REF_RE = re.compile(r"(?<![A-Za-z0-9_./-])scripts/([A-Za-z0-9_-]+\.ts|test_[A-Za-z0-9_-]+\.mjs)\b")
CLI_INVOCATION_RE = re.compile(
    r"(?P<py>(?:python3?|py)(?:[ \t]+-[A-Za-z0-9]+)*[ \t]+)?(?<![A-Za-z0-9_./-])(?:\./)?scripts/(?P<script>[A-Za-z0-9_-]+\.py)(?=[ \t])"
)
CLI_FLAG_RE = re.compile(r"(?:(?<=^)|(?<=[ \t\[({|]))(--[A-Za-z][A-Za-z0-9_-]*|-[A-Za-z])(?=$|[ \t=\])}|,;.:])")
MD_FILENAME_RE = re.compile(r"(?<![A-Za-z0-9_./-])((?:(?:\.\.?/)+|\.)?[A-Za-z0-9_][A-Za-z0-9_./-]*\.md)\b")
INLINE_CODE_MD_LINK_RE = re.compile(r"^\s*!?\[[^\n]+\]\([^\n]+\)\s*$")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

_EXTERNAL_MD_FILENAMES = frozenset({
    "AGENTS.local.md", "AGENTS.md", "ASSETS.md", "BRIEF.md", "CHANGELOG.md", "CLAUDE.md",
    "CODE_OF_CONDUCT.md", "CONTRIBUTING.md", "DESIGN.md", "DEVOPS.md", "GEMINI.md", "LICENSE.md",
    "NOTICE.md", "PLAN.md", "PRODUCT.md", "PRODUCTION.md", "QUARANTINE-MANIFEST.md", "README.md",
    "ROSTER.md", "SECURITY.md", "SKILL.md", "THIRD_PARTY_NOTICES.md", "VOICE.md", "WORKBOARD.md",
    "handoff.md", "plan.md", "rehab-plan.md",
})

_PROSE_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "before", "by", "can", "checks", "confirming",
    "confirms", "enforces", "exits", "fails", "for", "from", "if", "in", "into", "is", "it",
    "logs", "must", "not", "of", "on", "or", "parses", "passes", "proves", "proving", "rejects",
    "reports", "requires", "returns", "runs", "scans", "should", "supports", "tests", "that",
    "the", "to", "uses", "validates", "verifies", "via", "vs", "when", "where", "which", "while",
    "will", "with", "without", "writes",
})

REQUIRED_STUDIO_FILES = (
    "GEMINI.md",
    "PRODUCTION.md",
    "handoff.md",
    "studio/ROSTER.md",
    "studio/WORKBOARD.md",
    "studio/ASSETS.md",
    "studio/DEVOPS.md",
    "studio/SECURITY.md",
    "studio/VOICE.md",
)

UNRENDERED_TEMPLATE_RE = re.compile(r"\{%|%\}|\{\{|\}\}")
PERSONAL_PATH_RE = re.compile(r"(?:[A-Za-z]:\\(?:Users|Unreal)\\|/Users/[^/\s]+|/home/[^/\s]+)")


def _fence_transition(line: str, fence_char: str | None, fence_len: int) -> tuple[bool, str | None, int]:
    fence_match = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
    if not fence_match:
        return False, fence_char, fence_len
    marker = fence_match.group(1)
    rest = line[fence_match.end():]
    if fence_char is None:
        if marker[0] == "`" and "`" in rest:
            return False, None, 0
        return True, marker[0], len(marker)
    if marker[0] == fence_char and len(marker) >= fence_len and not rest.strip():
        return True, None, 0
    return False, fence_char, fence_len


def strip_fenced_code(text: str) -> str:
    out: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in text.replace("\r\n", "\n").splitlines():
        toggled, fence_char, fence_len = _fence_transition(line, fence_char, fence_len)
        if toggled or fence_char is not None:
            continue
        out.append(line)
    return "\n".join(out)


def has_unrendered_template(text: str) -> bool:
    stripped = strip_fenced_code(text)
    return bool(UNRENDERED_TEMPLATE_RE.search(stripped))


def _strip_comments(text: str) -> str:
    return HTML_COMMENT_RE.sub("", text).strip()


def _has_substantive_prose(text: str) -> bool:
    return bool(re.search(r"[A-Za-z0-9]", _strip_comments(text)))


def parse_markdown_sections_detailed(text: str) -> tuple[dict[str, str], dict[str, str], list[str]]:
    normalized = text.replace("\r\n", "\n")
    raw_sections: dict[str, list[str]] = {}
    prose_sections: dict[str, list[str]] = {}
    duplicates: list[str] = []
    current: str | None = None
    fence_char: str | None = None
    fence_len = 0
    for line in normalized.splitlines():
        toggled, fence_char, fence_len = _fence_transition(line, fence_char, fence_len)
        if toggled or fence_char is not None:
            if current is not None:
                raw_sections[current].append(line)
            continue
        match = re.match(r"^##\s+(.+)$", line)
        if match:
            heading = match.group(1).strip()
            if heading in raw_sections:
                duplicates.append(heading)
            else:
                raw_sections[heading] = []
                prose_sections[heading] = []
            current = heading
            continue
        if current is not None:
            raw_sections[current].append(line)
            prose_sections[current].append(line)
    return (
        {h: "\n".join(lines).strip() for h, lines in raw_sections.items()},
        {h: _strip_comments("\n".join(lines)) for h, lines in prose_sections.items()},
        duplicates,
    )


def parse_markdown_sections(text: str) -> dict[str, str]:
    raw_sections, _, _ = parse_markdown_sections_detailed(text)
    return raw_sections


def _join_shell_continuations(text: str) -> list[tuple[str, bool]]:
    logical: list[tuple[str, bool]] = []
    buf = ""
    buf_in_fence = False
    fence_char: str | None = None
    fence_len = 0
    for line in text.replace("\r\n", "\n").splitlines():
        toggled, fence_char, fence_len = _fence_transition(line, fence_char, fence_len)
        if toggled:
            if buf:
                logical.append((buf, buf_in_fence))
                buf = ""
            continue
        in_fence = fence_char is not None
        if buf:
            buf = f"{buf} {line.lstrip()}"
        else:
            buf = line
            buf_in_fence = in_fence
        if buf.rstrip().endswith("\\"):
            buf = buf.rstrip()[:-1]
        else:
            logical.append((buf, buf_in_fence))
            buf = ""
    if buf:
        logical.append((buf, buf_in_fence))
    return logical


def _enclosing_code_span_end(line: str, pos: int) -> int | None:
    i = 0
    n = len(line)
    while i < n:
        if line[i] == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            run_len = j - i
            k = j
            close_start = -1
            while k < n:
                if line[k] == "`":
                    m = k
                    while m < n and line[m] == "`":
                        m += 1
                    if m - k == run_len:
                        close_start = k
                        k = m
                        break
                    k = m
                else:
                    k += 1
            if close_start != -1:
                if j <= pos < close_start:
                    return close_start
                i = k
                continue
            i = j
        else:
            i += 1
    return None


def _isolate_cli_tail(tail: str, code_span_rel_end: int | None, in_fence: bool) -> str:
    if code_span_rel_end is not None:
        tail = tail[:code_span_rel_end]
    elif not in_fence:
        for prose_sep in ("`", "(", ")", ", ", ". "):
            idx = tail.find(prose_sep)
            if idx != -1:
                tail = tail[:idx]
    for sep in (" && ", " || ", ";", " | ", " #"):
        idx = tail.find(sep)
        if idx != -1:
            tail = tail[:idx]
    nxt = re.search(r"\b(?:(?:python3?|py)(?:\s+-[A-Za-z0-9]+)*\s+)?(?:\./)?scripts/", tail)
    if nxt:
        tail = tail[: nxt.start()]
    bare = re.search(r"(?:^|\s)--(?:\s|$)", tail)
    if bare:
        tail = tail[: bare.start()]
    return re.sub(r'"[^"]*"|(?<![A-Za-z0-9_])\'[^\']*\'', ' "" ', tail)


def _extract_leading_flag(token: str) -> str | None:
    stripped = token.lstrip("[({|")
    m = re.match(r"^(--[A-Za-z][A-Za-z0-9_-]*|-[A-Za-z])(?=$|[=\])}|,;.:])", stripped)
    return m.group(1) if m else None


def _validate_script_refs(
    text: str,
    rel_label: str,
    scripts_dir: Path,
    cli_specs: dict[str, tuple[dict[str, set[str]], set[str]]],
    skill_dir: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    local_scripts_dir = (skill_dir / "scripts") if skill_dir is not None else None
    for script_name in sorted(set(SCRIPT_REF_RE.findall(text))):
        if not (scripts_dir / script_name).is_file() and not (
            local_scripts_dir is not None and (local_scripts_dir / script_name).is_file()
        ):
            errors.append(f"{rel_label}: references missing script 'scripts/{script_name}'")
    if any(scripts_dir.glob("*.ts")) or any(scripts_dir.glob("*.mjs")):
        for node_script in sorted(set(NODE_SCRIPT_REF_RE.findall(text))):
            if not (scripts_dir / node_script).is_file() and not (
                local_scripts_dir is not None and (local_scripts_dir / node_script).is_file()
            ):
                errors.append(f"{rel_label}: references missing script 'scripts/{node_script}'")

    if not cli_specs:
        return errors

    reported_cli: set[tuple[str, str, str]] = set()
    for line, in_fence in _join_shell_continuations(text):
        for match in CLI_INVOCATION_RE.finditer(line):
            script_name = match.group("script")
            if script_name not in cli_specs:
                continue
            subcmd_flags, top_flags = cli_specs[script_name]
            is_python_cmd = bool(match.group("py"))
            code_end = None if in_fence else _enclosing_code_span_end(line, match.start())
            if not (is_python_cmd or code_end is not None or in_fence):
                continue

            code_rel_end = None if code_end is None else max(0, code_end - match.end())
            unquoted = _isolate_cli_tail(line[match.end() :], code_rel_end, in_fence)
            tokens = unquoted.strip().split()
            if not tokens:
                continue

            if subcmd_flags:
                first_flag = _extract_leading_flag(tokens[0])
                if first_flag is not None:
                    if first_flag not in top_flags:
                        key = (script_name, "", first_flag)
                        if key not in reported_cli:
                            reported_cli.add(key)
                            errors.append(
                                f"{rel_label}: 'scripts/{script_name}' requires a subcommand before '{first_flag}'"
                            )
                        continue
                    active_subcmd: str | None = None
                    for tok in tokens:
                        tok_flag = _extract_leading_flag(tok)
                        if active_subcmd is None:
                            if tok_flag is not None:
                                if tok_flag not in top_flags:
                                    key = (script_name, "", tok_flag)
                                    if key not in reported_cli:
                                        reported_cli.add(key)
                                        errors.append(
                                            f"{rel_label}: invalid flag '{tok_flag}' for 'scripts/{script_name}'"
                                        )
                            else:
                                cand = tok.rstrip(",;.:")
                                if cand in subcmd_flags:
                                    active_subcmd = cand
                        elif tok_flag is not None and tok_flag not in subcmd_flags[active_subcmd]:
                            key = (script_name, active_subcmd, tok_flag)
                            if key not in reported_cli:
                                reported_cli.add(key)
                                errors.append(
                                    f"{rel_label}: invalid flag '{tok_flag}' for 'scripts/{script_name} {active_subcmd}'"
                                )
                    continue

                subcmd_cand = tokens[0].rstrip(",;.:")
                if subcmd_cand in subcmd_flags:
                    allowed = subcmd_flags[subcmd_cand]
                    first_end = unquoted.find(tokens[0]) + len(tokens[0])
                    for flag in CLI_FLAG_RE.findall(unquoted[first_end:]):
                        key = (script_name, subcmd_cand, flag)
                        if flag not in allowed and key not in reported_cli:
                            reported_cli.add(key)
                            errors.append(
                                f"{rel_label}: invalid flag '{flag}' for 'scripts/{script_name} {subcmd_cand}'"
                            )
                elif (
                    re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", subcmd_cand)
                    and subcmd_cand.lower() not in _PROSE_STOPWORDS
                ):
                    key = (script_name, subcmd_cand, "")
                    if key not in reported_cli:
                        reported_cli.add(key)
                        errors.append(f"{rel_label}: invalid subcommand '{subcmd_cand}' for 'scripts/{script_name}'")
            else:
                for flag in CLI_FLAG_RE.findall(unquoted):
                    key = (script_name, "", flag)
                    if flag not in top_flags and key not in reported_cli:
                        reported_cli.add(key)
                        errors.append(f"{rel_label}: invalid flag '{flag}' for 'scripts/{script_name}'")
    return errors


def _scan_markdown_links_line(line: str) -> tuple[list[tuple[str, str]], str]:
    if "](" not in line:
        return [], line
    n = len(line)
    bt_runs: list[tuple[int, int, int]] = []
    i = 0
    while i < n:
        if line[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if line[i] == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            bt_runs.append((i, j, j - i))
            i = j
        else:
            i += 1
    runs_by_len: dict[int, deque[tuple[int, int]]] = {}
    for start, end, rlen in bt_runs:
        runs_by_len.setdefault(rlen, deque()).append((start, end))
    disjoint_code: dict[int, tuple[int, int]] = {}
    cursor = 0
    for start, end, rlen in bt_runs:
        if start < cursor:
            continue
        q = runs_by_len[rlen]
        while q and q[0][0] <= start:
            q.popleft()
        if q:
            _, c_end = q.popleft()
            disjoint_code[start] = (end, c_end)
            cursor = c_end

    paren_end: dict[int, int] = {}
    pstack: list[int] = []
    i = 0
    while i < n:
        if i in disjoint_code:
            i = disjoint_code[i][1]
            continue
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "(":
            pstack.append(i)
        elif ch == ")" and pstack:
            paren_end[pstack.pop()] = i
        i += 1

    links: list[tuple[str, str]] = []
    strip_ranges: list[tuple[int, int]] = []
    brackets: list[tuple[int, bool]] = []
    i = 0
    while i < n:
        if i in disjoint_code:
            content_s, close_e = disjoint_code[i]
            delim_len = content_s - i
            inner = line[content_s : close_e - delim_len]
            if not brackets and INLINE_CODE_MD_LINK_RE.match(inner):
                strip_ranges.append((i, close_e))
            i = close_e
            continue
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            is_img = i > 0 and line[i - 1] == "!"
            brackets.append((i, is_img))
            i += 1
        elif ch == "]" and brackets:
            open_idx, is_img = brackets.pop()
            if i + 1 < n and line[i + 1] == "(" and (i + 1) in paren_end:
                close_p = paren_end[i + 1]
                span_start = open_idx - 1 if is_img else open_idx
                if not is_img:
                    links.append((line[open_idx + 1 : i], line[i + 2 : close_p]))
                strip_ranges.append((span_start, close_p + 1))
                brackets.clear()
                i = close_p + 1
            else:
                i += 1
        else:
            i += 1

    if not strip_ranges:
        return links, line
    strip_ranges.sort()
    parts: list[str] = []
    pos = 0
    for s, e in strip_ranges:
        if s > pos:
            parts.append(line[pos:s])
        if e > pos:
            parts.append(" ")
            pos = e
    if pos < n:
        parts.append(line[pos:])
    return links, "".join(parts)


def _companion_md_exists(ref: str, md_dir: Path, skill_dir: Path, root: Path) -> bool:
    candidates = [md_dir / ref, skill_dir / ref, root / ref]
    if "/" not in ref:
        candidates.extend([skill_dir / "references" / ref, skill_dir / "reference" / ref])
    for candidate in candidates:
        try:
            if candidate.is_file():
                return True
        except OSError:
            continue
    return False


def _validate_skill_links_and_refs(
    skill_dir: Path,
    root: Path,
    scripts_dir: Path | None = None,
    cli_specs: dict[str, tuple[dict[str, set[str]], set[str]]] | None = None,
) -> list[str]:
    errors: list[str] = []
    for md_path in sorted(skill_dir.rglob("*.md")):
        rel_in_skill = md_path.relative_to(skill_dir).as_posix()
        if skill_dir.name == "glsl-shader-toolkit" and (
            rel_in_skill.startswith("library/") or rel_in_skill == "credit.md"
        ):
            continue
        if md_path.name == "NOTICE.md":
            continue
        try:
            raw_text = md_path.read_text(encoding="utf-8")
        except OSError:
            continue
        rel_label = md_path.relative_to(root).as_posix()
        if scripts_dir is not None and cli_specs is not None and md_path.name != "SKILL.md":
            errors.extend(_validate_script_refs(raw_text, rel_label, scripts_dir, cli_specs, skill_dir=skill_dir))
        non_fenced = strip_fenced_code(raw_text)
        reported_links: set[str] = set()
        reported_refs: set[str] = set()
        prose_lines: list[str] = []

        for line in non_fenced.splitlines():
            line_links, stripped_line = _scan_markdown_links_line(line)
            prose_lines.append(stripped_line)
            for raw_label, raw_target_str in line_links:
                label = raw_label.strip().strip("`").strip()
                raw_target = raw_target_str.strip()
                target_part = re.split(r'\s+["\']', raw_target, maxsplit=1)[0].strip()
                target_clean = unquote(target_part.split("#", 1)[0].split("?", 1)[0].strip("<>"))
                if not target_clean or target_clean.startswith(("http://", "https://", "mailto:", "file:", "tel:", "data:", "#")):
                    continue
                if any(ch in target_clean for ch in ("<", ">", "{", "}")):
                    continue
                candidate = (root / target_clean.lstrip("/")) if target_clean.startswith("/") else (md_path.parent / target_clean)
                try:
                    exists = candidate.exists()
                except OSError:
                    exists = False
                if not exists:
                    if raw_target not in reported_links:
                        reported_links.add(raw_target)
                        errors.append(f"{rel_label}: broken relative markdown link '{raw_target}'")
                    continue

                if re.fullmatch(r"[A-Za-z0-9_./-]+\.md", label):
                    if (
                        label not in _EXTERNAL_MD_FILENAMES
                        and not _companion_md_exists(label, md_path.parent, skill_dir, root)
                    ):
                        if label not in reported_refs:
                            reported_refs.add(label)
                            errors.append(
                                f"{rel_label}: link label references missing companion doc '{label}' (target is '{target_clean}')"
                            )
                    elif (
                        target_clean.lower().endswith(".md")
                        and Path(label).name != Path(target_clean).name
                        and label not in reported_refs
                    ):
                        reported_refs.add(label)
                        errors.append(
                            f"{rel_label}: link label '{label}' does not match target '{target_clean}'"
                        )
                else:
                    label_clean = re.sub(r"https?://[^\s)>`\"']+", "", raw_label)
                    label_clean = re.sub(r"\{[A-Za-z0-9_.-]+\}", "", label_clean)
                    for m in MD_FILENAME_RE.finditer(label_clean):
                        ref = m.group(1)
                        if (
                            ref not in _EXTERNAL_MD_FILENAMES
                            and not ref.startswith((".impeccable/", ".unslop-anything/", ".unslopovich/", "PROJECT_ROOT/", "NNN-"))
                            and not _companion_md_exists(ref, md_path.parent, skill_dir, root)
                            and ref not in reported_refs
                        ):
                            reported_refs.add(ref)
                            errors.append(
                                f"{rel_label}: link label references missing companion doc '{ref}' (target is '{target_clean}')"
                            )

        cleaned = re.sub(r"https?://[^\s)>`\"']+", "", "\n".join(prose_lines))
        cleaned = re.sub(r"\{[A-Za-z0-9_.-]+\}", "", cleaned)
        for match in MD_FILENAME_RE.finditer(cleaned):
            ref = match.group(1)
            if ref in _EXTERNAL_MD_FILENAMES:
                continue
            if ref.startswith((".impeccable/", ".unslop-anything/", ".unslopovich/", "PROJECT_ROOT/", "NNN-")):
                continue
            if ref.endswith("/README.md") and not ref.startswith(("references/", "reference/")):
                continue
            if not _companion_md_exists(ref, md_path.parent, skill_dir, root) and ref not in reported_refs:
                reported_refs.add(ref)
                errors.append(f"{rel_label}: references missing companion doc '{ref}'")
    return errors


def roster_entries(roster: str) -> list[tuple[str, str]]:
    lines = iter(roster.splitlines())
    for line in lines:
        if re.match(r"^\s*\|\s*Role ID\s*\|", line):
            break

    entries: list[tuple[str, str]] = []
    for line in lines:
        if not line.lstrip().startswith("|"):
            break
        match = re.match(r"^\s*\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|", line)
        if match:
            entries.append((match[1], match[2].strip()))
    return entries


def validate_versions(root: Path) -> list[str]:
    errors: list[str] = []
    discovered: list[tuple[str, str]] = []

    for rel_pkg in ("game/package.json", "game/web/package.json"):
        pkg_path = root / rel_pkg
        if pkg_path.is_file():
            try:
                pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                errors.append(f"{rel_pkg}: invalid JSON")
                pkg = None
            if isinstance(pkg, dict):
                version = pkg.get("version")
                if not isinstance(version, str) or not SEMVER_RE.match(version):
                    errors.append(f"{rel_pkg}: missing or invalid semver version")
                else:
                    discovered.append((rel_pkg, version))
            elif pkg is not None:
                errors.append(f"{rel_pkg}: root must be a JSON object")

    game_init = root / "game/src/game/__init__.py"
    if game_init.is_file():
        match = re.search(
            r"""^__version__\s*(?::[^=]+)?=\s*["']([^"']+)["']""",
            game_init.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
        if not match:
            errors.append("game/src/game/__init__.py: missing __version__")
        elif not SEMVER_RE.match(match[1]):
            errors.append(f"game/src/game/__init__.py: invalid semver __version__ ({match[1]})")
        else:
            discovered.append(("game/src/game/__init__.py", match[1]))

    godot_proj = root / "game/project.godot"
    if godot_proj.is_file():
        g_match = re.search(
            r"""^config/version\s*=\s*"([^"]+)"\s*$""",
            godot_proj.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
        if g_match:
            if not SEMVER_RE.match(g_match[1]):
                errors.append(f"game/project.godot: invalid semver config/version ({g_match[1]})")
            else:
                discovered.append(("game/project.godot", g_match[1]))

    for rel_u in ("game/ProjectSettings/ProjectSettings.asset", "game/unity/ProjectSettings/ProjectSettings.asset"):
        unity_proj = root / rel_u
        if unity_proj.is_file():
            u_match = re.search(
                r"""^\s*bundleVersion:\s*([^\s#]+)\s*$""",
                unity_proj.read_text(encoding="utf-8"),
                re.MULTILINE,
            )
            if u_match:
                if not SEMVER_RE.match(u_match[1]):
                    errors.append(f"{rel_u}: invalid semver bundleVersion ({u_match[1]})")
                else:
                    discovered.append((rel_u, u_match[1]))

    for rel_ue in ("game/Config/DefaultGame.ini", "game/unreal/Config/DefaultGame.ini"):
        ue_ini = root / rel_ue
        if ue_ini.is_file():
            ue_match = re.search(
                r"""^ProjectVersion\s*=\s*([^\s;#]+)(?:\s*[;#].*)?$""",
                ue_ini.read_text(encoding="utf-8"),
                re.MULTILINE,
            )
            if ue_match:
                if not SEMVER_RE.match(ue_match[1]):
                    errors.append(f"{rel_ue}: invalid semver ProjectVersion ({ue_match[1]})")
                else:
                    discovered.append((rel_ue, ue_match[1]))

    cargo_toml = root / "game/Cargo.toml"
    if cargo_toml.is_file():
        in_pkg = False
        cargo_ver: str | None = None
        for raw_ln in cargo_toml.read_text(encoding="utf-8").splitlines():
            ln = raw_ln.split("#", 1)[0].strip()
            if not ln:
                continue
            if ln.startswith("[") and ln.endswith("]"):
                in_pkg = ln[1:-1].strip() in ("package", "workspace.package")
                continue
            if in_pkg:
                cm = re.match(r'^version\s*=\s*"([^"]+)"\s*$', ln)
                if cm:
                    cargo_ver = cm.group(1)
                    break
        if cargo_ver:
            if not SEMVER_RE.match(cargo_ver):
                errors.append(f"game/Cargo.toml: invalid semver version ({cargo_ver})")
            else:
                discovered.append(("game/Cargo.toml", cargo_ver))

    cmake_lists = root / "game/CMakeLists.txt"
    if cmake_lists.is_file():
        cm_match = re.search(
            r"""project\s*\([^)]*\bVERSION\s+([^\s)]+)""",
            cmake_lists.read_text(encoding="utf-8"),
            re.IGNORECASE | re.DOTALL,
        )
        if cm_match:
            if not SEMVER_RE.match(cm_match[1]):
                errors.append(f"game/CMakeLists.txt: invalid semver VERSION ({cm_match[1]})")
            else:
                discovered.append(("game/CMakeLists.txt", cm_match[1]))

    zig_zon = root / "game/build.zig.zon"
    if zig_zon.is_file():
        z_match = re.search(
            r"""\.version\s*=\s*"([^"]+)"\s*,?""",
            zig_zon.read_text(encoding="utf-8"),
        )
        if z_match:
            if not SEMVER_RE.match(z_match[1]):
                errors.append(f"game/build.zig.zon: invalid semver version ({z_match[1]})")
            else:
                discovered.append(("game/build.zig.zon", z_match[1]))

    if len(discovered) >= 2:
        anchor_path, anchor_ver = discovered[0]
        for other_path, other_ver in discovered[1:]:
            if other_ver != anchor_ver:
                if other_path == "game/src/game/__init__.py" and anchor_path == "game/package.json":
                    errors.append(
                        f"game/src/game/__init__.py: __version__ ({other_ver}) != game/package.json version ({anchor_ver})"
                    )
                else:
                    errors.append(
                        f"{other_path}: version ({other_ver}) != {anchor_path} version ({anchor_ver})"
                    )
    return errors


def _is_valid_model(model: Any) -> bool:
    if not isinstance(model, str) or not model.strip():
        return False
    cleaned = model.strip()
    if cleaned == "inherit":
        return True
    return bool(GENERIC_MODEL_ID_RE.match(cleaned)) and not bool(DEPRECATED_GEMINI_RE.match(cleaned))


def _norm_repo_relpath(raw: str) -> str:
    return posixpath.normpath(raw.strip().strip('"').replace("\\", "/")).lstrip("/")


def _parse_gitmodules(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not path.is_file():
        return result
    in_submodule = False
    cur_path: str | None = None
    cur_url: str | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            if in_submodule and cur_path:
                result[cur_path] = (cur_url or "").strip().strip('"').rstrip("/").removesuffix(".git")
            cur_path = None
            cur_url = None
            in_submodule = line.lower().startswith("[submodule ")
            continue
        if in_submodule and "=" in line:
            k, v = (part.strip() for part in line.split("=", 1))
            key_low = k.lower()
            if key_low == "path":
                cur_path = _norm_repo_relpath(v)
            elif key_low == "url":
                cur_url = v
    if in_submodule and cur_path:
        result[cur_path] = (cur_url or "").strip().strip('"').rstrip("/").removesuffix(".git")
    return result


def _read_gitlink_commits(root: Path, tools_prefix: str = "tools/3d-pipeline") -> dict[str, str] | None:
    if not (root / ".git").exists():
        return None
    try:
        proc = subprocess.run(
            ["git", "ls-files", "--stage", tools_prefix],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    gitlinks: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and parts[0] == "160000":
            gitlinks[_norm_repo_relpath(parts[3])] = parts[1].lower()
    return gitlinks


def _validate_tool_manifest(
    root: Path,
    manifest_rel: str,
    tools_prefix: str,
    *,
    require_license_conditions: bool = False,
    mcp_label: str = "3D pipeline",
) -> list[str]:
    manifest_path = root / manifest_rel
    if not manifest_path.is_file():
        return []
    errors: list[str] = []
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{manifest_rel}: invalid JSON ({exc})"]
    if not isinstance(doc, dict):
        return [f"{manifest_rel}: root must be a JSON object"]

    boundary = doc.get("boundary_policy")
    if not isinstance(boundary, dict) or boundary.get("never_ship_in_game") is not True:
        errors.append(f"{manifest_rel}: boundary_policy.never_ship_in_game must be true")

    repos = doc.get("repositories")
    if not isinstance(repos, list) or not repos:
        return errors + [f"{manifest_rel}: repositories must be a non-empty list"]

    manifest_submodules: dict[str, str] = {}
    manifest_commits: dict[str, str] = {}
    seen_ids: set[str] = set()
    for idx, entry in enumerate(repos):
        if not isinstance(entry, dict):
            errors.append(f"{manifest_rel}: repositories[{idx}] must be an object")
            continue
        rid = str(entry.get("id", "")).strip()
        if not rid:
            errors.append(f"{manifest_rel}: repositories[{idx}] missing id")
        elif rid in seen_ids:
            errors.append(f"{manifest_rel}: duplicate repository id '{rid}'")
        else:
            seen_ids.add(rid)
        for req_key in ("upstream", "clone_mode", "spdx_license", "commit"):
            val = entry.get(req_key)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"{manifest_rel}: repository '{rid or idx}' missing {req_key}")
        if require_license_conditions:
            lc = entry.get("license_conditions")
            if not isinstance(lc, dict) or not isinstance(lc.get("conditions"), list) or not lc.get("conditions"):
                errors.append(f"{manifest_rel}: repository '{rid or idx}' missing license_conditions.conditions")
        sub_guards = entry.get("embedded_subcomponent_guards")
        if sub_guards is not None:
            if not isinstance(sub_guards, list):
                errors.append(f"{manifest_rel}: repository '{rid or idx}' embedded_subcomponent_guards must be a list")
            else:
                for g_idx, g_obj in enumerate(sub_guards):
                    if not isinstance(g_obj, dict):
                        errors.append(
                            f"{manifest_rel}: repository '{rid or idx}' embedded_subcomponent_guards[{g_idx}] must be an object"
                        )
                        continue
                    for g_key in ("id", "spdx_license", "risk_class", "safe_staging_rule"):
                        g_val = g_obj.get(g_key)
                        if not isinstance(g_val, str) or not g_val.strip():
                            errors.append(
                                f"{manifest_rel}: repository '{rid or idx}' embedded_subcomponent_guards[{g_idx}] missing {g_key}"
                            )
                    if not isinstance(g_obj.get("allowed_in_game"), bool):
                        errors.append(
                            f"{manifest_rel}: repository '{rid or idx}' embedded_subcomponent_guards[{g_idx}] missing boolean allowed_in_game"
                        )
        commit_val = entry.get("commit")
        if isinstance(commit_val, str) and commit_val.strip() and not GIT_SHA_RE.fullmatch(commit_val.strip()):
            errors.append(
                f"{manifest_rel}: repository '{rid or idx}' has invalid hex commit SHA '{commit_val.strip()}'"
            )
        local_path = entry.get("local_path")
        if local_path is not None:
            if not isinstance(local_path, str) or not local_path.strip():
                errors.append(f"{manifest_rel}: repository '{rid or idx}' has invalid local_path")
            else:
                norm_lp = _norm_repo_relpath(local_path)
                if norm_lp in ("", ".", "..") or norm_lp.startswith("../"):
                    errors.append(
                        f"{manifest_rel}: repository '{rid or idx}' local_path '{local_path}' escapes repository root"
                    )
                elif norm_lp == "game" or norm_lp.startswith("game/"):
                    errors.append(
                        f"{manifest_rel}: authoring tool '{rid}' local_path '{norm_lp}' must live outside game/"
                    )
                if entry.get("clone_mode") == "git_submodule":
                    if norm_lp in manifest_submodules:
                        errors.append(
                            f"{manifest_rel}: duplicate submodule local_path '{norm_lp}'"
                        )
                    else:
                        upstream_norm = str(entry.get("upstream", "")).strip().rstrip("/").removesuffix(".git")
                        manifest_submodules[norm_lp] = upstream_norm
                        if isinstance(commit_val, str) and commit_val.strip():
                            manifest_commits[norm_lp] = commit_val.strip().lower()
        elif entry.get("clone_mode") == "git_submodule":
            errors.append(f"{manifest_rel}: git_submodule '{rid}' must declare local_path")

    prefix_slash = tools_prefix.rstrip("/") + "/"
    all_gitmodules = _parse_gitmodules(root / ".gitmodules")
    for gm_path in sorted(all_gitmodules):
        if gm_path == "game" or gm_path.startswith("game/"):
            errors.append(f".gitmodules: authoring submodule '{gm_path}' must live outside game/")
    gitmodules = {p: u for p, u in all_gitmodules.items() if p.startswith(prefix_slash)}
    for sub_path, upstream_url in sorted(manifest_submodules.items()):
        if sub_path not in gitmodules:
            errors.append(f"{manifest_rel}: submodule '{sub_path}' missing from .gitmodules")
        elif gitmodules[sub_path] != upstream_url:
            errors.append(
                f"{manifest_rel}: submodule '{sub_path}' URL mismatch (.gitmodules={gitmodules[sub_path]!r} vs manifest={upstream_url!r})"
            )
    for gm_path in sorted(gitmodules):
        if gm_path not in manifest_submodules:
            errors.append(f".gitmodules: submodule '{gm_path}' missing from {manifest_rel}")

    gitlinks = _read_gitlink_commits(root, tools_prefix)
    if gitlinks is not None:
        for sub_path, expected_sha in sorted(manifest_commits.items()):
            actual_sha = gitlinks.get(sub_path)
            if actual_sha is None:
                errors.append(f"{manifest_rel}: submodule '{sub_path}' is not recorded as a Git gitlink")
            elif actual_sha != expected_sha and not actual_sha.startswith(expected_sha):
                errors.append(
                    f"{manifest_rel}: submodule '{sub_path}' commit mismatch (gitlink={actual_sha} vs manifest={expected_sha})"
                )

    settings_path = root / ".gemini/settings.json"
    if settings_path.is_file():
        try:
            sdoc = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            sdoc = None
        servers = sdoc.get("mcpServers") if isinstance(sdoc, dict) else None
        if isinstance(servers, dict):
            for sname, scfg in servers.items():
                if not isinstance(scfg, dict):
                    continue
                args = scfg.get("args")
                if not isinstance(args, list):
                    continue
                for arg in args:
                    if isinstance(arg, str):
                        norm_arg = _norm_repo_relpath(arg)
                        if norm_arg.startswith(prefix_slash):
                            matched = any(
                                norm_arg == sp or norm_arg.startswith(sp + "/")
                                for sp in manifest_submodules
                            )
                            if not matched:
                                errors.append(
                                    f".gemini/settings.json: MCP server '{sname}' references undeclared {mcp_label} path '{norm_arg}'"
                                )
    return errors


def validate_3d_pipeline_manifest(root: Path) -> list[str]:
    return _validate_tool_manifest(
        root,
        "tools/3d-pipeline/manifest.json",
        "tools/3d-pipeline",
        require_license_conditions=False,
        mcp_label="3D pipeline",
    )


def validate_gamedev_ecosystem_manifest(root: Path) -> list[str]:
    return _validate_tool_manifest(
        root,
        "tools/gamedev-ecosystem/manifest.json",
        "tools/gamedev-ecosystem",
        require_license_conditions=True,
        mcp_label="gamedev ecosystem",
    )


def validate_settings_json(root: Path) -> list[str]:
    settings_path = root / ".gemini/settings.json"
    if not settings_path.is_file():
        return []
    try:
        doc = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f".gemini/settings.json: invalid JSON ({exc})"]
    if not isinstance(doc, dict):
        return [".gemini/settings.json: root must be a JSON object"]
    servers = doc.get("mcpServers")
    if servers is not None and not isinstance(servers, dict):
        return [".gemini/settings.json: mcpServers must be an object"]
    return []


def _load_mcp_server_names(root: Path) -> set[str] | None:
    servers, parse_errors = load_all_mcp_servers(root)
    if any(src == ".gemini/settings.json" for src, _ in parse_errors):
        return None
    has_cfg = (root / ".gemini/settings.json").is_file() or ((root / ".agents/plugins").is_dir() and any((root / ".agents/plugins").glob("*/mcp_config.json")))
    return set(servers.keys()) if (servers or has_cfg) else None


def validate_model_catalog(root: Path, profile_ids: set[str] | None = None) -> list[str]:
    catalog_path = root / "studio/model_catalog.json"
    if not catalog_path.is_file():
        return []
    errors: list[str] = []
    try:
        doc = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"studio/model_catalog.json: invalid JSON ({exc})"]
    if not isinstance(doc, dict):
        return ["studio/model_catalog.json: root must be a JSON object"]
    policy = doc.get("default_provider_policy")
    if policy not in VALID_PROVIDER_POLICIES:
        errors.append(
            f"studio/model_catalog.json: default_provider_policy must be one of {sorted(VALID_PROVIDER_POLICIES)} (got {policy!r})"
        )
    cap_tiers = doc.get("capability_tiers")
    if cap_tiers is not None:
        if not isinstance(cap_tiers, dict) or not cap_tiers:
            errors.append("studio/model_catalog.json: capability_tiers must be a non-empty object when present")
        else:
            for tier_name, tier_cfg in cap_tiers.items():
                if tier_name not in VALID_CAPABILITY_TIERS:
                    errors.append(f"studio/model_catalog.json: unknown capability_tier '{tier_name}'")
                    continue
                if not isinstance(tier_cfg, dict):
                    errors.append(f"studio/model_catalog.json: capability_tiers.{tier_name} must be an object")
                    continue
                dtl = tier_cfg.get("default_thinking_level")
                if dtl is not None and str(dtl).strip() not in VALID_THINKING_LEVELS:
                    errors.append(
                        f"studio/model_catalog.json: capability_tiers.{tier_name}.default_thinking_level must be in {sorted(VALID_THINKING_LEVELS)}"
                    )
    gemini_models = doc.get("gemini_models")
    if gemini_models is not None and not isinstance(gemini_models, dict):
        errors.append("studio/model_catalog.json: gemini_models must be an object when present")
    task_profiles = doc.get("task_profiles")
    if not isinstance(task_profiles, dict) or not task_profiles:
        errors.append("studio/model_catalog.json: task_profiles must be a non-empty object")
        return errors
    assigned_roles: set[str] = set()
    for tname, tcfg in task_profiles.items():
        if not isinstance(tcfg, dict):
            errors.append(f"studio/model_catalog.json: task_profiles.{tname} must be an object")
            continue
        tier_val = tcfg.get("capability_tier")
        if tier_val is not None and str(tier_val).strip() not in VALID_CAPABILITY_TIERS:
            errors.append(
                f"studio/model_catalog.json: task_profiles.{tname}.capability_tier must be one of {sorted(VALID_CAPABILITY_TIERS)} (got {tier_val!r})"
            )
        for mkey in ("default_gemini_model", "fallback_gemini_model"):
            if mkey in tcfg and tcfg[mkey] is not None and str(tcfg[mkey]).strip() != "":
                mval = str(tcfg[mkey]).strip()
                if not GENERIC_MODEL_ID_RE.match(mval) or DEPRECATED_GEMINI_RE.match(mval):
                    errors.append(
                        f"studio/model_catalog.json: task_profiles.{tname}.{mkey} must be a valid non-deprecated model ID (got {mval!r})"
                    )
        for role in tcfg.get("roles") or []:
            if isinstance(role, str) and role.strip():
                if role in assigned_roles:
                    errors.append(f"studio/model_catalog.json: duplicate role assignment '{role}'")
                assigned_roles.add(role)
    if profile_ids is not None:
        for missing in sorted(profile_ids - assigned_roles):
            errors.append(f"studio/model_catalog.json: missing role '{missing}'")
        for extra in sorted(assigned_roles - profile_ids):
            errors.append(f"studio/model_catalog.json: unknown role '{extra}'")
    return errors


def validate_wiki_docs(
    root: Path,
    scripts_dir: Path | None = None,
    cli_specs: dict[str, tuple[dict[str, set[str]], set[str]]] | None = None,
    *,
    profile_ids: set[str] | None = None,
    skill_names: set[str] | None = None,
    configured_mcps: set[str] | None = None,
) -> list[str]:
    wiki_dir = root / "wiki"
    if not wiki_dir.is_dir():
        return []
    errors: list[str] = []
    wiki_texts: dict[str, str] = {}
    for md_path in sorted(wiki_dir.rglob("*.md")):
        rel_label = md_path.relative_to(root).as_posix()
        try:
            raw_text = md_path.read_text(encoding="utf-8")
        except OSError:
            continue
        wiki_texts[md_path.relative_to(wiki_dir).as_posix()] = raw_text
        non_fenced = strip_fenced_code(raw_text)
        if PERSONAL_PATH_RE.search(non_fenced):
            errors.append(f"{rel_label}: contains leaked personal workstation path")
        if has_unrendered_template(raw_text):
            errors.append(f"{rel_label}: contains unrendered template syntax")
        if scripts_dir is not None and cli_specs is not None:
            errors.extend(_validate_script_refs(raw_text, rel_label, scripts_dir, cli_specs))
        reported_links: set[str] = set()
        for line in non_fenced.splitlines():
            line_links, _ = _scan_markdown_links_line(line)
            for _, raw_target_str in line_links:
                raw_target = raw_target_str.strip()
                target_part = re.split(r'\s+["\']', raw_target, maxsplit=1)[0].strip()
                target_clean = unquote(target_part.split("#", 1)[0].split("?", 1)[0].strip("<>"))
                if not target_clean or target_clean.startswith(("http://", "https://", "mailto:", "file:", "tel:", "data:", "#")):
                    continue
                if any(ch in target_clean for ch in ("<", ">", "{", "}")):
                    continue
                candidate = (root / target_clean.lstrip("/")) if target_clean.startswith("/") else (md_path.parent / target_clean)
                try:
                    exists = candidate.exists()
                except OSError:
                    exists = False
                if not exists and raw_target not in reported_links:
                    reported_links.add(raw_target)
                    errors.append(f"{rel_label}: broken relative markdown link '{raw_target}'")

    if (wiki_dir / "AGENTS.md").exists():
        errors.append("wiki/AGENTS.md: deprecated; use wiki/AGENT_CATALOG.md")

    if profile_ids is not None and "AGENT_CATALOG.md" in wiki_texts:
        agents_text = wiki_texts["AGENT_CATALOG.md"]
        for role_id in sorted(profile_ids):
            if f"`{role_id}`" not in agents_text:
                errors.append(f"wiki/AGENT_CATALOG.md: missing documentation entry for agent '{role_id}'")

    if skill_names is not None and "SKILLS.md" in wiki_texts:
        skills_text = wiki_texts["SKILLS.md"]
        for sk_name in sorted(skill_names):
            if f"`{sk_name}`" not in skills_text:
                errors.append(f"wiki/SKILLS.md: missing documentation entry for skill '{sk_name}'")

    if scripts_dir is not None and scripts_dir.is_dir() and "SCRIPTS_AND_FUNCTIONS.md" in wiki_texts:
        scripts_text = wiki_texts["SCRIPTS_AND_FUNCTIONS.md"]
        for script_file in sorted(scripts_dir.iterdir()):
            if script_file.is_file() and script_file.suffix in (".py", ".ts", ".mjs") and script_file.name != "__init__.py":
                if f"`scripts/{script_file.name}`" not in scripts_text:
                    errors.append(
                        f"wiki/SCRIPTS_AND_FUNCTIONS.md: missing documentation entry for 'scripts/{script_file.name}'"
                    )

    if "TOOLS_AND_MCP.md" in wiki_texts:
        tools_text = wiki_texts["TOOLS_AND_MCP.md"]
        if configured_mcps is not None:
            for mcp_name in sorted(configured_mcps):
                if f"`{mcp_name}`" not in tools_text:
                    errors.append(f"wiki/TOOLS_AND_MCP.md: missing documentation entry for MCP server '{mcp_name}'")
        for manifest_rel in ("tools/3d-pipeline/manifest.json", "tools/gamedev-ecosystem/manifest.json"):
            mpath = root / manifest_rel
            if not mpath.is_file():
                continue
            try:
                mdoc = json.loads(mpath.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            for repo_entry in mdoc.get("repositories") or []:
                if isinstance(repo_entry, dict):
                    rid = str(repo_entry.get("id", "")).strip()
                    if rid and f"`{rid}`" not in tools_text:
                        errors.append(
                            f"wiki/TOOLS_AND_MCP.md: missing documentation entry for tool '{rid}' ({manifest_rel})"
                        )
    return errors


def validate_commands_toml(
    root: Path,
    scripts_dir: Path | None = None,
    cli_specs: dict[str, tuple[dict[str, set[str]], set[str]]] | None = None,
) -> list[str]:
    cmd_dir = root / ".gemini/commands"
    if not cmd_dir.is_dir():
        return []
    errors: list[str] = []
    shell_inject_re = re.compile(r"!\{[^}]*\{\{args\}\}[^}]*\}")
    for toml_path in sorted(cmd_dir.glob("*.toml")):
        rel_label = toml_path.relative_to(root).as_posix()
        try:
            doc = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            errors.append(f"{rel_label}: invalid TOML ({exc})")
            continue
        desc = doc.get("description")
        prompt = doc.get("prompt")
        if not isinstance(desc, str) or not desc.strip():
            errors.append(f"{rel_label}: missing non-empty description")
        if not isinstance(prompt, str) or not prompt.strip():
            errors.append(f"{rel_label}: missing non-empty prompt")
            continue
        if shell_inject_re.search(prompt):
            errors.append(f"{rel_label}: must not interpolate {{{{args}}}} inside shell block !{{...}}")
        if PERSONAL_PATH_RE.search(prompt):
            errors.append(f"{rel_label}: contains leaked personal workstation path")
        if scripts_dir is not None and cli_specs is not None:
            errors.extend(_validate_script_refs(prompt, rel_label, scripts_dir, cli_specs))
    return errors


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    profiles = sorted((root / ".gemini/agents").glob("*.md"))
    if not profiles:
        errors.append("No agent profiles found")
    profile_ids = {profile.stem for profile in profiles}

    roster_path = root / "studio/ROSTER.md"
    roster = roster_path.read_text(encoding="utf-8") if roster_path.is_file() else ""
    entries = roster_entries(roster)
    roster_ids = {role for role, _ in entries}
    if len(roster_ids) != len(entries):
        errors.append("studio/ROSTER.md: duplicate role entry")

    for role in sorted(roster_ids - profile_ids):
        errors.append(f"studio/ROSTER.md: missing profile for {role}")
    for role in sorted(profile_ids - roster_ids):
        errors.append(f"{role}.md: role missing from roster")
    for role, link in entries:
        expected_link = f"../.agents/skills/{role.replace('_', '-')}/SKILL.md"
        if link != expected_link:
            errors.append(
                f"studio/ROSTER.md: invalid skill link for {role} (expected {expected_link}, got {link})"
            )

    skills_root = root / ".agents/skills"
    skill_dirs = sorted(p for p in skills_root.iterdir() if p.is_dir()) if skills_root.is_dir() else []
    existing_skill_names = {p.name for p in skill_dirs}
    expected_skills = {role.replace("_", "-") for role in profile_ids}
    referenced_skills: set[str] = set()
    configured_mcps = _load_mcp_server_names(root)
    scripts_dir = root / "scripts"
    has_scripts_dir = scripts_dir.is_dir()
    cli_specs = _discover_script_cli_specs(scripts_dir) if has_scripts_dir else {}

    for profile in profiles:
        parsed = parse_frontmatter(profile.read_text(encoding="utf-8"))
        if parsed is None:
            errors.append(f"{profile.name}: invalid or missing frontmatter")
            continue
        data, body = parsed
        referenced_skills.update(re.findall(r"\.agents/skills/([a-z0-9-]+)/SKILL\.md", body))
        if isinstance(data.get("skills"), list):
            for sk in data["skills"]:
                if isinstance(sk, str) and sk.strip():
                    sk_clean = sk.strip()
                    referenced_skills.add(sk_clean)
                    if sk_clean not in existing_skill_names:
                        errors.append(f"{profile.name}: references missing skill '{sk_clean}'")

        role = profile.stem
        for key in ("name", "description", "kind", "model"):
            val = data.get(key)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"{profile.name}: missing {key}")
        if data.get("name") != role:
            errors.append(f"{profile.name}: role name must match filename")
        if data.get("kind") and data.get("kind") != "local":
            errors.append(f"{profile.name}: kind must be local")
        if data.get("model") and not _is_valid_model(data.get("model")):
            errors.append(
                f"{profile.name}: model must be 'inherit' or a valid non-deprecated model ID (got {data.get('model')!r})"
            )
        if "capability_tier" in data and data["capability_tier"] != "":
            ct = str(data["capability_tier"]).strip()
            if ct not in VALID_CAPABILITY_TIERS:
                errors.append(
                    f"{profile.name}: capability_tier must be one of {sorted(VALID_CAPABILITY_TIERS)} (got {ct!r})"
                )
        if "fallback_model" in data and data["fallback_model"] != "":
            fb = data["fallback_model"]
            if not _is_valid_model(fb):
                errors.append(
                    f"{profile.name}: fallback_model must be 'inherit' or a valid non-deprecated model ID (got {fb!r})"
                )
        if "thinking_level" in data and data["thinking_level"] != "":
            tl = str(data["thinking_level"]).strip()
            if tl not in VALID_THINKING_LEVELS:
                errors.append(
                    f"{profile.name}: thinking_level must be one of {sorted(VALID_THINKING_LEVELS)} (got {tl!r})"
                )
        if "swarm_alternatives" in data and data["swarm_alternatives"] != "":
            alts = data["swarm_alternatives"]
            if not isinstance(alts, dict):
                errors.append(f"{profile.name}: swarm_alternatives must be a YAML mapping")
            else:
                for prov, alt_val in alts.items():
                    if prov not in ALLOWED_SWARM_PROVIDERS:
                        errors.append(f"{profile.name}: unsupported swarm_alternatives provider '{prov}'")
                    elif not isinstance(alt_val, str) or not alt_val.strip():
                        errors.append(f"{profile.name}: swarm_alternatives.{prov} must be a non-empty model ID")
        if "read_only" in data and str(data["read_only"]).lower() not in ("true", "false"):
            errors.append(f"{profile.name}: read_only must be true or false")
        for list_key in ("tools", "write_globs", "mcp", "skills"):
            if list_key in data and data[list_key] != "" and not isinstance(data[list_key], list):
                errors.append(f"{profile.name}: {list_key} must be a YAML list")
        if str(data.get("read_only", "")).lower() == "true":
            tools_list = data.get("tools") if isinstance(data.get("tools"), list) else []
            if any(t in ("write_file", "edit_file", "replace") for t in tools_list):
                errors.append(f"{profile.name}: read_only=true profile must not declare write tools")
            wg_list = data.get("write_globs") if isinstance(data.get("write_globs"), list) else []
            if wg_list:
                errors.append(f"{profile.name}: read_only=true profile must declare empty write_globs []")
        if (
            isinstance(data.get("skills"), list)
            and "deep-research" in data["skills"]
            and isinstance(data.get("tools"), list)
            and "search_web" not in data["tools"]
        ):
            errors.append(f"{profile.name}: declares skill 'deep-research' without 'search_web' tool")
        if configured_mcps is not None and isinstance(data.get("skills"), list):
            cands = {"rust_blender", "blender_cli"} if "rust_blender" in configured_mcps else {"blender", "blender_cli", "blender_typed"}
            required_3d_mcps = cands & configured_mcps
            if required_3d_mcps and (set(data["skills"]) & {"3d-model-design", "3d-rigging-animation"}):
                profile_mcps = {m.strip() for m in data["mcp"] if isinstance(m, str) and m.strip()} if isinstance(data.get("mcp"), list) else set()
                missing_3d_mcps = sorted(required_3d_mcps - profile_mcps)
                if missing_3d_mcps:
                    errors.append(
                        f"{profile.name}: declares 3D skill without configured Blender MCP server(s): {', '.join(missing_3d_mcps)}"
                    )
        if configured_mcps is not None and isinstance(data.get("mcp"), list):
            for m in data["mcp"]:
                if isinstance(m, str) and m.strip() and m.strip() not in configured_mcps:
                    errors.append(f"{profile.name}: references unconfigured MCP server '{m.strip()}' (not in .gemini/settings.json or .agents/plugins/*/mcp_config.json)")
        if has_unrendered_template(body):
            errors.append(f"{profile.name}: contains unrendered template syntax")
        if has_scripts_dir:
            errors.extend(_validate_script_refs(body, profile.name, scripts_dir, cli_specs))

        skill_name = role.replace("_", "-")
        skill_path = Path(".agents/skills") / skill_name / "SKILL.md"
        if not (root / skill_path).is_file():
            errors.append(f"{profile.name}: missing {skill_path}")
        if skill_path.as_posix() not in body:
            errors.append(f"{profile.name}: missing skill routing")

    valid_skills = expected_skills | referenced_skills
    for skill_dir in skill_dirs:
        if skill_dir.name not in valid_skills:
            errors.append(f".agents/skills/{skill_dir.name}: orphan skill directory")
            continue
        skill_path = Path(".agents/skills") / skill_dir.name / "SKILL.md"
        if not (root / skill_path).is_file():
            if skill_dir.name not in expected_skills:
                errors.append(f"{skill_path}: missing SKILL.md")
            continue
        parsed_skill = parse_frontmatter((root / skill_path).read_text(encoding="utf-8"))
        if not parsed_skill or parsed_skill[0].get("name") != skill_dir.name:
            errors.append(f"{skill_path}: missing matching skill name")
            continue
        desc = parsed_skill[0].get("description")
        if not isinstance(desc, str) or not desc.strip():
            errors.append(f"{skill_path}: missing description")
        skill_body = parsed_skill[1]
        if has_unrendered_template(skill_body):
            errors.append(f"{skill_path}: contains unrendered template syntax")
        if skill_dir.name in expected_skills:
            raw_sections, prose_sections, dup_headings = parse_markdown_sections_detailed(skill_body)
            for dup in dup_headings:
                errors.append(f"{skill_path}: duplicate section '## {dup}'")
            for section in REQUIRED_ROLE_SKILL_SECTIONS:
                if section not in raw_sections:
                    errors.append(f"{skill_path}: missing section '## {section}'")
                elif not _has_substantive_prose(prose_sections[section]):
                    errors.append(f"{skill_path}: empty section '## {section}'")
            if (
                "Verify" in prose_sections
                and _has_substantive_prose(prose_sections["Verify"])
                and not EXTERNAL_ORACLE_RE.search(prose_sections["Verify"])
            ):
                errors.append(f"{skill_path}: '## Verify' must declare External Ground-Truth Oracles")
        elif skill_dir.name in CORE_SHARED_STUDIO_SKILLS:
            raw_sections, prose_sections, dup_headings = parse_markdown_sections_detailed(skill_body)
            for dup in dup_headings:
                errors.append(f"{skill_path}: duplicate section '## {dup}'")
            for section in ("Raw Starting Material", "Unprompted Expert Practices"):
                if section not in raw_sections:
                    errors.append(f"{skill_path}: missing section '## {section}'")
                elif not _has_substantive_prose(prose_sections[section]):
                    errors.append(f"{skill_path}: empty section '## {section}'")
            non_fenced_prose = _strip_comments(strip_fenced_code(skill_body))
            if not EXTERNAL_ORACLE_RE.search(non_fenced_prose):
                errors.append(f"{skill_path}: must declare External Ground-Truth Oracles")
        else:
            non_fenced_prose = _strip_comments(strip_fenced_code(skill_body))
            if not RAW_MATERIAL_RE.search(non_fenced_prose):
                errors.append(f"{skill_path}: must declare Raw Starting Material")
            if not UNPROMPTED_PRACTICES_RE.search(non_fenced_prose):
                errors.append(f"{skill_path}: must declare Unprompted Expert Practices")
            if not EXTERNAL_ORACLE_RE.search(non_fenced_prose):
                errors.append(f"{skill_path}: must declare External Ground-Truth Oracles")
        errors.extend(
            _validate_skill_links_and_refs(
                skill_dir,
                root,
                scripts_dir=scripts_dir if has_scripts_dir else None,
                cli_specs=cli_specs if has_scripts_dir else None,
            )
        )
        if has_scripts_dir:
            errors.extend(_validate_script_refs(skill_body, str(skill_path), scripts_dir, cli_specs, skill_dir=skill_dir))

    for path in REQUIRED_STUDIO_FILES:
        if not (root / path).is_file():
            errors.append(f"Missing {path}")

    has_gitlab = (root / ".gitlab-ci.yml").is_file()
    gh_dir = root / ".github/workflows"
    has_github = gh_dir.is_dir() and any(
        p.suffix.lower() in (".yml", ".yaml") for p in gh_dir.iterdir() if p.is_file()
    )
    if not (has_gitlab or has_github):
        errors.append("Missing CI pipeline config (.gitlab-ci.yml or .github/workflows/*.yml)")

    for gov_rel in (*REQUIRED_STUDIO_FILES, "README.md", "AGENTS.md", "CLAUDE.md"):
        gov_path = root / gov_rel
        if gov_path.is_file():
            gov_raw = gov_path.read_text(encoding="utf-8")
            gov_text = strip_fenced_code(gov_raw)
            if PERSONAL_PATH_RE.search(gov_text):
                errors.append(f"{gov_rel}: contains leaked personal workstation path")
            if has_unrendered_template(gov_raw):
                errors.append(f"{gov_rel}: contains unrendered template syntax")
            if has_scripts_dir:
                errors.extend(_validate_script_refs(gov_raw, gov_rel, scripts_dir, cli_specs))
            if gov_rel in ("AGENTS.md", "CLAUDE.md"):
                for line in gov_text.splitlines():
                    line_links, _ = _scan_markdown_links_line(line)
                    for _, raw_target_str in line_links:
                        target_clean = unquote(re.split(r'\s+["\']', raw_target_str.strip(), maxsplit=1)[0].split("#", 1)[0].split("?", 1)[0].strip("<>"))
                        if not target_clean or target_clean.startswith(("http://", "https://", "mailto:", "#")):
                            continue
                        candidate = (root / target_clean.lstrip("/")) if target_clean.startswith("/") else (gov_path.parent / target_clean)
                        if not candidate.exists():
                            errors.append(f"{gov_rel}: broken relative markdown link '{raw_target_str.strip()}'")
                    for at_ref in re.findall(r"(?:^|\s)@([^\s`]+)", line):
                        ref_path = root / at_ref.strip()
                        if not ref_path.exists():
                            errors.append(f"{gov_rel}: broken @include target '{at_ref.strip()}'")

    errors.extend(validate_settings_json(root))
    errors.extend(
        validate_commands_toml(
            root,
            scripts_dir=scripts_dir if has_scripts_dir else None,
            cli_specs=cli_specs if has_scripts_dir else None,
        )
    )
    errors.extend(validate_3d_pipeline_manifest(root))
    errors.extend(validate_gamedev_ecosystem_manifest(root))
    errors.extend(validate_model_catalog(root, profile_ids=profile_ids))
    errors.extend(
        validate_wiki_docs(
            root,
            scripts_dir=scripts_dir if has_scripts_dir else None,
            cli_specs=cli_specs if has_scripts_dir else None,
            profile_ids=profile_ids,
            skill_names=existing_skill_names,
            configured_mcps=configured_mcps,
        )
    )
    errors.extend(validate_versions(root))
    errors.extend(validate_done_contract(root))
    return errors


def validate_done_contract(root: Path) -> list[str]:
    repo_root = str(Path(__file__).resolve().parents[1])
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from scripts import done_contract

    return done_contract.audit_repository(root)


if __name__ == "__main__":
    problems = validate(Path(__file__).resolve().parents[1])
    if problems:
        sys.exit("\n".join(problems))
    print("Repository checks passed")
