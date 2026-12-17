"""Language-aware lexer, import/layer/AST parsers, file I/O, and suppression helpers."""

from __future__ import annotations

import ast
import fnmatch
import os
import posixpath
import re
from pathlib import Path, PurePosixPath
from typing import Iterable, NamedTuple

SKIP_DIRS = frozenset(".git .hg .svn .archive .rehab-tmp node_modules dist build out .next .nuxt .svelte-kit .turbo .venv venv __pycache__ .pytest_cache .mypy_cache .ruff_cache coverage .gradle .yarn .pnpm-store Pods Library Temp Obj obj bin Binaries Intermediate DerivedDataCache Saved Logs UserSettings PackageCache StreamingAssets .godot .import target vendor addons Packages ThirdParty".split())
HASH_EXTS = frozenset(".py .gd .sh .bash .yml .yaml .toml .rb .mk".split())
SLASH_EXTS = frozenset(".c .cpp .cc .cxx .h .hpp .cs .ts .tsx .js .jsx .mjs .cjs .rs .go .glsl .hlsl .shader .wgsl".split())
LUA_EXTS, JS_EXTS, C_EXTS = frozenset((".lua", ".luau")), frozenset(".ts .tsx .js .jsx .mjs .cjs".split()), frozenset(".c .cpp .cc .cxx .h .hpp".split())
CODE_EXTS, SCRIPT_EXTS, BUILD_FILENAMES = SLASH_EXTS | LUA_EXTS | frozenset((".py", ".gd")), frozenset(".sh .bash .ps1 .bat .cmd .mk".split()), frozenset(("Makefile", "GNUmakefile", "package.json"))
UE_UHT_EXTS, UE_UHT_RE, UE_PP_RE = frozenset((".h", ".hpp", ".cpp")), re.compile(r"^\s*(?:UCLASS|USTRUCT|UENUM|UINTERFACE|UDELEGATE|UPROPERTY|UFUNCTION)\b"), re.compile(r"^\s*#\s*if(?:def)?\s+.*WITH_EDITORONLY_DATA\b")
SUPPRESS_RE = re.compile(r"rehab-lint:\s*disable=([A-Za-z0-9_,\-\*]+)", re.IGNORECASE)
ALLOWED_PREFIXES = (
    "///", "//!", "/**", "/*!", "#!", "--!", "#region", "#endregion", "# type:", "# noqa", "# ruff:", "# fmt:", "# isort:",
    "# pyright:", "# mypy:", "# pylint:", "# pragma:", "# -*- coding:", "# coding:", "// eslint", "// @ts-",
    "// prettier-", "// biome-", "// ReSharper", "// NOLINT", "// clang-format", "// v8 ignore", "// c8 ignore",
    "// istanbul", "// IWYU", "// @vite-ignore", "//#region", "//#endregion", "// #region", "// #endregion",
    "/* eslint", "/* istanbul", "/* c8 ignore", "/* v8 ignore", "/* @vite-ignore", "/* prettier-", "/* biome-",
    "/* webpack", "/* @__PURE__", "/* #__PURE__", "/*@__PURE__", "/*#__PURE__",
)
ALLOWED_TAGS_RE = re.compile(r"^(?:WHY|INVARIANT|SAFETY|HACK):", re.IGNORECASE)
LICENSE_RE, BANNER_RE = re.compile(r"(?:\bCopyright\b|SPDX-)", re.IGNORECASE), re.compile(r"^[=\-~*#_+|]{4,}|[=\-~*#]{4,}\s*$")
NARRATION_RE = re.compile(r"^(?:import(?:s|ing)?\b|define\b|initialize\b|init\b|create\b|set\b|get\b|update\b|return(?:s|ing)?\s+(?:the|a|an|this|result|value|data|null|none|true|false|it)\b|loop\b|iterate\b|check if\b|handle\b|render\b|helper function\b|main function\b|export\b|declare\b|setup\b|start\b|end of\b|step \d+[:\s]|added\b|fixed\b|changed\b|updated\b|removed\b)", re.IGNORECASE)
RATIONALE_RE = re.compile(r"(?:\b(?:because|prevent|avoid|workaround|bug|issue|rfc|http|https|must|upstream|deadlock|unity|unreal|godot|gpu|race|compat|cve)\b|#\d+)", re.IGNORECASE)
CODE_KW_RE = re.compile(r"^(?:const |let |var |function |class |def |import |from |return |if\s*\(|for\s*\(|while\s*\(|public |private |protected |using |#include |func |export |local |fn |struct |enum |await )")
CODE_SYNTAX_RE = re.compile(r"(?:[=;({:]|->|=>|^#include\s+[<\"']|^from\s+[\w.]+\s+import\b)")
BLOCK_WRAP_RE = re.compile(r"^(?:/\*|--\[=*\[|<#)|(?:\*/|\]=*\]|#>)$")

_DQ, _SQ = r'"[^"\\\n]*(?:\\.[^"\\\n]*)*(?:"|$)', r"'[^'\\\n]*(?:\\.[^'\\\n]*)*(?:'|$)"
_TQ, _TS, _BCMT = r'"""[^"\\]*(?:(?:\\[\s\S]|"(?!""))[^"\\]*)*(?:"""|$)', r"'''[^'\\]*(?:(?:\\[\s\S]|'(?!''))[^'\\]*)*(?:'''|$)", r"/\*[\s\S]*?(?:\*/|$)"
_JS_RE = r"(?:^|=>|[=(,\[{:;!?&|^+\-*%~\n]|\b(?:return|case|throw|in|of|typeof|void|delete|yield|await|else|do|default)\b)[ \t]*/(?:\\[^\n]|\[(?:[^\]\\\n]|\\[^\n])*\]|[^/\\\[\n*])(?:\\[^\n]|\[(?:[^\]\\\n]|\\[^\n])*\]|[^/\\\[\n])*/[dgimsuvy]*"
_LEX_TABLE = {
    "py": re.compile(rf"(?P<mstr>{_TQ}|{_TS})|(?P<sstr>{_DQ}|{_SQ})|(?P<lcmt>#[^\n]*)"),
    "hash": re.compile(rf"(?P<sstr>{_DQ}|'[^'\n]*')|(?P<lcmt>#[^\n]*)"),
    "js": re.compile(rf"(?P<mstr>`[^`\\]*(?:\\[\s\S][^`\\]*)*(?:`|$))|(?P<sstr>{_DQ}|{_SQ})|(?P<regex>{_JS_RE})|(?P<bcmt>{_BCMT})|(?P<lcmt>(?<!\\)//[^\n]*)"),
    "go": re.compile(rf"(?P<mstr>`[^`]*(?:`|$))|(?P<sstr>{_DQ}|{_SQ})|(?P<bcmt>{_BCMT})|(?P<lcmt>//[^\n]*)"),
    "cs": re.compile(rf'(?P<mstr>(?P<csq>"{{3,}})[\s\S]*?(?:(?P=csq)|$)|@"(?:""|[^"])*(?:"|$))|(?P<sstr>{_DQ}|{_SQ})|(?P<bcmt>{_BCMT})|(?P<lcmt>//[^\n]*)'),
    "rs": re.compile(rf"""(?P<mstr>(?<![A-Za-z0-9_])b?r(?P<rh>#*)"[\s\S]*?"(?P=rh))|(?P<sstr>{_DQ}|'(?:[^'\\\n]|\\(?:[nrt0'"\\]|x[0-9a-fA-F]{{2}}|u\{{[0-9a-fA-F_]+\}}))')|(?P<bcmt>{_BCMT})|(?P<lcmt>//[^\n]*)"""),
    "c": re.compile(rf'(?P<mstr>(?<![A-Za-z0-9_])(?:u8|[uUL])?R"(?P<cd>[^\s()\\]{{0,16}})\([\s\S]*?(?:\)(?P=cd)"|$))|(?P<sstr>{_DQ}|(?<![A-Za-z0-9_]){_SQ})|(?P<bcmt>{_BCMT})|(?P<lcmt>//[^\n]*)'),
    "lua": re.compile(rf"(?P<bcmt>--\[(?P<beq>=*)\[[\s\S]*?(?:\](?P=beq)\]|$))|(?P<lcmt>--[^\n]*)|(?P<mstr>\[(?P<meq>=*)\[[\s\S]*?(?:\](?P=meq)\]|$))|(?P<sstr>{_DQ}|{_SQ})"),
    "ps1": re.compile(r'(?P<sstr>"[^"`\n]*(?:`.[^"`\n]*)*(?:"|$)|\'[^\'\n]*\')|(?P<bcmt><#[\s\S]*?(?:#>|$))|(?P<lcmt>#[^\n]*)'),
    "bat": re.compile(r"(?im)(?P<lcmt>^[ \t]*(?:::|rem(?:\s|$))[^\n]*)"),
}
JS_IMP_RES = (
    re.compile(r"\b(?:import|export)\s+(?:type\s+)?(?:\*\s+as\s+\w+|\w+(?:\s*,\s*(?:\{[^;{}]*\}|\*\s+as\s+\w+))?|\{[^;{}]*\})\s+from\s+['\"]([^'\"]+)['\"]"),
    re.compile(r"(?:^|[;\n])\s*import\s+['\"]([^'\"]+)['\"]"),
    re.compile(r"\b(?:import|require)\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"),
)
PY_FROM_RE = re.compile(r"(?m)^\s*from\s+(\.+[A-Za-z0-9_.]*|[A-Za-z0-9_.]+)\s+import\s+(?:\(([^)]*)\)|([^\n;]+))")
PY_IMP_RE = re.compile(r"(?m)^\s*import\s+([^\n;]+)")
CPP_INC_RE = re.compile(r'(?m)^\s*#\s*include\s*[<"]([^>"]+)[>"]')
CS_USE_RE = re.compile(r"(?m)^\s*(?:global\s+)?using\s+(?:static\s+)?(?:[A-Za-z_]\w*\s*=\s*)?([A-Za-z_][A-Za-z0-9_.]*)\s*;")
GD_IMP_RE = re.compile(r"""\b(?:preload|load)\s*\(\s*['"]([^'"]+)['"]\s*\)|^\s*extends\s+['"]([^'"]+)['"]|^\s*extends\s+([A-Za-z_][A-Za-z0-9_.]*)""", re.MULTILINE)
LUA_STR_RE = re.compile(r"""\brequire\s*(?:\(\s*)?['"]([^'"]+)['"]""")
LUA_EXPR_RE = re.compile(r"\brequire\s*\(\s*([A-Za-z_][A-Za-z0-9_.:]*)\s*\)")
RS_USE_RE = re.compile(r"(?m)^\s*(?:pub(?:\([^)]*\))?\s+)?use\s+([A-Za-z_][A-Za-z0-9_:]*)")
GO_SINGLE_RE = re.compile(r'(?m)^\s*import\s+(?:[A-Za-z_.]\w*\s+)?"([^"]+)"')
GO_BLOCK_RE = re.compile(r"(?ms)^\s*import\s*\(([^)]*)\)")
UNSAFE_DESER = frozenset({("pickle", "load"), ("pickle", "loads"), ("_pickle", "load"), ("_pickle", "loads"), ("joblib", "load"), ("cloudpickle", "load"), ("cloudpickle", "loads"), ("dill", "load"), ("dill", "loads")})
UNPICKLER_MODS, UNSAFE_YAML_FNS = frozenset(("pickle", "_pickle", "cloudpickle", "dill")), frozenset(("unsafe_load", "unsafe_load_all", "full_load", "full_load_all"))
SAFE_YAML_LOADERS, _BARE_EXTS = frozenset(("SafeLoader", "CSafeLoader", "BaseLoader", "CBaseLoader")), {".py": (".py", ".pyi"), ".cs": (".cs",), ".rs": (".rs",), ".gd": (".gd",), ".lua": (".lua", ".luau"), ".luau": (".lua", ".luau")}
CommentToken = NamedTuple("CommentToken", [("line_no", int), ("text", str), ("is_block", bool), ("is_trailing", bool)])


def normalize_rel(raw: str) -> str:
    """Normalize a repository-relative path with forward slashes and no leading './'."""
    return re.sub(r"^(?:\./)+", "", raw.replace("\\", "/"))


def is_excluded(rel: str, excludes: list[str], is_dir: bool = False) -> bool:
    """Return True if repo-relative path matches any exclude prefix or fnmatch glob."""
    norm = normalize_rel(rel).rstrip("/")
    for ex in excludes:
        pat = normalize_rel(ex).rstrip("/")
        if not pat:
            continue
        cands = (pat, pat[3:]) if pat.startswith("**/") else (pat,)
        for cp in cands:
            if not cp:
                continue
            if any(c in cp for c in "*?["):
                if fnmatch.fnmatch(norm, cp) or (is_dir and fnmatch.fnmatch(norm + "/", cp)):
                    return True
            elif norm == cp or norm.startswith(cp + "/"):
                return True
    return False


def iter_repo_files(root: Path, excludes: list[str]) -> Iterable[Path]:
    """Yield non-excluded files under root in deterministic sorted order."""
    found: list[tuple[str, Path]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        rd = "" if base == root else normalize_rel(base.relative_to(root).as_posix())
        dirnames[:] = [d for d in sorted(dirnames) if d not in SKIP_DIRS and not is_excluded(f"{rd}/{d}" if rd else d, excludes, True)]
        found.extend((rel, base / fn) for fn in sorted(filenames) if not is_excluded(rel := (f"{rd}/{fn}" if rd else fn), excludes, False))
    yield from (p for _, p in sorted(found, key=lambda item: item[0]))


def read_text_safe(path: Path, max_bytes: int = 1_048_576) -> str | None:
    """Safely read UTF-8/UTF-16 text up to max_bytes, rejecting binary/NUL files."""
    try:
        if path.stat().st_size > max_bytes:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) > max_bytes or data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return None
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    return None if b"\x00" in data else data.decode("utf-8-sig", errors="replace")


def _lex_key(ext: str, filename: str = "") -> str | None:
    e, fn_l = ext.lower(), filename.lower()
    if e in (".py", ".gd"):
        return "py"
    if filename in ("Makefile", "GNUmakefile") or fn_l == ".env" or fn_l.startswith(".env.") or e in HASH_EXTS or e == ".env":
        return "hash"
    if e in JS_EXTS:
        return "js"
    return e[1:] if e in (".go", ".cs", ".rs") else ("c" if e in SLASH_EXTS else ("lua" if e in LUA_EXTS else ("ps1" if e == ".ps1" else ("bat" if e in (".bat", ".cmd") else None))))


def lex_source(text: str, ext: str, filename: str = "") -> tuple[list[CommentToken], list[str]]:
    """Extract language-aware comments and return comment/multiline-string-masked code lines."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    key = _lex_key(ext, filename)
    if not key:
        return [], text.split("\n")
    comments, out, pos, line, has_code = [], [], 0, 1, False
    for m in _LEX_TABLE[key].finditer(text):
        if (gap := text[pos : m.start()]):
            out.append(gap)
            nl = gap.count("\n")
            line += nl
            has_code = bool(gap.rsplit("\n", 1)[-1].strip()) if nl else (has_code or bool(gap.strip()))
        kind, seg = m.lastgroup, m.group(0)
        is_cmt = kind in ("lcmt", "bcmt")
        if is_cmt:
            comments.append(CommentToken(line, seg.strip(), kind == "bcmt", has_code))
        out.append("".join("\n" if c == "\n" else " " for c in seg) if (is_cmt or (kind == "mstr" and "\n" in seg)) else seg)
        if not is_cmt:
            has_code = True
        if (nl_seg := seg.count("\n")):
            line, has_code = line + nl_seg, not is_cmt
        pos = m.end()
    out.append(text[pos:])
    return comments, "".join(out).split("\n")


def strip_comment_leader(text: str, is_block: bool) -> str:
    """Strip leading comment syntax tokens to inspect comment body text."""
    s = text.strip()
    return BLOCK_WRAP_RE.sub("", s).strip().lstrip("*").strip() if is_block else re.sub(r"^(?:///|//|##|#|--|::|rem(?=\s|$))", "", s, flags=re.IGNORECASE).strip()


def is_allowed_comment(token: CommentToken, ext: str, raw_lines: list[str]) -> bool:
    """Return True if a comment matches doc, tool directive, rationale, or UE5 tooltip allowlists."""
    s, ext_l = token.text.strip(), ext.lower()
    if SUPPRESS_RE.search(s) or LICENSE_RE.search(s) or any(s.startswith(p) for p in ALLOWED_PREFIXES) or ALLOWED_TAGS_RE.match(strip_comment_leader(s, token.is_block)):
        return True
    if (ext_l == ".gd" and s.startswith("##") and not s.startswith("###") and not BANNER_RE.search(s[2:].strip())) or (ext_l in LUA_EXTS and s.startswith("---") and not s.startswith("----") and not BANNER_RE.search(s[3:].strip())):
        return True
    if ext_l in UE_UHT_EXTS and not token.is_block and not token.is_trailing and s.startswith("//") and not s.startswith("///"):
        idx = token.line_no - 1
        while idx < len(raw_lines) and (raw_lines[idx].lstrip().startswith("//") or UE_PP_RE.match(raw_lines[idx])):
            idx += 1
        return idx < len(raw_lines) and bool(UE_UHT_RE.match(raw_lines[idx]))
    return False


def extract_suppressions(comments: list[CommentToken]) -> dict[int, set[str]]:
    """Map 1-based line numbers to disabled rule IDs from inline directives."""
    sup: dict[int, set[str]] = {}
    for tok in comments:
        for m in SUPPRESS_RE.finditer(tok.text):
            rules = {r.strip().upper() for r in m.group(1).split(",") if r.strip()}
            end_ln = tok.line_no + tok.text.count("\n")
            for ln in range(tok.line_no, end_ln + (1 if tok.is_trailing else 2)):
                sup.setdefault(ln, set()).update(rules)
    return sup


def is_suppressed(suppressions: dict[int, set[str]], line_no: int, rule: str) -> bool:
    """Check whether rule is suppressed at 1-based line_no."""
    active = suppressions.get(line_no)
    return bool(active and (rule.upper() in active or "ALL" in active or "*" in active))


def classify_slop_comment(token: CommentToken, ext: str, raw_lines: list[str], strict_zero: bool) -> str | None:
    """Return slop classification ('strict', 'banner', 'commented_code', 'narration') or None."""
    if is_allowed_comment(token, ext, raw_lines):
        return None
    if strict_zero:
        return "strict"
    body = strip_comment_leader(token.text, token.is_block)
    if not (first := body.splitlines()[0].strip() if body else ""):
        return None
    if BANNER_RE.search(first):
        return "banner"
    return "commented_code" if (CODE_KW_RE.match(first) and CODE_SYNTAX_RE.search(first)) else ("narration" if (len(body) < 85 and NARRATION_RE.match(first) and not RATIONALE_RE.search(body)) else None)


def extract_imports(code_text: str, ext: str) -> list[tuple[int, str, str]]:
    """Extract (line_no, target, kind) imports from comment-stripped source text."""
    e, out = ext.lower(), []
    ln_at = lambda pos: code_text.count("\n", 0, pos) + 1
    if e in JS_EXTS:
        for rx in JS_IMP_RES:
            out.extend((ln_at(m.start()), t, "rel" if t.startswith(("./", "../")) else "mod") for m in rx.finditer(code_text) if (t := m.group(1).strip()))
    elif e == ".py":
        for m in PY_FROM_RE.finditer(code_text):
            mod, names, ln = m.group(1), (m.group(2) or m.group(3) or ""), ln_at(m.start())
            toks = [tok for it in names.split(",") if (tok := (it.strip().split()[0] if it.strip() else "")) and tok != "*" and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", tok)]
            if mod.startswith(".") and not mod.lstrip("."):
                out.extend((ln, mod + tok, "rel") for tok in toks)
            else:
                kind = "rel" if mod.startswith(".") else "mod"
                out.append((ln, mod, kind))
                out.extend((ln, f"{mod}.{tok}", kind) for tok in toks)
        for m in PY_IMP_RE.finditer(code_text):
            ln = ln_at(m.start())
            out.extend((ln, tok, "mod") for it in m.group(1).split(",") if (tok := (it.strip().split()[0] if it.strip() else "")) and re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", tok))
    elif e in C_EXTS:
        out.extend((ln_at(m.start()), t, "rel" if t.startswith(("./", "../")) else "mod") for m in CPP_INC_RE.finditer(code_text) if (t := m.group(1).strip()))
    elif e == ".cs":
        out.extend((ln_at(m.start()), m.group(1), "mod") for m in CS_USE_RE.finditer(code_text))
    elif e == ".gd":
        out.extend((ln_at(m.start()), t, "res" if t.startswith("res://") else ("rel" if t.startswith(("./", "../")) else "mod")) for m in GD_IMP_RE.finditer(code_text) if (t := (m.group(1) or m.group(2) or m.group(3) or "").strip()))
    elif e in LUA_EXTS:
        out.extend((ln_at(m.start()), t, "rel" if t.startswith(("./", "../", "@self/")) else "mod") for m in LUA_STR_RE.finditer(code_text) if (t := m.group(1).strip()))
        out.extend((ln_at(m.start()), t, "rel" if t.startswith("script.") else "mod") for m in LUA_EXPR_RE.finditer(code_text) if (t := m.group(1).strip()))
    elif e == ".rs":
        out.extend((ln_at(m.start()), m.group(1), "rel" if m.group(1).startswith("super::") else ("crate" if m.group(1).startswith("crate::") else "mod")) for m in RS_USE_RE.finditer(code_text))
    elif e == ".go":
        out.extend((ln_at(m.start()), m.group(1), "mod") for m in GO_SINGLE_RE.finditer(code_text))
        for bm in GO_BLOCK_RE.finditer(code_text):
            out.extend((ln_at(bm.start(1) + sm.start()), sm.group(1), "mod") for sm in re.finditer(r'"([^"]+)"', bm.group(1)))
    return out


def layer_from_parts(parts: list[str], layers: list[str], roots: list[tuple[str, ...]], is_import: bool = False) -> int | None:
    """Resolve layer index strictly from directory path under layer_roots or top-level dir."""
    low = [p.lower() for p in parts if p]
    if not low:
        return None
    lidx = {l.lower(): i for i, l in enumerate(layers)}
    for r in roots:
        rl = tuple(p.lower() for p in r)
        if len(low) > len(rl) and tuple(low[: len(rl)]) == rl:
            rem = low[len(rl) :]
            return next((lidx[s] for s in (rem[:-1] if is_import and len(rem) >= 2 else rem) if s in lidx), None)
    return lidx.get(low[0])


def resolve_rel_import(rel: str, target: str, ext: str) -> str:
    """Resolve relative import paths (./, ../, Python dots, Luau script.Parent, Rust super::)."""
    parent = "" if (p := PurePosixPath(rel).parent.as_posix()) == "." else p
    up = lambda b, n: b if n <= 0 else up(posixpath.dirname(b), n - 1)
    if ext == ".py" and target.startswith("."):
        dots = len(target) - len(target.lstrip("."))
        base, rest = up(parent, dots - 1), target[dots:].replace(".", "/")
    elif ext in LUA_EXTS and target.startswith("script."):
        segs = target.split(".")[1:]
        cnt = next((i for i, s in enumerate(segs) if s != "Parent"), len(segs))
        base, rest = up(parent, cnt - 1), "/".join(segs[cnt:])
    elif ext in LUA_EXTS and target.startswith("@self/"):
        base, rest = parent, target[6:]
    elif ext == ".rs" and target.startswith("super::"):
        segs = target.split("::")
        cnt = next((i for i, s in enumerate(segs) if s != "super"), len(segs))
        base, rest = up(parent, cnt), "/".join(segs[cnt:])
    else:
        base, rest = parent, target
    return normalize_rel(posixpath.normpath(f"{base}/{rest}" if base else rest))


def _bare_layer_exists(root: Path, rel: str, target: str, ext: str, lidx: dict[str, int], roots: list[tuple[str, ...]]) -> bool:
    rel_t = "" if ext == ".go" else (target.replace("\\", "/").strip("/") if (ext in C_EXTS | JS_EXTS or "/" in target or "\\" in target or Path(target).suffix.lower() in CODE_EXTS) else re.sub(r"::|\.", "/", target).strip("/"))
    if not rel_t or ".." in rel_t.split("/"):
        return False
    bases, parts = [root.joinpath(*r) for r in roots], list(PurePosixPath(rel).parts[:-1])
    if (li := next((i for i, p in enumerate(parts) if p.lower() in lidx), None)) is not None:
        bases.append(root.joinpath(*parts[:li]) if li else root)
    exts = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs") if ext in JS_EXTS else ((".h", ".hpp", ".hh", ".hxx") if ext in C_EXTS else _BARE_EXTS.get(ext, ()))
    return any(b.is_dir() and ((b / rel_t).exists() or any((b / (rel_t + e)).is_file() for e in exts)) for b in dict.fromkeys(bases))


def target_layer_idx(rel: str, target: str, kind: str, ext: str, layers: list[str], roots: list[tuple[str, ...]], prefixes: list[str], root: Path | None = None) -> int | None:
    """Determine target layer index from relative/res/crate, internal_prefixes, or disk-verified bare imports."""
    lidx = {l.lower(): i for i, l in enumerate(layers)}
    if kind in ("rel", "res"):
        return layer_from_parts(list(PurePosixPath(normalize_rel(target[6:]) if kind == "res" else resolve_rel_import(rel, target, ext)).parts), layers, roots, is_import=True)
    if kind == "crate":
        segs = [s.lower() for s in target.split("::")[1:] if s]
        return next((lidx[s] for s in (segs[:-1] if len(segs) >= 2 else segs) if s in lidx), None)
    t_low = target.lower()
    for pref in prefixes:
        if not (p_low := pref.lower()):
            continue
        if p_low.endswith(("/", ".", "::", "\\")) and t_low.startswith(p_low):
            rem = target[len(pref) :]
        elif t_low == p_low or any(t_low.startswith(p_low + s) for s in ("/", ".", "::", "\\")):
            rem = target[len(pref) :].lstrip("/.\\:")
        else:
            continue
        rem = str(PurePosixPath(rem).with_suffix("")) if Path(rem).suffix.lower() in CODE_EXTS else rem
        segs = [s.lower() for s in re.split(r"[/\\.]|::", rem) if s]
        return hit if (hit := layer_from_parts(segs, layers, roots, is_import=True)) is not None else next((lidx[s] for s in (segs[:-1] if len(segs) >= 2 else segs) if s in lidx), None)
    if root is not None:
        segs = [s.lower() for s in re.split(r"[/\\.]|::", str(PurePosixPath(target).with_suffix("")) if Path(target).suffix.lower() in CODE_EXTS else target) if s]
        cand = lidx[segs[0]] if segs and segs[0] in lidx else next((lidx[s] for s in segs[:-1] if s in lidx), None)
        if cand is not None and _bare_layer_exists(root, rel, target, ext, lidx, roots):
            return cand
    return None


def _call_target(func: ast.AST, mod_alias: dict[str, str], fn_alias: dict[str, tuple[str, str]]) -> tuple[str, str, tuple[str, ...]] | None:
    if isinstance(func, ast.Name) and func.id in fn_alias:
        m, f = fn_alias[func.id]
        return m, f, (m, f)
    chain, cur = [], func
    while isinstance(cur, ast.Attribute):
        chain.append(cur.attr)
        cur = cur.value
    if not (isinstance(cur, ast.Name) and chain):
        return None
    chain.reverse()
    return (fn_alias[cur.id][0], chain[-1], (*fn_alias[cur.id], *chain)) if cur.id in fn_alias else (mod_alias.get(cur.id, cur.id), chain[-1], (mod_alias.get(cur.id, cur.id), *chain))


def find_unsafe_python_loads(text: str) -> list[tuple[int, str]]:
    """Detect unsafe torch/pickle/joblib/cloudpickle/dill/numpy/yaml loads via Python AST."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    mod_alias, fn_alias, unpickler_vars, hits = {"np": "numpy"}, {}, set(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mod_alias.update({(al.asname or al.name.split(".")[0]): al.name.split(".")[0] for al in node.names})
        elif isinstance(node, ast.ImportFrom) and node.module:
            fn_alias.update({(al.asname or al.name): (node.module.split(".")[0], al.name) for al in node.names})
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and (t := _call_target(node.value.func, mod_alias, fn_alias)) and t[0] in UNPICKLER_MODS and t[1] == "Unpickler":
            unpickler_vars.update(tg.id for tg in node.targets if isinstance(tg, ast.Name))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Attribute) and node.func.attr == "load":
            if isinstance(node.func.value, ast.Call) and (inner := _call_target(node.func.value.func, mod_alias, fn_alias)) and inner[0] in UNPICKLER_MODS and inner[1] == "Unpickler":
                hits.append((node.lineno, f"Unsafe deserialization call {inner[0]}.Unpickler().load()"))
                continue
            if isinstance(node.func.value, ast.Name) and node.func.value.id in unpickler_vars:
                hits.append((node.lineno, "Unsafe deserialization call Unpickler().load()"))
                continue
        if not (tgt := _call_target(node.func, mod_alias, fn_alias)):
            continue
        mod, fn, chain = tgt
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        if mod == "torch" and fn == "load" and (len(chain) == 2 or chain[1] == "serialization") and not (isinstance(wo := kw.get("weights_only"), ast.Constant) and wo.value is True):
            hits.append((node.lineno, f"{'.'.join(chain)}() called without literal weights_only=True"))
        elif len(chain) == 2 and (mod, fn) in UNSAFE_DESER:
            hits.append((node.lineno, f"Unsafe deserialization call {mod}.{fn}()"))
        elif len(chain) == 2 and mod == "numpy" and fn == "load" and isinstance(ap := kw.get("allow_pickle", node.args[2] if len(node.args) >= 3 else None), ast.Constant) and ap.value is True:
            hits.append((node.lineno, "numpy.load() called with allow_pickle=True"))
        elif len(chain) == 2 and mod == "yaml" and fn in UNSAFE_YAML_FNS:
            hits.append((node.lineno, f"Unsafe yaml.{fn}() call"))
        elif len(chain) == 2 and mod == "yaml" and fn in ("load", "load_all"):
            ld = kw.get("Loader", node.args[1] if len(node.args) >= 2 else None)
            if (ld.id if isinstance(ld, ast.Name) else (ld.attr if isinstance(ld, ast.Attribute) else "")) not in SAFE_YAML_LOADERS:
                hits.append((node.lineno, f"yaml.{fn}() called without SafeLoader"))
    return hits
