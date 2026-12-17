import argparse
import json
import os
import re
import runpy
import subprocess
import sys
import tomllib
from pathlib import Path

BASELINE = ".rehab-baseline.json"
TEXT = {".py", ".json", ".toml", ".md", ".ts", ".js", ".mjs", ".cs", ".rs", ".yml", ".yaml"}


def git(*args):
    result = subprocess.run(
        ["git", "--no-optional-locks", *args],
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
        stdout=subprocess.PIPE, check=True,
    )
    return result.stdout


def names(*args):
    return {os.fsdecode(p) for p in git(*args).split(b"\0") if p}


def changed(base):
    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("Run from the repository root")
    if git("ls-files", "-u", "-z"):
        raise ValueError("Resolve index conflicts")
    if base == "0" * 40:
        if os.getenv("GITHUB_EVENT_NAME") != "push":
            raise ValueError("Zero base is only valid for an initial push")
        base = None
    else:
        base = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").decode().strip()
    untracked = names("ls-files", "--others", "--exclude-standard", "-z")
    if base is None:
        return base, names("ls-files", "-z") | untracked
    options = ["diff", "--no-ext-diff", "--no-textconv", "--no-renames"]
    try:
        git(*options, "--check", base, "--")
    except subprocess.CalledProcessError as exc:
        for line in exc.stdout.splitlines()[:40]:
            if re.match(rb"^.+:\d+: ", line) and not line.startswith(b"+"):
                print(os.fsdecode(line), file=sys.stderr)
        raise
    return base, names(*options, "--name-only", "-z", base, "--") | untracked


def invalid_number(value):
    raise ValueError("Non-finite JSON number")


def unique_pairs(items):
    values = dict(items)
    if len(values) != len(items):
        raise ValueError("Duplicate JSON key")
    return values


def baseline(data):
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Unsupported baseline")
    keys = data.get("fingerprints")
    caps = data.get("line_caps", {})
    if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
        raise ValueError("Invalid fingerprints")
    if not isinstance(caps, dict) or any(type(v) is not int or v < 0 for v in caps.values()):
        raise ValueError("Invalid line caps")
    return set(keys), caps


def check_ratchet(data, previous):
    keys, caps = baseline(data)
    if previous is not None:
        old, limits = baseline(previous)
        if not keys <= old or any(v > limits.get(k, -1) for k, v in caps.items()):
            raise ValueError("Baseline expanded")


def check_content(name, raw, previous=None):
    ext = Path(name).suffix.lower()
    if re.search(rb"^(?:<{7}|>{7}|\|{7})(?: |\r?$)", raw, re.MULTILINE):
        raise ValueError("Unresolved conflict marker")
    if name in {"AGENTS.md", "GEMINI.md"} and len(raw.splitlines()) > 120:
        raise ValueError("Root map exceeds 120 lines")
    if ext == ".py":
        compile(raw, name, "exec", dont_inherit=True)
    elif ext == ".json":
        data = json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid_number)
        if name == BASELINE:
            check_ratchet(data, previous)
    elif ext == ".toml":
        tomllib.loads(raw.decode("utf-8"))


def reject_links(path):
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError(f"Refusing linked input: {path}")


def check_file(name, base):
    path = Path(name)
    if path.suffix.lower() not in TEXT:
        return
    reject_links(path)
    if not path.exists():
        if name == BASELINE:
            raise ValueError("Baseline removed")
        return
    if not path.is_file():
        raise ValueError("Expected a regular file")
    previous = None
    if name == BASELINE and base and git("ls-tree", base, "--", name):
        previous = json.loads(git("show", f"{base}:{name}"))
    check_content(name, path.read_bytes(), previous)


def check_defects(base, paths, explicit, full):
    here = Path(__file__).absolute().parent
    guard = here / "defect_guard.py"
    reject_links(guard)
    reject_links(here / "defect_rules.py")
    if os.getenv("GITHUB_ACTIONS"):
        tests = (here.parent / "templates" if here.name == "linters" else here) / "test_defects.py"
        reject_links(tests)
        env = os.environ.copy()
        env.pop("GITHUB_ACTIONS", None)
        subprocess.run([sys.executable, "-IB", str(tests)], env=env, check=True)
    runpy.run_path(str(guard))["check"](base, paths, explicit=explicit, full=full)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="HEAD", help="Commit to compare against the working tree")
    parser.add_argument("--fix", action="store_true", help="Require new defect evidence for this diff")
    parser.add_argument("--audit-defects", action="store_true", help="Scan all source in rule scope")
    args = parser.parse_args()
    try:
        base, paths = changed(args.base)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Cannot determine a clean diff: {exc}", file=sys.stderr)
        return 2
    failed = 0
    for name in sorted(paths):
        try:
            check_file(name, base)
        except (OSError, SyntaxError, ValueError, subprocess.CalledProcessError) as exc:
            print(f"{name!r}: {exc}", file=sys.stderr)
            failed += 1
    try:
        check_defects(base, paths, args.fix, args.audit_defects)
    except (OSError, SyntaxError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Defect prevention: {exc}", file=sys.stderr)
        failed += 1
    print(f"{len(paths)} changed paths, {failed} failures")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
