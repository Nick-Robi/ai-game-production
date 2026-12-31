import ast
import re
from collections import deque
from functools import lru_cache
from pathlib import Path

if __package__:
    from .repository_frontmatter import _strip_inline_comment, _unquote, parse_frontmatter
else:
    from repository_frontmatter import _strip_inline_comment, _unquote, parse_frontmatter

PINNED_MODEL_RE = re.compile(r"^gemini-(?:helium|\d+(?:\.\d+)?-[a-z0-9][a-z0-9.-]*)$")
GENERIC_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")
DEPRECATED_GEMINI_RE = re.compile(r"^gemini-(?:1(?:\.\d+)?|2\.0|2\.5)-")
VALID_CAPABILITY_TIERS = frozenset({
    "frontier_reasoning", "frontier_coding", "frontier_multimodal", "balanced_workhorse", "fast_throughput",
})
VALID_PROVIDER_POLICIES = frozenset({"gemini_first_adaptive", "gemini_only"})
CORE_SHARED_STUDIO_SKILLS = (
    "3d-model-design", "3d-rigging-animation", "agent-memory-engineer", "ai-asset-benchmarking",
    "deep-research", "game-data-architecture", "game-postmortem-analyst", "gamedev-research-intelligence",
    "gameplay-perception", "gemini-frontend-design", "mcp-reliability-engineer", "mobile-game-production",
    "persistent-world-engineer", "skill-scout", "web-threejs-vite-game",
)
VENDORED_STUDIO_SKILLS = (
    "design-taste-frontend", "emil-design-eng", "glsl-shader-toolkit", "godot-export",
    "godot-gdscript-headless-testing", "godot-multiplayer", "hd2d-world-builder", "impeccable",
    "make-interfaces-feel-better", "mcp-builder", "mm-terminology", "skill-creator", "steam-publish",
    "threejs-gltf-loading", "unity-build-pipeline", "unity-csharp-scripting", "unreal-cpp-gameplay",
    "unreal-niagara", "unreal-packaging", "unslop-anything", "web-design-guidelines", "webapp-testing",
)


def _extract_flag_literals(call: ast.Call) -> set[str]:
    flags = {a.value for a in call.args if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.startswith("-")}
    is_bool_opt = any(
        kw.arg == "action" and (
            (isinstance(kw.value, ast.Attribute) and kw.value.attr == "BooleanOptionalAction")
            or (isinstance(kw.value, ast.Name) and kw.value.id == "BooleanOptionalAction")
        )
        for kw in call.keywords
    )
    if is_bool_opt:
        flags.update(f"--no-{f[2:]}" for f in list(flags) if f.startswith("--") and not f.startswith("--no-"))
    return flags


def _is_argparser_call(expr: ast.AST) -> bool:
    return isinstance(expr, ast.Call) and (
        (isinstance(expr.func, ast.Attribute) and expr.func.attr == "ArgumentParser")
        or (isinstance(expr.func, ast.Name) and expr.func.id == "ArgumentParser")
    )


def _is_add_help_false(call: ast.Call) -> bool:
    return any(kw.arg == "add_help" and isinstance(kw.value, ast.Constant) and kw.value.value is False for kw in call.keywords)


def _resolve_loop_subcmds(stmt: ast.For) -> tuple[str | None, list[str]]:
    loop_var: str | None = None
    if isinstance(stmt.target, ast.Name):
        loop_var = stmt.target.id
    elif isinstance(stmt.target, ast.Tuple) and stmt.target.elts and isinstance(stmt.target.elts[0], ast.Name):
        loop_var = stmt.target.elts[0].id
    if not loop_var or not isinstance(stmt.iter, (ast.Tuple, ast.List)):
        return loop_var, []
    vals: list[str] = []
    for elt in stmt.iter.elts:
        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
            vals.append(elt.value)
        elif isinstance(elt, (ast.Tuple, ast.List)) and elt.elts:
            first = elt.elts[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                vals.append(first.value)
    return loop_var, vals


def _scan_helper_stmts(
    stmts: list[ast.stmt], param_idx: dict[str, int], group_to_idx: dict[str, int], found: dict[int, set[str]],
) -> None:
    for s in stmts:
        if isinstance(s, ast.Assign) and isinstance(s.value, ast.Call):
            c = s.value
            if isinstance(c.func, ast.Attribute) and c.func.attr in ("add_argument_group", "add_mutually_exclusive_group") and isinstance(c.func.value, ast.Name):
                owner_idx = group_to_idx.get(c.func.value.id, param_idx.get(c.func.value.id))
                if owner_idx is not None:
                    for t in s.targets:
                        if isinstance(t, ast.Name):
                            group_to_idx[t.id] = owner_idx
        elif isinstance(s, ast.Expr) and isinstance(s.value, ast.Call):
            c = s.value
            if isinstance(c.func, ast.Attribute) and c.func.attr == "add_argument" and isinstance(c.func.value, ast.Name):
                owner_idx = group_to_idx.get(c.func.value.id, param_idx.get(c.func.value.id))
                if owner_idx is not None and (flags := _extract_flag_literals(c)):
                    found.setdefault(owner_idx, set()).update(flags)
        elif isinstance(s, (ast.If, ast.For, ast.While)):
            _scan_helper_stmts(s.body, param_idx, group_to_idx, found)
            _scan_helper_stmts(s.orelse, param_idx, group_to_idx, found)
        elif isinstance(s, (ast.With, ast.AsyncWith)):
            _scan_helper_stmts(s.body, param_idx, group_to_idx, found)
        elif isinstance(s, ast.Try):
            _scan_helper_stmts(s.body, param_idx, group_to_idx, found)
            for h in s.handlers:
                _scan_helper_stmts(h.body, param_idx, group_to_idx, found)
            _scan_helper_stmts(s.orelse, param_idx, group_to_idx, found)
            _scan_helper_stmts(s.finalbody, param_idx, group_to_idx, found)


def _iter_function_defs(stmts: list[ast.stmt]) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    found: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
    stack: list[list[ast.stmt]] = [stmts]
    while stack:
        for stmt in stack.pop():
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.append(stmt)
                stack.append(stmt.body)
            elif isinstance(stmt, (ast.ClassDef, ast.With, ast.AsyncWith)):
                stack.append(stmt.body)
            elif isinstance(stmt, (ast.If, ast.For, ast.AsyncFor, ast.While)):
                stack.extend((stmt.body, stmt.orelse))
            elif isinstance(stmt, (ast.Try, ast.TryStar)):
                stack.append(stmt.body)
                stack.extend(handler.body for handler in stmt.handlers)
                stack.extend((stmt.orelse, stmt.finalbody))
            elif isinstance(stmt, ast.Match):
                stack.extend(case.body for case in stmt.cases)
    return found


def _collect_parser_helper_flags(
    tree: ast.Module | ast.stmt,
    funcs: list[ast.FunctionDef | ast.AsyncFunctionDef] | None = None,
) -> dict[str, dict[int, set[str]]]:
    helper_flags: dict[str, dict[int, set[str]]] = {}
    if funcs is None:
        funcs = _iter_function_defs(tree.body if isinstance(tree, ast.Module) else [tree])
    for node in funcs:
        pos_params = [a.arg for a in node.args.posonlyargs] + [a.arg for a in node.args.args]
        param_idx = {name: idx for idx, name in enumerate(pos_params)}
        group_to_idx: dict[str, int] = {}
        found: dict[int, set[str]] = {}
        _scan_helper_stmts(node.body, param_idx, group_to_idx, found)
        if found:
            helper_flags[node.name] = found
    return helper_flags


def _walk_cli_scope(
    stmts: list[ast.stmt],
    subcmd_flags: dict[str, set[str]],
    top_flags: set[str],
    helper_flags: dict[str, dict[int, set[str]]],
    imported_helpers: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] | None = None,
) -> None:
    parser_flags_by_var: dict[str, set[str]] = {}
    group_to_parser: dict[str, str] = {}
    parent_only_vars: set[str] = set()
    var_to_subcmds: dict[str, list[str]] = {}

    def _apply_flags_to_var(target: str, flags: set[str]) -> None:
        if not flags:
            return
        if target in var_to_subcmds:
            for cmd in var_to_subcmds[target]:
                subcmd_flags.setdefault(cmd, {"-h", "--help"}).update(flags)
        else:
            owner = group_to_parser.get(target, target)
            if owner in parser_flags_by_var:
                parser_flags_by_var[owner].update(flags)

    def _register_add_parser(call: ast.Call, loop_bindings: dict[str, list[str]]) -> list[str]:
        arg0 = call.args[0]
        cmds: list[str] = []
        if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            cmds = [arg0.value]
        elif isinstance(arg0, ast.Name) and arg0.id in loop_bindings:
            cmds = list(loop_bindings[arg0.id])
        inherited = set() if _is_add_help_false(call) else {"-h", "--help"}
        for kw in call.keywords:
            if kw.arg == "aliases" and isinstance(kw.value, (ast.List, ast.Tuple)):
                for a_elt in kw.value.elts:
                    if isinstance(a_elt, ast.Constant) and isinstance(a_elt.value, str):
                        cmds.append(a_elt.value)
            elif kw.arg == "parents" and isinstance(kw.value, (ast.List, ast.Tuple)):
                for p_elt in kw.value.elts:
                    if isinstance(p_elt, ast.Name):
                        parent_only_vars.add(p_elt.id)
                        if p_elt.id in parser_flags_by_var:
                            inherited |= parser_flags_by_var[p_elt.id]
        for cmd in cmds:
            subcmd_flags.setdefault(cmd, set()).update(inherited)
        return cmds

    def _walk_block(block: list[ast.stmt], loop_bindings: dict[str, list[str]]) -> None:
        for stmt in block:
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                call = stmt.value
                tgt_names = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
                if _is_argparser_call(call):
                    no_help = _is_add_help_false(call)
                    for name in tgt_names:
                        parser_flags_by_var.setdefault(name, set() if no_help else {"-h", "--help"})
                        for option in call.keywords:
                            if option.arg == "parents" and isinstance(option.value, (ast.List, ast.Tuple)):
                                for parent in option.value.elts:
                                    if isinstance(parent, ast.Name):
                                        parent_only_vars.add(parent.id)
                                        parser_flags_by_var[name].update(parser_flags_by_var.get(parent.id, ()))
                elif isinstance(call.func, ast.Attribute) and call.func.attr == "add_parser" and call.args:
                    cmds = _register_add_parser(call, loop_bindings)
                    for name in tgt_names:
                        var_to_subcmds[name] = cmds
                elif (
                    isinstance(call.func, ast.Attribute)
                    and call.func.attr in ("add_argument_group", "add_mutually_exclusive_group")
                    and isinstance(call.func.value, ast.Name)
                ):
                    src = call.func.value.id
                    if src in var_to_subcmds:
                        for name in tgt_names:
                            var_to_subcmds[name] = var_to_subcmds[src]
                    else:
                        owner = group_to_parser.get(src, src)
                        if owner in parser_flags_by_var:
                            for name in tgt_names:
                                group_to_parser[name] = owner
            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                call = stmt.value
                if isinstance(call.func, ast.Attribute):
                    if call.func.attr == "add_parser" and call.args:
                        _register_add_parser(call, loop_bindings)
                    elif call.func.attr == "add_argument":
                        flags = _extract_flag_literals(call)
                        if call.args and isinstance(call.args[0], ast.Name) and call.args[0].id in loop_bindings:
                            flags |= {v for v in loop_bindings[call.args[0].id] if v.startswith("-")}
                        if isinstance(call.func.value, ast.Name):
                            _apply_flags_to_var(call.func.value.id, flags)
                        elif (
                            isinstance(call.func.value, ast.Call)
                            and isinstance(call.func.value.func, ast.Attribute)
                            and call.func.value.func.attr == "add_parser"
                            and call.func.value.args
                        ):
                            cmds = _register_add_parser(call.func.value, loop_bindings)
                            for cmd in cmds:
                                subcmd_flags.setdefault(cmd, {"-h", "--help"}).update(flags)
                elif isinstance(call.func, ast.Name) and call.func.id in helper_flags:
                    param_map = helper_flags[call.func.id]
                    for idx, arg in enumerate(call.args):
                        if idx in param_map and isinstance(arg, ast.Name):
                            _apply_flags_to_var(arg.id, param_map[idx])
                elif isinstance(call.func, ast.Name) and imported_helpers and call.func.id in imported_helpers:
                    _walk_block(imported_helpers[call.func.id].body, {})
            elif isinstance(stmt, ast.For):
                loop_var, vals = _resolve_loop_subcmds(stmt)
                next_bindings = dict(loop_bindings)
                if loop_var and vals:
                    next_bindings[loop_var] = vals
                _walk_block(stmt.body, next_bindings)
                _walk_block(stmt.orelse, loop_bindings)
            elif isinstance(stmt, (ast.If, ast.While)):
                _walk_block(stmt.body, loop_bindings)
                _walk_block(stmt.orelse, loop_bindings)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                _walk_block(stmt.body, loop_bindings)
            elif isinstance(stmt, ast.Try):
                _walk_block(stmt.body, loop_bindings)
                for handler in stmt.handlers:
                    _walk_block(handler.body, loop_bindings)
                _walk_block(stmt.orelse, loop_bindings)
                _walk_block(stmt.finalbody, loop_bindings)

    _walk_block(stmts, {})
    for p_var, p_flags in parser_flags_by_var.items():
        if p_var not in parent_only_vars:
            top_flags.update(p_flags)


def _iter_import_froms(stmts: list[ast.stmt]) -> list[ast.ImportFrom]:
    imports = []
    pending: deque[ast.AST] = deque(stmts)
    while pending:
        node = pending.popleft()
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node)
        for field in ("body", "handlers", "orelse", "finalbody", "cases"):
            if children := getattr(node, field, None):
                pending.extend(children)
    return imports


def _collect_imported_helpers(
    tree: ast.Module,
    module_funcs: dict[str, dict[str, ast.FunctionDef | ast.AsyncFunctionDef]],
    imports: tuple[ast.ImportFrom, ...] | list[ast.ImportFrom] | None = None,
) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    imported: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for node in imports if imports is not None else _iter_import_froms(tree.body):
        if node.module and (fn_map := module_funcs.get(node.module.rsplit(".", 1)[-1])):
            for alias in node.names:
                if alias.name in fn_map:
                    imported[alias.asname or alias.name] = fn_map[alias.name]
    return imported


_CliEntry = tuple[str, tuple[tuple[str, frozenset[str]], ...], frozenset[str]]


def _discover_script_cli_specs(scripts_dir: Path) -> dict[str, tuple[dict[str, set[str]], set[str]]]:
    sources = []
    for path in sorted(scripts_dir.glob("*.py")):
        if path.name.startswith("test_") or path.name == "__init__.py":
            continue
        try:
            sources.append((path.name, path.read_bytes()))
        except OSError:
            continue
    return {
        name: ({cmd: set(flags) for cmd, flags in commands}, set(top))
        for name, commands, top in _cached_cli_specs(tuple(sources))
    }


@lru_cache(maxsize=2)
def _cached_cli_specs(sources: tuple[tuple[str, bytes], ...]) -> tuple[_CliEntry, ...]:
    remaining = {Path(name).stem: source for name, source in sources}
    queue = [
        stem for stem, source in remaining.items()
        if b"ArgumentParser" in source or b"add_parser" in source or b"add_argument" in source
    ]
    builders = [stem.encode() for stem in queue]
    queue.extend(
        stem for stem, source in remaining.items()
        if stem not in queue and b"from" in source and any(builder in source for builder in builders)
    )
    parsed: dict[str, tuple[ast.Module, list[ast.FunctionDef | ast.AsyncFunctionDef], list[ast.ImportFrom]]] = {}
    module_funcs: dict[str, dict[str, ast.FunctionDef | ast.AsyncFunctionDef]] = {}
    for stem in queue:
        if (source := remaining.pop(stem, None)) is None:
            continue
        try:
            tree = ast.parse(source.decode("utf-8"))
        except SyntaxError:
            continue
        funcs = _iter_function_defs(tree.body)
        imports = _iter_import_froms(tree.body)
        parsed[stem] = (tree, funcs, imports)
        module_funcs[stem] = {fn.name: fn for fn in funcs}
        queue.extend(node.module.rsplit(".", 1)[-1] for node in imports if node.module)

    specs: list[_CliEntry] = []
    for name, source in sources:
        if (item := parsed.get(Path(name).stem)) is None:
            continue
        tree, funcs, imports = item
        subcmd_flags: dict[str, set[str]] = {}
        top_flags: set[str] = set()
        helper_flags = _collect_parser_helper_flags(tree, funcs=funcs) if b"add_argument" in source else {}
        imported_helpers = _collect_imported_helpers(tree, module_funcs, imports)
        _walk_cli_scope(tree.body, subcmd_flags, top_flags, helper_flags, imported_helpers)
        for node in funcs:
            _walk_cli_scope(node.body, subcmd_flags, top_flags, helper_flags, imported_helpers)
        if subcmd_flags or top_flags - {"-h", "--help"}:
            commands = tuple((cmd, frozenset(flags)) for cmd, flags in subcmd_flags.items())
            specs.append((name, commands, frozenset(top_flags)))
    return tuple(specs)


def _extract_cargo_package_version(cargo_txt: str) -> str | None:
    in_pkg_section = False
    for raw_line in cargo_txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            sec = line[1:-1].strip()
            in_pkg_section = sec in ("package", "workspace.package")
            continue
        if in_pkg_section:
            m = re.match(r'^version\s*=\s*"([^"]+)"\s*$', line)
            if m:
                return m.group(1)
    return None
