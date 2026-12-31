import re
from pathlib import Path

SHELL_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
PY_RUNNER_RE = re.compile(r"^python(?:3(?:\.\d+)?)?$")


def _split_shell_segments(cmd_line: str) -> list[list[str]]:
    segments: list[list[str]] = []
    cur_seg: list[str] = []
    cur_tok: list[str] = []
    in_single = False
    in_double = False
    idx = 0
    n = len(cmd_line)

    def flush_tok() -> None:
        if cur_tok:
            cur_seg.append("".join(cur_tok))
            cur_tok.clear()

    def flush_seg() -> None:
        flush_tok()
        if cur_seg:
            segments.append(list(cur_seg))
            cur_seg.clear()

    while idx < n:
        ch = cmd_line[idx]
        if in_single:
            if ch == "'":
                in_single = False
            else:
                cur_tok.append(ch)
            idx += 1
            continue
        if in_double:
            if ch == "\\" and idx + 1 < n and cmd_line[idx + 1] in ('"', "\\", "$", "`"):
                cur_tok.append(cmd_line[idx + 1])
                idx += 2
                continue
            if ch == '"':
                in_double = False
            else:
                cur_tok.append(ch)
            idx += 1
            continue
        if ch == "'":
            in_single = True
            idx += 1
            continue
        if ch == '"':
            in_double = True
            idx += 1
            continue
        if ch == "\\" and idx + 1 < n and (cmd_line[idx + 1].isspace() or cmd_line[idx + 1] in ('"', "'", "\\")):
            cur_tok.append(cmd_line[idx + 1])
            idx += 2
            continue
        if ch in (";", "|", "&", "(", ")"):
            flush_seg()
            if ch in ("|", "&") and idx + 1 < n and cmd_line[idx + 1] == ch:
                idx += 2
            else:
                idx += 1
            continue
        if ch.isspace():
            flush_tok()
            idx += 1
            continue
        cur_tok.append(ch)
        idx += 1

    flush_seg()
    return segments


def _norm_script_arg(tok: str) -> str:
    cleaned = tok.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _segment_invokes_script(tokens: list[str], script_rel: str) -> bool:
    idx = 0
    n = len(tokens)
    while idx < n and tokens[idx] in ("!", "then", "do", "else", "elif", "time"):
        idx += 1
    while idx < n and SHELL_ENV_ASSIGN_RE.fullmatch(tokens[idx]):
        idx += 1
    if idx < n and Path(tokens[idx]).name.lower() == "env":
        idx += 1
        while idx < n:
            if tokens[idx] in ("-u", "--unset") and idx + 1 < n:
                idx += 2
                continue
            if tokens[idx].startswith("-") or SHELL_ENV_ASSIGN_RE.fullmatch(tokens[idx]):
                idx += 1
                continue
            break
    if idx >= n:
        return False

    runner = Path(tokens[idx]).name.lower()
    for suf in (".exe", ".cmd", ".bat"):
        if runner.endswith(suf):
            runner = runner[: -len(suf)]
            break
    idx += 1

    if script_rel.endswith(".py"):
        if runner == "uv":
            if idx >= n or tokens[idx] != "run":
                return False
            idx += 1
            uv_val_flags = {"--python", "-p", "--with", "-w", "--directory", "--project", "--from", "--env-file", "--group"}
            while idx < n and tokens[idx].startswith("-"):
                if tokens[idx] == "--":
                    idx += 1
                    break
                if tokens[idx] in uv_val_flags:
                    idx += 2
                    continue
                idx += 1
            if idx < n:
                sub_runner = Path(tokens[idx]).name.lower().removesuffix(".exe")
                if sub_runner == "py" or PY_RUNNER_RE.fullmatch(sub_runner):
                    idx += 1
        elif runner != "py" and not PY_RUNNER_RE.fullmatch(runner):
            return False

        py_val_flags = {"-X", "-W", "--check-hash-based-pycs"}
        while idx < n:
            tok = tokens[idx]
            if tok == "--":
                idx += 1
                break
            if tok in ("-c", "-m", "--version", "-V") or tok.startswith(("-c", "-m")):
                return False
            if tok in py_val_flags:
                idx += 2
                continue
            if tok.startswith("-"):
                idx += 1
                continue
            break
        return idx < n and _norm_script_arg(tokens[idx]) == script_rel

    if script_rel.endswith((".ts", ".mjs", ".js")):
        if runner == "deno":
            if idx >= n or tokens[idx] != "run":
                return False
            idx += 1
        elif runner not in ("node", "tsx", "bun"):
            return False

        node_stop_flags = {"-e", "--eval", "-p", "--print", "-c", "--check", "--test", "-v", "--version"}
        node_val_flags = {
            "-C",
            "--conditions",
            "-r",
            "--require",
            "--import",
            "--loader",
            "--experimental-loader",
            "--env-file",
            "--env-file-if-exists",
            "--config",
            "--max-old-space-size",
            "--openssl-config",
        }
        while idx < n:
            tok = tokens[idx]
            if tok == "--":
                idx += 1
                break
            if tok in node_stop_flags:
                return False
            if tok in node_val_flags:
                idx += 2
                continue
            if tok.startswith("-"):
                idx += 1
                continue
            break
        return idx < n and _norm_script_arg(tokens[idx]) == script_rel

    if runner not in ("bash", "sh", "pwsh", "powershell"):
        return False
    while idx < n:
        tok = tokens[idx]
        if tok == "--":
            idx += 1
            break
        if tok in ("-c", "-Command"):
            return False
        if tok.startswith("-"):
            idx += 1
            continue
        break
    return idx < n and _norm_script_arg(tokens[idx]) == script_rel
