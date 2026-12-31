#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
from collections import Counter
from collections.abc import Iterator
from itertools import pairwise
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.rehab import _code_lexer

SCHEMA_VERSION = "1.0.0"
BOUNDS = {"max": "assertGreaterEqual", "min": "assertLessEqual"}


def _check_assert(stmt: ast.stmt) -> tuple[str, str, ast.expr] | None:
    match stmt:
        case ast.Expr(value=ast.Call(
            func=ast.Attribute(value=ast.Name(id="self"), attr=method),
            args=[ast.Name(id=actual), expected],
            keywords=[],
        )):
            return method, actual, expected
    return None


def _shadowed(tree: ast.Module, name: str) -> bool:
    for node in ast.walk(tree):
        match node:
            case ast.Name(id=key, ctx=ast.Store()) | ast.arg(arg=key) | ast.FunctionDef(name=key) | ast.ClassDef(name=key):
                if key == name:
                    return True
            case ast.alias(name=module, asname=alias) if (alias or module) == name:
                return True
    return False


def _clamped(tree: ast.Module, stmt: ast.stmt, check: tuple[str, str, ast.expr]) -> bool:
    match stmt:
        case ast.Assign(
            targets=[ast.Name(id=name)],
            value=ast.Call(func=ast.Name(id=op), args=[ast.Constant(value=bound), _], keywords=[]),
        ):
            method, actual, expected = check
            return (
                name == actual
                and BOUNDS.get(op) == method
                and type(bound) in (int, float)
                and isinstance(expected, ast.Constant)
                and expected.value == bound
                and not _shadowed(tree, op)
            )
    return False


def _counter_step(stmt: ast.stmt) -> tuple[str, str] | None:
    match stmt:
        case ast.Assign(targets=[ast.Name(id=name)], value=ast.Constant(value=0)):
            return "start", name
        case ast.AugAssign(target=ast.Name(id=name), op=ast.Add(), value=ast.Constant(value=1)):
            return "increment", name
    return None


def _blocks(tree: ast.AST) -> Iterator[list[ast.stmt]]:
    for node in ast.walk(tree):
        for key in ("body", "orelse", "finalbody"):
            block = getattr(node, key, None)
            if isinstance(block, list) and len(block) >= 2:
                yield block


def _paired_counts(body: list[ast.stmt]) -> bool:
    match _check_assert(body[-2]), _check_assert(body[-1]):
        case ("assertEqual", left, ast.Name(id=a)), ("assertEqual", right, ast.Name(id=b)) if a == b and left != right:
            names = left, right
        case _:
            return False
    starts = [
        i for i, (first, second) in enumerate(pairwise(body))
        if (_counter_step(first), _counter_step(second)) == (("start", left), ("start", right))
    ]
    if not starts:
        return False
    region = ast.Module(body=body[starts[-1]:], type_ignores=[])
    uses = Counter(n.id for n in ast.walk(region) if isinstance(n, ast.Name))
    return all(uses[name] == 3 for name in names) and any(
        (_counter_step(first), _counter_step(second)) == (("increment", left), ("increment", right))
        for block in _blocks(region)
        for first, second in pairwise(block)
    )


def scan_python_source(source: str) -> list[tuple[int, str]]:
    if "+=" not in source and not any(op in source and method in source for op, method in BOUNDS.items()):
        return []
    tree = ast.parse(source)
    findings: list[tuple[int, str]] = []
    for body in _blocks(tree):
        for i, (previous, stmt) in enumerate(pairwise(body)):
            check = _check_assert(stmt)
            if check is None:
                continue
            if _clamped(tree, previous, check):
                findings.append((stmt.lineno, "Check the observed value before applying a bound in the test"))
            if check[0] == "assertEqual" and isinstance(check[2], ast.Name) and _paired_counts(body[: i + 2]):
                findings.append((stmt.lineno, "Count independent observations or check the shared total once"))
    return findings


def _mask_cs(match: re.Match[str]) -> str:
    token = " " if match.lastgroup in ("lcmt", "bcmt") else "?"
    return token + "\n" * match[0].count("\n")


def scan_csharp_source(source: str) -> list[tuple[int, str]]:
    if "AreEqual" not in source or "Length" not in source:
        return []
    code = _code_lexer._LEX_TABLE["cs"].sub(_mask_cs, source)
    sizes: set[str] = set()
    arrays: dict[str, list[str]] = {}
    findings: list[tuple[int, str]] = []
    for statement in re.finditer(r"([^{};]*)([{};]|$)", code):
        tokens = re.findall(r"\w+|\S", statement[1])
        if statement[2] != ";":
            sizes.clear()
            arrays.clear()
            continue
        match tokens:
            case ["int", name, "=", *_]:
                sizes.add(name)
                arrays.clear()
            case ["var", name, "=", "new", _, "[", *size, "]"] | [_, "[", "]", name, "=", "new", _, "[", *size, "]"]:
                if (
                    len(size) % 2 == 1
                    and all(t == "*" for t in size[1::2])
                    and all(t.isdecimal() or t in sizes for t in size[::2])
                ):
                    arrays[name] = size
                else:
                    arrays.clear()
            case ["Assert", ".", "AreEqual", "(", a, ".", "Length", ",", b, ".", "Length", *extra, ")"]:
                if extra not in ([], [",", "?"]):
                    arrays.clear()
                    sizes.clear()
                elif a in arrays and arrays[a] == arrays.get(b):
                    line = code.count("\n", 0, statement.start() + statement[1].index("Assert")) + 1
                    findings.append((line, "Compare output data or independent dimensions instead of equal allocation lengths"))
            case [_, ".", *_, ")"] if not {"ref", "out", "=", "+", "-"} & set(tokens):
                sizes.clear()
            case _:
                arrays.clear()
                sizes.clear()
    return findings


def _is_test_path(path: Path) -> bool:
    if path.suffix == ".py":
        return path.name.startswith("test_") or path.stem.endswith(("_test", "_tests"))
    if path.suffix == ".cs":
        return "Tests" in path.parts or path.stem.endswith("Tests")
    return False


def discover_test_files(root: Path, explicit_paths: list[Path] | None = None) -> list[Path]:
    base = root.resolve()
    if explicit_paths:
        collected: list[Path] = []
        for raw in explicit_paths:
            p = raw if raw.is_absolute() else (base / raw)
            if p.is_file() and p.suffix in {".py", ".cs"}:
                collected.append(p.resolve())
            elif p.is_dir():
                for child in sorted(p.rglob("*")):
                    if child.is_file() and _is_test_path(child):
                        collected.append(child.resolve())
        return sorted(set(collected))
    if (base / ".git").exists():
        proc = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.py", "*.cs"],
            cwd=base, capture_output=True, check=False, timeout=60,
        )
        if proc.returncode == 0:
            found = []
            for rel in filter(None, proc.stdout.decode("utf-8", errors="replace").split("\0")):
                if rel.startswith(("tools/3d-pipeline/", "tools/gamedev-ecosystem/", ".archive/")):
                    continue
                cand = base / rel
                if cand.is_file() and _is_test_path(cand):
                    found.append(cand.resolve())
            return sorted(set(found))
    return sorted(
        p.resolve() for p in base.rglob("*")
        if p.is_file() and ".git" not in p.parts and _is_test_path(p)
    )


def scan_repository(root: Path = REPO_ROOT, paths: list[Path] | None = None) -> dict[str, Any]:
    base = root.resolve()
    files = discover_test_files(base, paths)
    findings: list[dict[str, Any]] = []
    for fp in files:
        try:
            source = fp.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        hits = scan_python_source(source) if fp.suffix == ".py" else scan_csharp_source(source)
        try:
            label = fp.relative_to(base).as_posix()
        except ValueError:
            label = fp.as_posix()
        for line, reason in hits:
            findings.append({"file": label, "line": line, "reason": reason})
    return {
        "schema_version": SCHEMA_VERSION,
        "verdict": "PASS" if not findings else "FAIL",
        "files_scanned": len(files),
        "finding_count": len(findings),
        "findings": findings,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="check_test_independence.py",
        description="AST and lexer detector catching tautological unit test assertions in Python and C#.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    ps = sub.add_parser("scan", help="Scan Python and C# test suites for tautological assertions.")
    ps.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    ps.add_argument("--paths", type=Path, nargs="*", default=None)
    ps.add_argument("--format", choices=("json", "text"), default="json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    res = scan_repository(args.repo_root, args.paths)
    if args.format == "json":
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"[{res['verdict']}] scanned={res['files_scanned']} findings={res['finding_count']}")
        for f in res["findings"]:
            print(f"  {f['file']}:{f['line']} {f['reason']}", file=sys.stderr)
    return 0 if res["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
