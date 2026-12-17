"""Check append-only defect evidence against a Git diff and the active prevention rules."""

import hashlib
import json
import os
import re
import runpy
import subprocess
from pathlib import Path

DIRECTORY = ".rehab/defects/"
RECORD = {"root_cause", "prevention", "scope", "found", "fixed", "paths", "exceptions", "proof"}
RULE = {"rule", "path", "bad", "good"}
NATIVE = {"test", "command", "failure", "success", "mutation", "sha256"}
FIX = re.compile(r"^\s*(?:\[(?:fix|bugfix|hotfix|revert)\]|(?:fix(?:es|ed)?|bugfix|hotfix|revert)(?=[\s(:!]|$))", re.I)


def _git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "--literal-pathspecs", *args],
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
        stderr=subprocess.DEVNULL,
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
    revisions = f"{base}..HEAD" if base else "HEAD"
    if base is None:
        return bool(FIX.match(_git("show", "-s", "--format=%s", "HEAD").decode(errors="replace")))
    subjects = _git("log", "--no-merges", "--format=%s", "-z", revisions, "--")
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


def _read(name, limit=8 * 1024 * 1024):
    path = _relative(name)
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError("Missing, nonregular or oversized evidence file")
    return path.read_bytes().replace(b"\r\n", b"\n")


def _text(value, minimum=8):
    if not isinstance(value, str) or len(value.strip()) < minimum or "\0" in value:
        raise ValueError("Expected substantive evidence")
    if len({c for c in value.casefold() if c.isalnum()}) < 3:
        raise ValueError("Placeholder evidence")
    return value


def _native(proof):
    for field in ("failure", "success", "mutation", "command"):
        _text(proof[field], 3 if field == "command" else 8)
    if proof["failure"].strip() == proof["success"].strip():
        raise ValueError("Failure and success evidence must differ")
    name = proof["test"]
    _relative(name)
    listed = _git("ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", name)
    if os.fsencode(name) not in listed.split(b"\0") or name.startswith(DIRECTORY):
        raise ValueError("Expected a repository test file")
    source = _read(name)
    if not source.strip() or hashlib.sha256(source).hexdigest() != proof["sha256"]:
        raise ValueError("Empty test or stale test digest")
    if Path(name).suffix.lower() in {".md", ".json", ".txt", ".log", ".yml", ".yaml"}:
        raise ValueError("Native proof must reference executable test source")
    if not re.search(r"test|spec|check|contract|fuzz|benchmark|smoke|validat|propert", name, re.I) and not re.search(
        rb"#\[test\]|@Test\b|\[Test\b|\b(?:test|it|describe)\s*\(", source
    ):
        raise ValueError("Expected a test module or inline native test")


def _snippet(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value or len(value.encode()) > 4096:
        raise ValueError("Expected a small source snippet")
    return value.encode().replace(b"\r\n", b"\n")


def _rule(proof, paths, base, active, matches, found, count):
    rule, name = proof["rule"], proof["path"]
    if not isinstance(rule, str) or rule not in active or name not in paths:
        raise ValueError("Expected an active rule and a changed path")
    bad, good = _snippet(proof["bad"]), _snippet(proof["good"])
    if not matches(rule, name, bad) or matches(rule, name, good):
        raise ValueError("Rule must flag bad and accept good")
    current = _read(name)
    if good not in current or matches(rule, name, current):
        raise ValueError("Working source must contain the correction and pass the rule")
    if "transient" in proof:
        if proof["transient"] is not True:
            raise ValueError("Only transient: true is supported")
    else:
        if not base or not _git("ls-tree", base, "--", name).startswith((b"100644 ", b"100755 ")):
            raise ValueError("Missing base source for committed defect")
        original = _git("cat-file", "blob", f"{base}:{name}").replace(b"\r\n", b"\n")
        if bad not in original or not matches(rule, name, original):
            raise ValueError("Base source must demonstrate the defect")
        observed = 0
        for path in paths:
            if _git("ls-tree", base, "--", path).startswith((b"100644 ", b"100755 ")):
                observed += count(rule, path, base)
        if observed != found:
            raise ValueError(f"Expected {observed} occurrences in listed base files, got {found}")


def _validate(data, changed, base, active, rules):
    if not isinstance(data, dict) or data.keys() != RECORD:
        raise ValueError("Invalid defect record fields")
    cause = _text(data["root_cause"])
    _text(data["prevention"])
    _text(data["scope"])
    if any(type(data[key]) is not int or data[key] <= 0 for key in ("found", "fixed")):
        raise ValueError("Expected positive integer counts")
    if data["found"] != data["fixed"] or data["exceptions"] != []:
        raise ValueError("Incomplete coverage or unreviewed exceptions")
    paths = data["paths"]
    if not isinstance(paths, list) or not paths:
        raise ValueError("Expected changed paths")
    for name in paths:
        _relative(name)
        if name not in changed or name.startswith(DIRECTORY):
            raise ValueError("Evidence must reference changed files outside the defect records")
    if len(paths) != len(set(paths)):
        raise ValueError("Duplicate changed path")
    proof = data["proof"]
    if isinstance(proof, dict) and proof.keys() == NATIVE:
        _native(proof)
    elif isinstance(proof, dict) and proof.keys() in (RULE, RULE | {"transient"}):
        _rule(proof, paths, base, active, rules["matches"], data["found"], rules["base_count"])
    else:
        raise ValueError("Invalid proof fields")
    return " ".join(cause.casefold().split())


def check(base, paths, explicit=False, full=False):
    """Validate changed records and enforce prevention rules, raising ValueError on failure."""
    try:
        if base and base.startswith("-"):
            raise ValueError("Invalid base revision")
        records = {name for name in paths if name.startswith(DIRECTORY) or name == DIRECTORY.rstrip("/")}
        fix = explicit or _is_fix(base)
        rules = runpy.run_path(str(Path(__file__).with_name("defect_rules.py")))
        active = rules["enforce"](base, paths, full=bool(full or fix or records))
        if fix and not records:
            raise ValueError("Fix requires a new .rehab/defects/<slug>.json record")
        causes = set()
        for name in sorted(records):
            if not re.fullmatch(r"\.rehab/defects/[a-z0-9]+(?:-[a-z0-9]+)*\.json", name):
                raise ValueError("Expected .rehab/defects/<slug>.json")
            if base and _git("ls-tree", base, "--", name):
                raise ValueError(f"{name} is append-only")
            try:
                data = json.loads(_read(name, 65536), object_pairs_hook=_unique)
                cause = _validate(data, paths, base, active, rules)
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from exc
            if cause in causes:
                raise ValueError("Use one record per root cause")
            causes.add(cause)
    except (OSError, subprocess.CalledProcessError, RecursionError) as exc:
        raise ValueError("Cannot read defect evidence, rules or Git history") from exc
