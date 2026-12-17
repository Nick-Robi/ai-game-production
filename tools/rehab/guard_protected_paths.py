#!/usr/bin/env python3
"""PreToolUse hook guard preventing implementation workers from editing locked paths.

Configure via REHAB_PROTECTED_PATHS (comma-separated prefixes) or .rehab-lint.json
'protected_paths' (skipped when REHAB_ROLE=lead). Fails closed with exit 2 on stderr.
"""

from __future__ import annotations

import fnmatch, json, os, re, shlex, subprocess, sys
from pathlib import Path

LEADING_DOT_SLASH_RE = re.compile(r"^(?:\./)+")
APPLY_PATCH_RE = re.compile(r"^\*\*\*\s+(?:Update|Add|Delete|Move to)\s+File:\s*(.+?)\s*$", re.MULTILINE)
GIT_RENAME_RE = re.compile(r"^(?:rename|copy)\s+(?:from|to)\s+(.+?)\s*$", re.MULTILINE)
REDIR_OP_RE = re.compile(r"(?:(?<![-=])>{1,2}(?!&)|\btee\b)", re.IGNORECASE)
REDIR_DEST_RE = re.compile(r"""(?<![-=])>{1,2}\|?(?!&)\s*(?:"([^"]+)"|'([^']+)'|([^\s;&|<>()]+))""")
TEE_DEST_RE = re.compile(r"\btee\b([^;&|><\n]*)", re.IGNORECASE)
CD_OP_RE = re.compile(
    r"""(?:^|[;&|(\n])\s*(?:cd|Set-Location|Push-Location|sl|pushd)\b(?:\s+(?:-[A-Za-z]+|/[dD]))*\s+(?:"([^"]+)"|'([^']+)'|([^\s;&|<>()]+))""",
    re.IGNORECASE,
)
CMD_PREFIX_RE = re.compile(r"^(?:(?:sudo|command|env(?:\s+[A-Za-z_]\w*=\S+)*|[A-Za-z_]\w*=\S+|&\s+|call\s+)\s+)*", re.IGNORECASE)
HEAD_WRITE_CMDS = frozenset((
    "mv", "cp", "rm", "ri", "del", "mi", "cpi", "rni", "ni", "sc", "ac", "clc", "patch", "dd", "ln", "tee",
    "truncate", "install", "rsync", "remove-item", "set-content", "add-content", "out-file", "clear-content",
    "move-item", "copy-item", "rename-item", "new-item",
))
HEAD_DESTRUCTIVE_CMDS = frozenset(("rm", "ri", "del", "mv", "mi", "rni", "remove-item", "move-item", "rename-item"))
HEAD_ROOT_WIPE_CMDS = frozenset(("rm", "ri", "del", "remove-item"))
SED_INPLACE_RE = re.compile(r"^sed\b[^\n]*\s(?:-[A-Za-z]*i\S*|--in-place(?:=\S*)?)", re.IGNORECASE)
PERL_RUBY_INPLACE_RE = re.compile(r"^(?:perl|ruby)\b[^\n]*\s-[A-Za-z]*i\S*", re.IGNORECASE)
AWK_INPLACE_RE = re.compile(r"^(?:g?awk)\b[^\n]*\s-i\s+inplace\b", re.IGNORECASE)
CURL_OUT_RE = re.compile(r"^curl\b[^\n]*\s(?:-o|--output)(?:\s+|=)(?:\"([^\"]+)\"|'([^']+)'|(\S+))", re.IGNORECASE)
PY_WRITE_RE = re.compile(r"^(?:python(?:3(?:\.\d+)?)?|py)\b[^\n]*(?:\s-[A-Za-z]*c\b|\s-(?:\s|$)|\s<<)", re.IGNORECASE)
NODE_EVAL_RE = re.compile(r"^node\b[^\n]*(?:\s-[A-Za-z]*e\b|\s--eval\b)", re.IGNORECASE)
REHAB_WRITE_FLAG_RE = re.compile(r"(?:--write-baseline|--out-dir)(?:\s+|=)(?:\"([^\"]+)\"|'([^']+)'|(\S+))", re.IGNORECASE)
REHAB_RATCHET_RE = re.compile(r"--ratchet-baseline\b", re.IGNORECASE)
REHAB_BL_ARG_RE = re.compile(r"--baseline(?:\s+|=)(?:\"([^\"]+)\"|'([^']+)'|(\S+))", re.IGNORECASE)
DOTNET_FILE_WRITE_RE = re.compile(r"\[(?:System\.)?IO\.File\]::(?!Read|Exists|Get)", re.IGNORECASE)
GIT_WRITE_RE = re.compile(r"^git\s+(?:checkout\b|restore\b|rm\b|mv\b|apply\b|stash\b|reset\b[^\n]*\s--hard\b|clean\b)", re.IGNORECASE)
GIT_DESTRUCTIVE_RE = re.compile(r"^git\s+(?:checkout\b|restore\b|rm\b|mv\b|stash\b|reset\b[^\n]*\s--hard\b|clean\b)", re.IGNORECASE)
GIT_ROOT_WIPE_RE = re.compile(r"^git\s+(?:checkout\b|restore\b|rm\b|reset\b[^\n]*\s--hard\b|clean\b)", re.IGNORECASE)
GIT_RESET_HARD_RE = re.compile(r"^git\s+(?:reset\b[^\n]*\s--hard\b|stash\b(?:\s+(?:push|save|drop|pop|apply|clear))?(?:\s|$))", re.IGNORECASE)
GIT_CLEAN_RE = re.compile(r"^git\s+clean\b([^\n]*)", re.IGNORECASE)
PATCH_CMD_RE = re.compile(r"^(?:git\s+apply|patch)\b", re.IGNORECASE)
SHELL_SPLIT_RE = re.compile(r"""[\s;|&><(),'"`=]+""")
PATH_KEYS = ("file_path", "path", "Path", "TargetFile", "target_file", "notebook_path")
PATCH_KEYS = ("patch", "diff", "unified_diff", "Patch")
CMD_KEYS = ("command", "CommandLine", "cmd", "script")


def _strip_win_extended(raw: str) -> str:
    return ("\\\\" + raw[8:]) if raw.startswith("\\\\?\\UNC\\") else (raw[4:] if raw.startswith("\\\\?\\") else raw)


def _norm_key(raw: str) -> str:
    cleaned = _strip_win_extended(raw.strip()).replace("\\", "/")
    if sys.platform in ("win32", "darwin"):
        cleaned = cleaned.lower()
    return LEADING_DOT_SLASH_RE.sub("", cleaned).rstrip("/")


def _repo_root() -> Path:
    try:
        proc = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=5)
        if proc.returncode == 0 and proc.stdout.strip():
            return Path(_strip_win_extended(proc.stdout.strip())).resolve()
    except OSError:
        pass
    return Path.cwd().resolve()


def _block(reason: str, why: str, fix: str) -> int:
    print(f"[RW-GUARD] {reason}\nWHY: {why}\nFIX: {fix}", file=sys.stderr)
    return 2


def _load_protected_prefixes(root: Path) -> list[str] | None:
    if (raw_env := os.environ.get("REHAB_PROTECTED_PATHS", "").strip()):
        items = [p.strip() for p in raw_env.split(",") if p.strip()]
    elif os.environ.get("REHAB_ROLE", "").strip().lower() == "lead":
        return []
    else:
        cfg_file = root / ".rehab-lint.json"
        if not cfg_file.is_file():
            return []
        try:
            cfg = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            _block(f"Failed to read protected_paths from {cfg_file} -- {exc}.", "Guard fails closed when protection configuration cannot be parsed.", "Fix .rehab-lint.json syntax before editing files.")
            return None
        raw_items = cfg.get("protected_paths", []) if isinstance(cfg, dict) else None
        if not isinstance(raw_items, list) or not all(isinstance(x, str) for x in raw_items):
            _block(f"Invalid 'protected_paths' in {cfg_file} -- expected list[str].", "Guard fails closed when protection rules are malformed.", "Set 'protected_paths' to a JSON array of path prefix strings.")
            return None
        items = [p.strip() for p in raw_items if p.strip()]
    return [k for p in items if (k := _norm_key(p))]


def _to_repo_rel(abs_path: str, root_keys: tuple[str, ...]) -> str | None:
    cand = _norm_key(os.path.normpath(_strip_win_extended(abs_path)))
    for rk in root_keys:
        if cand == rk:
            return ""
        if cand.startswith(rk + "/"):
            return cand[len(rk) + 1 :]
    return None


def _candidate_rels(raw_target: str, root: Path, cwd: Path, root_keys: tuple[str, ...], extra_bases: list[Path] | None = None) -> list[str]:
    t = _strip_win_extended(raw_target.strip().strip("'\""))
    if not t or t == "/dev/null":
        return []
    out, seen = [], set()
    t_os = t.replace("/", os.sep)
    paths = [t_os] if os.path.isabs(t_os) else [os.path.join(str(b), t_os) for b in dict.fromkeys([cwd, root, *(extra_bases or ())])]
    for raw in paths:
        for fn in (os.path.normpath, os.path.realpath):
            try:
                val = _to_repo_rel(fn(raw), root_keys)
            except OSError:
                continue
            if val is not None and val not in seen:
                seen.add(val)
                out.append(val)
    return out


def _matches_protected(
    rel: str, prefixes: list[str], check_parent: bool = False, check_root: bool = False, check_glob: bool = False
) -> str | None:
    if check_root and rel == "" and prefixes:
        return prefixes[0]
    for pref in prefixes:
        if rel == pref or rel.startswith(pref + "/"):
            return pref
        if check_parent and rel and pref.startswith(rel + "/"):
            return pref
    if check_glob and any(c in rel for c in "*?["):
        lit = re.split(r"[*?\[]", rel, maxsplit=1)[0]
        segs = rel.split("/")
        wc_idx = next((i for i, s in enumerate(segs) if any(c in s for c in "*?[")), 0)
        wc_head = "/".join(segs[: wc_idx + 1])
        for pref in prefixes:
            if (
                fnmatch.fnmatch(pref, rel)
                or fnmatch.fnmatch(pref, wc_head)
                or fnmatch.fnmatch(pref, wc_head + "/*")
                or (lit and (lit.rstrip("/") == pref or lit.startswith(pref + "/")))
                or (lit and ("/" in lit or lit.endswith("/")) and pref.startswith(lit))
            ):
                return pref
    return None


def _clean_diff_path(raw: str, strip_prefix: str) -> str:
    p = raw.split("\t", 1)[0].strip().strip('"').replace("\\", "/")
    return p[len(strip_prefix) :] if p.startswith(strip_prefix) else p


def _extract_diff_targets(patch_text: str) -> list[str]:
    targets = [m.group(1).strip() for m in APPLY_PATCH_RE.finditer(patch_text)]
    targets.extend(m.group(1).strip() for m in GIT_RENAME_RE.finditer(patch_text))
    pending_minus: str | None = None
    for line in patch_text.splitlines():
        if line.startswith("--- "):
            p = _clean_diff_path(line[4:], "a/")
            pending_minus = None if p == "/dev/null" else p
        elif line.startswith("+++ "):
            p = _clean_diff_path(line[4:], "b/")
            if p == "/dev/null":
                if pending_minus:
                    targets.append(pending_minus)
            else:
                targets.append(p)
                if pending_minus and pending_minus != p:
                    targets.append(pending_minus)
            pending_minus = None
        elif line.startswith(("diff --git ", "@@ ")):
            pending_minus = None
    return targets


def _extract_payload_targets(payload: dict[str, object]) -> tuple[list[str], list[str]]:
    sources: list[dict[str, object]] = [payload]
    ti = payload.get("tool_input")
    if isinstance(ti, dict):
        sources.insert(0, ti)
    tool_name = str(payload.get("tool_name") or payload.get("tool") or "").lower()
    targets: list[str] = []
    commands: list[str] = []
    for src in sources:
        for k in PATH_KEYS:
            if isinstance(v := src.get(k), str) and v.strip():
                targets.append(v)
        if isinstance(edits := src.get("edits"), list):
            for ed in edits:
                if isinstance(ed, dict):
                    for k in ("file_path", "path", "Path"):
                        if isinstance(v := ed.get(k), str) and v.strip():
                            targets.append(v)
        for k in PATCH_KEYS:
            if isinstance(v := src.get(k), str) and v:
                targets.extend(_extract_diff_targets(v))
        if ("patch" in tool_name or "diff" in tool_name) and isinstance(v := src.get("input"), str):
            targets.extend(_extract_diff_targets(v))
        for k in CMD_KEYS:
            if isinstance(v := src.get(k), str) and v.strip():
                commands.append(v)
    return targets, commands


def _shell_tokens(cmd: str) -> list[str]:
    toks: list[str] = []
    for posix_mode in (True, False):
        try:
            toks.extend(shlex.split(cmd, posix=posix_mode))
        except ValueError:
            pass
    toks.extend(SHELL_SPLIT_RE.split(cmd))
    seen: set[str] = set()
    cleaned: list[str] = []
    for tok in toks:
        t = tok.strip().strip("'\"")
        if t.startswith("-") and ":" in t:
            t = t.split(":", 1)[1].strip().strip("'\"")
        if not t or t.startswith("-") or t in seen:
            continue
        seen.add(t)
        cleaned.append(t)
    return cleaned


def _split_statements(cmd: str) -> list[str]:
    if "<<" in cmd:
        return [cmd]
    parts, buf, quote, i, n = [], [], "", 0, len(cmd)
    while i < n:
        ch = cmd[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                i += 1
                buf.append(cmd[i])
            elif ch == quote:
                quote = ""
        elif ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch in (";", "\n", "|") or cmd[i : i + 2] in ("&&", "||"):
            if (seg := "".join(buf).strip()):
                parts.append(seg)
            buf = []
            if cmd[i : i + 2] in ("&&", "||"):
                i += 1
        else:
            buf.append(ch)
        i += 1
    if (seg := "".join(buf).strip()):
        parts.append(seg)
    return parts


def _update_cd_bases(seg: str, root: Path, cwd: Path, cur: Path, extra_bases: list[Path]) -> Path:
    for m in CD_OP_RE.finditer(seg):
        raw = _strip_win_extended((m.group(1) or m.group(2) or m.group(3) or "").strip())
        if not raw or raw == "-":
            continue
        t_os = raw.replace("/", os.sep)
        for anchor in dict.fromkeys((cur, cwd, root)):
            cand = Path(os.path.normpath(t_os if os.path.isabs(t_os) else os.path.join(str(anchor), t_os)))
            if cand not in extra_bases:
                extra_bases.append(cand)
        cur = Path(os.path.normpath(t_os if os.path.isabs(t_os) else os.path.join(str(cur), t_os)))
    return cur


def _redir_targets(seg: str) -> list[str]:
    dests = [m.group(1) or m.group(2) or m.group(3) for m in REDIR_DEST_RE.finditer(seg)]
    for m in TEE_DEST_RE.finditer(seg):
        dests.extend(_shell_tokens(m.group(1)))
    return [d for d in dests if d]


def _patch_file_targets(tokens: list[str], bases: list[Path]) -> list[str]:
    found: list[str] = []
    for tok in tokens:
        t_os = tok.replace("/", os.sep)
        for b in bases:
            p = Path(t_os) if os.path.isabs(t_os) else b / t_os
            try:
                if p.is_file() and p.stat().st_size <= 262_144:
                    found.extend(_extract_diff_targets(p.read_text(encoding="utf-8", errors="ignore")))
                    break
            except OSError:
                continue
    return found


def _cmd_head(seg: str) -> tuple[str, str]:
    stripped = CMD_PREFIX_RE.sub("", seg.strip())
    first = stripped.split(None, 1)[0].strip("'\"").lower() if stripped else ""
    if "/" in first or "\\" in first:
        first = os.path.basename(first.replace("\\", "/"))
    if first.endswith(".exe"):
        first = first[:-4]
    return stripped, first


def _check_shell_command(cmd: str, prefixes: list[str], root: Path, cwd: Path, root_keys: tuple[str, ...]) -> tuple[str, str] | None:
    extra_bases, cur = [], cwd
    segs = _split_statements(cmd)
    for sidx, seg in enumerate(segs):
        cur = _update_cd_bases(seg, root, cwd, cur, extra_bases)
        stripped, head = _cmd_head(seg)
        rehab_dests = [m.group(1) or m.group(2) or m.group(3) for m in REHAB_WRITE_FLAG_RE.finditer(stripped)]
        if REHAB_RATCHET_RE.search(stripped):
            rehab_dests.extend(m.group(1) or m.group(2) or m.group(3) for m in REHAB_BL_ARG_RE.finditer(stripped))
        for tok in rehab_dests:
            for rel in _candidate_rels(tok, root, cwd, root_keys, extra_bases):
                if (matched := _matches_protected(rel, prefixes, check_glob=True)):
                    return rel, matched
        for m in CURL_OUT_RE.finditer(stripped):
            tok = m.group(1) or m.group(2) or m.group(3) or ""
            for rel in _candidate_rels(tok, root, cwd, root_keys, extra_bases):
                if (matched := _matches_protected(rel, prefixes, check_glob=True)):
                    return rel, matched
        is_pipe_exec = bool(PY_WRITE_RE.search(stripped)) or bool(NODE_EVAL_RE.search(stripped)) or head in ("sh", "bash", "zsh", "pwsh", "powershell")
        is_head_write = (
            head in HEAD_WRITE_CMDS or is_pipe_exec
            or any(rx.search(stripped) for rx in (SED_INPLACE_RE, PERL_RUBY_INPLACE_RE, AWK_INPLACE_RE, DOTNET_FILE_WRITE_RE, GIT_WRITE_RE))
        )
        if is_head_write:
            if GIT_RESET_HARD_RE.search(stripped):
                return ".", prefixes[0]
            if (cm := GIT_CLEAN_RE.search(stripped)) and not _shell_tokens(re.sub(r"(?:-e|--exclude)(?:\s+\S+|=\S+)", "", cm.group(1))):
                return ".", prefixes[0]
            destructive = head in HEAD_DESTRUCTIVE_CMDS or bool(GIT_DESTRUCTIVE_RE.search(stripped))
            root_wipe = head in HEAD_ROOT_WIPE_CMDS or bool(GIT_ROOT_WIPE_RE.search(stripped))
            tokens, diff_tgts = _shell_tokens(stripped), _extract_diff_targets(stripped)
            if is_pipe_exec and sidx > 0:
                tokens.extend(_shell_tokens(segs[sidx - 1]))
            if PATCH_CMD_RE.search(stripped):
                diff_tgts.extend(_patch_file_targets(tokens, list(dict.fromkeys([cur, cwd, root, *extra_bases]))))
            for tok in [*tokens, *diff_tgts]:
                for rel in _candidate_rels(tok, root, cwd, root_keys, extra_bases):
                    if (matched := _matches_protected(rel, prefixes, check_parent=destructive, check_root=root_wipe, check_glob=True)):
                        return rel or ".", matched
        if REDIR_OP_RE.search(seg):
            for tok in _redir_targets(seg):
                for rel in _candidate_rels(tok, root, cwd, root_keys, extra_bases):
                    if (matched := _matches_protected(rel, prefixes, check_glob=True)):
                        return rel, matched
    return None


def main() -> int:
    root = _repo_root()
    prefixes = _load_protected_prefixes(root)
    if prefixes is None:
        return 2
    if not prefixes:
        return 0
    try:
        payload = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        return _block(f"Malformed JSON hook payload -- {exc}.", "Guard fails closed whenever protected paths are active and payload cannot be validated.", "Ensure the hook receives valid JSON from the tool harness.")
    if not isinstance(payload, dict):
        return _block(f"Hook payload must be a JSON object -- got {type(payload).__name__}.", "Guard fails closed on non-object hook payloads when protection is active.", "Pass a valid PreToolUse JSON object payload.")
    if "tool_input" in payload and payload["tool_input"] is not None and not isinstance(payload["tool_input"], dict):
        return _block("Hook 'tool_input' must be a JSON object.", "Guard fails closed on unexpected tool_input schema when protection is active.", "Pass a valid PreToolUse JSON payload with an object 'tool_input'.")

    cwd = Path.cwd().resolve()
    root_keys = tuple(dict.fromkeys((_norm_key(str(root)), _norm_key(os.path.realpath(str(root))))))
    targets, commands = _extract_payload_targets(payload)
    for target in targets:
        for rel in _candidate_rels(target, root, cwd, root_keys):
            if (matched := _matches_protected(rel, prefixes)):
                return _block(f"Blocked write to protected path '{rel}' -- matched '{matched}'.", "Acceptance tests, specs, and canonical context files are read-only for implementation workers.", "Fix the assigned implementation files instead, or escalate a genuine spec defect to the Lead.")
    for cmd in commands:
        if (hit := _check_shell_command(cmd, prefixes, root, cwd, root_keys)):
            return _block(f"Blocked shell mutation targeting protected path '{hit[0]}' -- matched '{hit[1]}'.", "Shell write/mutation commands cannot modify protected specs, acceptance tests, or harness config.", "Restrict shell writes to your assigned implementation files or escalate to the Lead.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
