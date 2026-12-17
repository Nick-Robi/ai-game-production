import ast
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import NamedTuple

DIRECTORIES = ("linters/rules" if Path(__file__).parent.name == "linters" else "tools/rehab/rules", ".rehab/rules")
FIELDS = {"id", "kind", "match", "suffixes", "roots", "message", "good", "bad"}
CODE = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".html", ".css",
    ".scss", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".cs", ".java", ".kt", ".swift", ".rs", ".go", ".rb", ".php",
    ".lua", ".gd", ".dart", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd", ".sql", ".r", ".scala", ".m", ".mm",
    ".hlsl", ".glsl", ".shader", ".yml", ".yaml",
}


def _git(*args):
    data = subprocess.check_output(
        ["git", "--no-optional-locks", *args],
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
    )
    return {os.fsdecode(item) for item in data.split(b"\0") if item}


def _relative(name):
    if (
        not name or "\\" in name or ":" in name or "\0" in name
        or any(part in {"", ".", "..", ".git"} for part in name.split("/"))
    ):
        raise ValueError(f"Invalid repository path {name!r}")
    return Path(name)


def _checked(path):
    for part in (*reversed(path.parents), path):
        if part.is_symlink() or part.is_junction():
            raise ValueError(f"Refusing linked input {path!s}")
    return path


def _pairs(items):
    result = dict(items)
    if len(items) != len(result):
        raise ValueError("Duplicate rule field")
    return result


def _parse(source, mode="exec"):
    try:
        return ast.parse(source, mode=mode)
    except (SyntaxError, RecursionError, UnicodeError, LookupError) as exc:
        raise ValueError("Cannot parse Python rule input") from exc


class Rule(NamedTuple):
    id: str
    kind: str
    pattern: str
    roots: tuple[str, ...]
    suffixes: tuple[str, ...]
    message: str

    def applies(self, name):
        return PurePosixPath(name).suffix.lower() in self.suffixes and any(
            root == "." or name.startswith(root + "/") for root in self.roots
        )

    def count(self, source):
        if self.kind == "literal":
            return source.decode("utf-8-sig").count(self.pattern)
        return sum(isinstance(node, ast.Call) and ast.dump(node) == self.pattern for node in ast.walk(_parse(source)))

    def detects(self, source):
        return self.count(source) > 0


def _rule(path, raw=None):
    data = json.loads(path.read_bytes() if raw is None else raw, object_pairs_hook=_pairs)
    if not isinstance(data, dict) or data.keys() != FIELDS:
        raise ValueError("Invalid rule fields")
    for key in FIELDS - {"roots", "suffixes"}:
        if not isinstance(data[key], str) or not data[key].strip():
            raise ValueError(f"Missing or invalid {key}")
    for key in ("roots", "suffixes"):
        items = data[key]
        if (
            not isinstance(items, list) or not items
            or not all(isinstance(item, str) and item.strip() for item in items)
            or len(items) != len(set(items))
        ):
            raise ValueError(f"Invalid {key}")
    if data["id"] != path.stem or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", path.stem):
        raise ValueError("Expected a rule ID matching its filename")
    for root in data["roots"]:
        if root != ".":
            if any(char in root for char in "*?[]"):
                raise ValueError("Expected a directory, not a glob")
            _checked(_relative(root))
    kind = data["kind"]
    pattern = data["match"]
    if kind == "python-call":
        expression = _parse(pattern.strip(), "eval")
        if not isinstance(expression, ast.Expression) or not isinstance(expression.body, ast.Call):
            raise ValueError("Expected a Python call")
        if not set(data["suffixes"]) <= {".py", ".pyi"}:
            raise ValueError("Expected a Python call and Python suffixes")
        pattern = ast.dump(expression.body)
    elif kind != "literal" or not set(data["suffixes"]) <= CODE:
        raise ValueError("Invalid rule kind or non-code suffix")
    rule = Rule(path.stem, kind, pattern, tuple(data["roots"]), tuple(data["suffixes"]), data["message"])
    if rule.detects(data["good"].encode()) or not rule.detects(data["bad"].encode()):
        raise ValueError("Rule must reject bad and accept good")
    return rule


def _load():
    rules = {}
    definitions = set()
    files = set()
    for directory in DIRECTORIES:
        folder = _checked(Path(directory))
        if not folder.exists():
            continue
        if not folder.is_dir():
            raise ValueError(f"Expected rule directory {directory}")
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() != ".json":
                continue
            if not _checked(path).is_file() or path.suffix != ".json":
                raise ValueError(f"Expected regular rule file {path}")
            try:
                rule = _rule(path)
            except (ValueError, RecursionError) as exc:
                raise ValueError(f"{path}: {exc}") from exc
            definition = (rule.kind, rule.pattern)
            if rule.id in rules or definition in definitions:
                raise ValueError(f"Duplicate rule ID or logic in {path}")
            definitions.add(definition)
            rules[rule.id] = rule
            files.add(path.as_posix())
    return rules, files


def matches(rule_id, path, source_bytes) -> bool:
    """Check a proof snippet against a scoped rule in the current repository."""
    rules, _ = _load()
    rule = rules.get(rule_id)
    if rule is None:
        raise ValueError("Unknown rule")
    name = _checked(_relative(os.fspath(path))).as_posix()
    return rule.applies(name) and rule.detects(source_bytes)


def base_count(rule_id, name, base):
    rules, _ = _load()
    rule = rules[rule_id]
    if not rule.applies(name):
        return 0
    source = subprocess.check_output(
        ["git", "--no-optional-locks", "cat-file", "blob", f"{base}:{name}"],
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
    )
    return rule.count(source)


def _sources():
    entries = _git("ls-files", "--stage", "-z")
    tracked = set()
    for entry in entries:
        metadata, name = entry.split("\t", 1)
        if not metadata.startswith("160000 "):
            tracked.add(name)
    return tracked | _git("ls-files", "--others", "--exclude-standard", "-z")


def enforce(base, paths, full=False) -> set[str]:
    """Validate rules and scan changes, expanding to all sources on installation or audit."""
    rules, files = _load()
    previous = set()
    if base is not None:
        previous = {
            name for name in _git("ls-tree", "-rz", "--name-only", "--end-of-options", base, "--", *DIRECTORIES)
            if PurePosixPath(name).parent.as_posix() in DIRECTORIES and name.endswith(".json")
        }
    if previous - files:
        raise ValueError(f"Defect rule removed: {sorted(previous - files)}")
    if not rules:
        return set()
    changed = {os.fspath(path) for path in paths}
    for name in sorted(previous & changed):
        raw = subprocess.check_output(
            ["git", "--no-optional-locks", "cat-file", "blob", f"{base}:{name}"],
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
        )
        old = _rule(Path(name), raw)
        new = rules[old.id]
        if old.pattern != new.pattern or old.kind != new.kind or not set(old.suffixes) <= set(new.suffixes):
            raise ValueError(f"Do not replace or narrow existing prevention: {name}")
        for root in old.roots:
            if not any(r == "." or root == r or root.startswith(r + "/") for r in new.roots):
                raise ValueError(f"Rule scope narrowed: {name}")
    scan = _sources() if full or files != previous or files & changed else changed
    findings = []
    total = 0
    for name in sorted(scan):
        active = [rule for rule in rules.values() if rule.applies(name)]
        if not active:
            continue
        path = _checked(_relative(name))
        if not path.exists():
            continue
        if not path.is_file():
            raise ValueError(f"Expected regular source file {name}")
        source = path.read_bytes()
        for rule in active:
            try:
                count = rule.count(source)
            except (ValueError, RecursionError) as exc:
                raise ValueError(f"{name}: cannot check {rule.id}") from exc
            if count:
                total += count
                findings.append(f"{name!r}: {rule.id} ({count}): {rule.message}")
    if findings:
        raise ValueError(f"{total} occurrence(s) across {len(findings)} file/rule pairs\n" + "\n".join(findings))
    return set(rules)
