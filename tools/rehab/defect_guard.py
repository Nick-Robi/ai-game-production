"""Check append-only defect evidence against a Git diff and the active prevention rules."""

import functools
import hashlib
import itertools
import json
import os
import re
import runpy
import stat
import subprocess
from pathlib import Path

_FS_PATH = Path
DIRECTORY = ".rehab/defects/"
RECORD = {"root_cause", "prevention", "scope", "found", "fixed", "paths", "exceptions", "proof"}
RULE = {"rule", "path", "bad", "good"}
NATIVE = {"test", "command", "failure", "success", "mutation", "sha256"}
GITHUB = "noreply@github.com"
FIX = re.compile(r"^\s*(?:\[(?:fix|bugfix|hotfix|revert)\]|(?:fix(?:es|ed)?|bugfix|hotfix|revert)(?=[\s(:!]|$))", re.I)


def _git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "--literal-pathspecs", *args],
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""), stderr=subprocess.DEVNULL,
    )


def _is_fix(base):
    event = os.getenv("GITHUB_EVENT_PATH")
    if event and os.getenv("GITHUB_EVENT_NAME", "pull_request").startswith("pull_request"):
        payload = json.loads(Path(event).read_bytes())
        pr = payload.get("pull_request") if isinstance(payload, dict) else None
        title = pr.get("title") if isinstance(pr, dict) else None
        if not isinstance(title, str):
            raise ValueError("Missing pull request title")
        if FIX.match(title):
            return True
    if base is None:
        return bool(FIX.match(_git("show", "-s", "--format=%s", "HEAD").decode(errors="replace")))
    subjects = _git("log", "--no-merges", "--format=%s", "-z", f"{base}..HEAD" if base else "HEAD", "--")
    return any(FIX.match(subject.decode(errors="replace")) for subject in subjects.split(b"\0"))


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def _relative(name):
    if not isinstance(name, str) or re.search(r"[\\:\x00-\x1f]", name):
        raise ValueError("Expected a relative repository path")
    if any(part in {"", ".", "..", ".git"} or part.endswith((" ", ".")) for part in name.lower().split("/")):
        raise ValueError("Unsafe evidence path")
    path = Path(name)
    if any(p.is_symlink() or p.is_junction() for p in (*reversed(path.parents), path)):
        raise ValueError("Linked evidence path")
    return path


def _regular(name, commit):
    return _git("ls-tree", commit, "--", name).startswith((b"100644 ", b"100755 "))


def _read(name, limit=8 * 1024 * 1024, commit=None):
    path = _relative(name)
    source = (_git("cat-file", "blob", f"{commit}:{name}") if _regular(name, commit) else None) if commit else (path.read_bytes() if path.is_file() and path.stat().st_size <= limit else None)
    if source is None or len(source) > limit:
        raise ValueError("Missing, nonregular or oversized evidence file")
    return source.replace(b"\r\n", b"\n")


def _text(value, minimum=8):
    if not isinstance(value, str) or len(value.strip()) < minimum or "\0" in value:
        raise ValueError("Expected substantive evidence")
    if len({c for c in value.casefold() if c.isalnum()}) < 3:
        raise ValueError("Placeholder evidence")
    return value


def _native(proof, commit):
    name = proof["test"]
    listing = ["ls-tree", "--name-only", commit] if commit else ["ls-files", "--cached", "--others", "--exclude-standard"]
    if os.fsencode(name) not in _git(*listing, "-z", "--", name).split(b"\0"):
        raise ValueError("Expected a repository test file")
    source = _read(name, commit=commit)
    if not source.strip() or hashlib.sha256(source).hexdigest() != proof["sha256"]:
        raise ValueError("Empty test or stale test digest")
    if not re.search(r"test|spec|check|contract|fuzz|benchmark|smoke|validat|propert", name, re.I) and not re.search(
        rb"#\[test\]|@Test\b|\[Test\b|\b(?:test|it|describe)\s*\(", source
    ):
        raise ValueError("Expected a test module or inline native test")


def _snippet(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value or len(value.encode()) > 4096:
        raise ValueError("Expected a small source snippet")
    return value.encode().replace(b"\r\n", b"\n")


def _rule(proof, paths, base, active, matches, found, count, commit):
    rule, name = proof["rule"], proof["path"]
    if rule not in active or name not in paths:
        raise ValueError("Expected an active rule and a changed path")
    bad, good = _snippet(proof["bad"]), _snippet(proof["good"])
    if not matches(rule, name, bad) or matches(rule, name, good):
        raise ValueError("Rule must flag bad and accept good")
    current = _read(name, commit=commit)
    if good not in current or matches(rule, name, current):
        raise ValueError("Working source must contain the correction and pass the rule")
    if "transient" not in proof:
        if not base or not _regular(name, base):
            raise ValueError("Missing base source for committed defect")
        original = _git("cat-file", "blob", f"{base}:{name}").replace(b"\r\n", b"\n")
        if bad not in original or not matches(rule, name, original):
            raise ValueError("Base source must demonstrate the defect")
        observed = sum(count(rule, path, base) for path in paths if _regular(path, base))
        if observed != found:
            raise ValueError(f"Expected {observed} occurrences in listed base files, got {found}")


def _schema(data):
    if not isinstance(data, dict) or data.keys() != RECORD:
        raise ValueError("Invalid defect record fields")
    cause, _, _ = (_text(data[k]) for k in ("root_cause", "prevention", "scope"))
    if any(type(data[k]) is not int or data[k] <= 0 for k in ("found", "fixed")):
        raise ValueError("Expected positive integer counts")
    if data["found"] != data["fixed"] or data["exceptions"] != []:
        raise ValueError("Incomplete coverage or unreviewed exceptions")
    paths = data["paths"]
    if not isinstance(paths, list) or not paths:
        raise ValueError("Expected changed paths")
    for name in paths:
        if _relative(name) and name.startswith(DIRECTORY):
            raise ValueError("Evidence must reference changed files outside the defect records")
    if len(paths) != len(set(paths)):
        raise ValueError("Duplicate changed path")
    proof = data["proof"]
    if isinstance(proof, dict) and proof.keys() == NATIVE:
        for field in ("failure", "success", "mutation", "command"):
            _text(proof[field], 3 if field == "command" else 8)
        if proof["failure"].strip() == proof["success"].strip():
            raise ValueError("Failure and success evidence must differ")
        if _relative(test := proof["test"]) and test.startswith(DIRECTORY):
            raise ValueError("Expected a repository test file")
        if Path(test).suffix.lower() in {".md", ".json", ".txt", ".log", ".yml", ".yaml"}:
            raise ValueError("Native proof must reference executable test source")
        if not isinstance(proof["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", proof["sha256"]):
            raise ValueError("Empty test or stale test digest")
    elif isinstance(proof, dict) and proof.keys() in (RULE, RULE | {"transient"}):
        rule, target = proof["rule"], proof["path"]
        if not isinstance(rule, str) or not rule.strip() or "\0" in rule or target not in paths:
            raise ValueError("Expected an active rule and a changed path")
        if _snippet(proof["bad"]) == _snippet(proof["good"]):
            raise ValueError("Rule must flag bad and accept good")
        if "transient" in proof and proof["transient"] is not True:
            raise ValueError("Only transient: true is supported")
    else:
        raise ValueError("Invalid proof fields")
    return " ".join(cause.casefold().split())


def _validate(data, changed, base, active, rules, commit=None):
    cause = _schema(data)
    if any(name not in changed for name in data["paths"]):
        raise ValueError("Evidence must reference changed files outside the defect records")
    if (proof := data["proof"]).keys() == NATIVE:
        _native(proof, commit)
    else:
        _rule(proof, data["paths"], base, active, rules["matches"], data["found"], rules["base_count"], commit)
    return cause


@functools.cache
def _commit(ref):
    if not ref:
        return None
    out = _git("rev-parse", "--revs-only", "--end-of-options", f"{ref}^{{commit}}").decode().splitlines()
    return out[0] if len(out) == 1 and out[0] else None


@functools.cache
def _merge_base(left, right):
    a, b = _commit(left), _commit(right)
    if not (a and b):
        return None
    if a > b:
        return _merge_base(b, a)
    try:
        out = _git("merge-base", a, b).decode().splitlines()
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:
            raise
        return None
    return out[0] if len(out) == 1 and out[0] else None


def _is_ancestor(commit, target):
    return bool((sha := _commit(commit)) and _merge_base(sha, target) == sha)


def _is_github_merge(base, committer, first, others):
    return bool(first and committer == GITHUB and len(others) == 1 and not _is_ancestor(others[0], base))


def _is_github_pr(base, committer, first, others, subject):
    return _is_github_merge(base, committer, first, others) or bool(first and committer == GITHUB and not others and re.search(r"\(#\d+\)$", subject))


@functools.cache
def _merge_head(base):
    if not base or _commit("HEAD") != _commit(base):
        return None
    raw_path = _git("rev-parse", "--path-format=absolute", "--git-path", "MERGE_HEAD").decode().strip()
    if not raw_path:
        return None
    try:
        path = _FS_PATH(raw_path)
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0) or not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
            return None
        lines = [line.strip() for line in path.read_bytes().decode("ascii").splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError):
        return None
    if len(lines) != 1 or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", lines[0]):
        return None
    sha = lines[0]
    return sha if _commit(sha) == sha and _git("rev-parse", "--symbolic-full-name", "MERGE_HEAD").decode().strip() == "MERGE_HEAD" else None


@functools.cache
def _commit_meta(commit):
    committer, parents = _git("show", "-s", "--format=%ce%x00%P", commit).decode(errors="replace").rstrip("\n").split("\0", 1)
    parts = parents.split()
    return committer, (parts[0] if parts else None), parts[1:]


@functools.cache
def _defect_tree(commit):
    out = _git("ls-tree", "-z", commit, "--", DIRECTORY)
    return {os.fsdecode(path): meta for row in out.split(b"\0") if row for meta, path in [row.split(b"\t", 1)]}


@functools.cache
def _merged_tips(base):
    if not base:
        return ()
    tips, seen, queue = [], set(), ["HEAD"]
    if (merge_head := _merge_head(base)) and not _is_ancestor(merge_head, base):
        seen.add(merge_head)
        if _is_github_merge(base, *_commit_meta(merge_head)):
            tips.append(merge_head)
    while queue:
        log = _git("log", "--first-parent", "--merges", "--format=%ce%x00%P", f"{base}..{queue.pop(0)}", "--")
        for line in log.decode(errors="replace").splitlines():
            committer, parents = line.split("\0", 1)
            parts = parents.split()
            if len(parts) != 2:
                continue
            first, parent = parts
            if parent in seen or _is_ancestor(parent, base):
                continue
            seen.add(parent)
            if _is_github_merge(base, *_commit_meta(parent)):
                tips.append(parent)
            elif _is_github_merge(base, committer, first, [parent]):
                queue.append(parent)
    return tuple(tips)


@functools.cache
def _added(base, tip):
    log = _git("log", "--first-parent", "--sparse", "--diff-merges=first-parent", "--no-renames",
               "--diff-filter=A", "--name-only", "--format=%x00%H%x00%ce%x00%P%x00%s%x00", f"{base}..{tip}", "--", DIRECTORY)
    added = {}
    for *commit, names in itertools.batched(log.decode(errors="replace").split("\0")[1:], 5):
        for name in names.split("\n"):
            if name:
                added.setdefault(name, commit)
    return added


def _pull_requests(name, base, tip=None):
    merged, current = [], tip if tip is not None else ("HEAD" if base else None)
    if tip is None and current == "HEAD" and name not in _added(base, current):
        current = _merge_head(base)
    while current and name in _added(base, current):
        commit, committer, parents, subject = _added(base, current)[name]
        parts = parents.split()
        first, others = (parts[0], parts[1:]) if parts else (None, [])
        if _is_github_pr(base, committer, first, others, subject):
            merged.append((first, commit))
        current = others[0] if len(others) == 1 else None
    return merged


@functools.cache
def _changed(base, commit):
    names = _git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-only", "-z", base, commit, "--")
    return {os.fsdecode(name) for name in names.split(b"\0") if name}


_CACHES = (_commit, _merge_base, _merge_head, _commit_meta, _defect_tree, _merged_tips, _added, _changed)


def _clear_caches():
    for cached in _CACHES:
        cached.cache_clear()


def _from_prs(name, raw, data, merged, active, rules):
    for first, commit in merged:
        try:
            if _read(name, 65536, commit=commit) == raw:
                return _validate(data, _changed(first, commit), first, active, rules, commit)
        except (ValueError, subprocess.CalledProcessError):
            continue
    return None


def _reconcile(name, base, active, rules):
    tips = _merged_tips(base)
    if not tips or not _relative(name).is_file():
        raise ValueError(f"{name} is append-only")
    raw, data = _read(name, 65536), None
    for other in tips:
        try:
            if name not in _defect_tree(other) or _read(name, 65536, commit=other) != raw:
                continue
        except (ValueError, subprocess.CalledProcessError):
            continue
        mb = _merge_base(base, other)
        if not mb or mb == other:
            continue
        if data is None:
            data = json.loads(raw, object_pairs_hook=_unique)
        if (entry := _defect_tree(mb).get(name)) is not None:
            if entry.startswith((b"100644 ", b"100755 ")) and name not in _changed(mb, other):
                return (_schema(data), (mb, name)), False
            continue
        merged = _pull_requests(name, mb, tip=other)
        if (cause := _from_prs(name, raw, data, merged, active, rules)) is not None:
            return (cause, merged[-1]), True
    raise ValueError(f"{name} is append-only")


def _evidence(name, paths, base, active, rules):
    raw = _read(name, 65536)
    data = json.loads(raw, object_pairs_hook=_unique)
    merged = _pull_requests(name, base)
    try:
        cause = _validate(data, paths, base, active, rules)
    except ValueError:
        if (cause := _from_prs(name, raw, data, merged, active, rules)) is None:
            raise
    return cause, *merged[-1:]


def check(base, paths, explicit=False, full=False):
    _clear_caches()
    try:
        if base and base.startswith("-"):
            raise ValueError("Invalid base revision")
        records = {name for name in paths if name.startswith(DIRECTORY) or name == DIRECTORY.rstrip("/")}
        fix = explicit or _is_fix(base)
        rules = runpy.run_path(str(Path(__file__).with_name("defect_rules.py")))
        active = rules["enforce"](base, paths, full=bool(full or fix or records))
        causes, evidenced = set(), False
        base_records = _defect_tree(base) if base and records else {}
        for name in sorted(records):
            if not re.fullmatch(r"\.rehab/defects/[a-z0-9]+(?:-[a-z0-9]+)*\.json", name):
                raise ValueError("Expected .rehab/defects/<slug>.json")
            try:
                if name in base_records:
                    cause, proved = _reconcile(name, base, active, rules)
                    evidenced = evidenced or proved
                else:
                    cause, evidenced = _evidence(name, paths, base, active, rules), True
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}" if not str(exc).startswith(f"{name} ") else str(exc)) from exc
            if cause in causes:
                raise ValueError("Use one record per root cause")
            causes.add(cause)
        if fix and not evidenced:
            raise ValueError("Fix requires a new .rehab/defects/<slug>.json record")
    except (OSError, subprocess.CalledProcessError, RecursionError) as exc:
        raise ValueError("Cannot read defect evidence, rules or Git history") from exc
    finally:
        _clear_caches()
