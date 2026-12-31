import argparse
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from .repository_frontmatter import normalize_write_glob, parse_frontmatter, profile_errors
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from repository_frontmatter import normalize_write_glob, parse_frontmatter, profile_errors


def git(root: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "--no-optional-locks", "--no-replace-objects", "--literal-pathspecs", "-c", "core.fsmonitor=false", *args],
        cwd=root, env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
        capture_output=True, check=True, timeout=30,
    ).stdout


def unique_keys(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate protection configuration key")
    return result


def authority(root: Path, commit: str, role: str) -> tuple[list[str], list[str]]:
    profile = f".gemini/agents/{role}.md"
    config = ".rehab-lint.json"
    objects = git(root, "ls-tree", "-z", commit, "--", profile, config)
    blobs = {}
    for entry in objects.split(b"\0"):
        if not entry:
            continue
        header, name = entry.split(b"\t", 1)
        mode, kind, oid = header.split()
        if mode not in (b"100644", b"100755") or kind != b"blob":
            raise ValueError(f"Expected regular file at {name!r}")
        blobs[name.decode()] = oid.decode()
    if profile not in blobs:
        raise ValueError(f"Unknown role {role!r} at {commit}")
    if config not in blobs:
        raise ValueError(f"Missing {config} at {commit}")
    parsed = parse_frontmatter(git(root, "cat-file", "blob", blobs[profile]).decode("utf-8"))
    if parsed is None:
        raise ValueError(f"Invalid frontmatter in {profile}")
    data, _ = parsed
    if errors := profile_errors(data, role):
        raise ValueError(f"{profile} {' '.join(errors)}")
    rules = json.loads(git(root, "cat-file", "blob", blobs[config]), object_pairs_hook=unique_keys)
    protected = rules.get("protected_paths") if isinstance(rules, dict) else None
    if not isinstance(protected, list) or not all(isinstance(p, str) for p in protected):
        raise ValueError(f"Invalid protected_paths in {config}")
    prefixes = [normalize_write_glob(p.rstrip("/")).casefold() for p in protected]
    return [normalize_write_glob(g) for g in data.get("write_globs", [])], prefixes


def diff_paths(root: Path, *args: str) -> set[str]:
    raw = git(root, "diff", "--raw", "-z", "--no-ext-diff", "--no-textconv", "--no-renames",
              "--ignore-submodules=none", *args, "--")
    fields = raw.split(b"\0")
    if fields.pop() or len(fields) % 2:
        raise ValueError("Incomplete Git diff")
    paths = set()
    for i in range(0, len(fields), 2):
        old, new, _, _, status = fields[i].removeprefix(b":").split()
        name = os.fsdecode(fields[i + 1])
        if b"160000" in (old, new):
            raise ValueError(f"Submodule change at {name!r}")
        if b"120000" in (old, new):
            raise ValueError(f"Symlink change at {name!r}")
        if status not in (b"A", b"M", b"D", b"T"):
            raise ValueError(f"Unresolved change at {name!r}")
        paths.add(name)
    return paths


def changed_paths(root: Path, commit: str, staged: bool) -> set[str]:
    paths = diff_paths(root, "--cached", commit)
    if not staged:
        paths.update(diff_paths(root))
        untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z")
        paths.update(os.fsdecode(p) for p in untracked.split(b"\0") if p)
    return paths


def matches(parts: list[str], pattern: str, *, descendants: bool = False) -> bool:
    positions = {0}
    segments = pattern.split("/")
    for index, segment in enumerate(segments):
        if segment == "**":
            if index == len(segments) - 1:
                return descendants or min(positions) < len(parts)
            positions = set(range(min(positions), len(parts) + 1))
        else:
            positions = {i + 1 for i in positions if i < len(parts) and fnmatchcase(parts[i], segment)}
        if not positions:
            return False
    return descendants or len(parts) in positions


def violation(root: Path, name: str, allowed: list[str], protected: list[str]) -> str | None:
    parts = name.split("/")
    if ("\\" in name or ":" in name or any(not p or p.endswith((" ", ".")) or p.casefold() == ".git" for p in parts)):
        return "unsafe repository path"
    cursor = root
    for part in parts:
        cursor /= part
        if cursor.is_symlink() or cursor.is_junction():
            return "symlink or junction"
    if not cursor.resolve().is_relative_to(root):
        return "path outside checkout"
    folded = name.casefold().split("/")
    if any(matches(folded, prefix, descendants=True) for prefix in protected):
        return "protected path"
    if not allowed:
        return "read-only role"
    if not any(matches(parts, pattern) for pattern in allowed):
        return "outside write_globs"
    return None


def audit(role: str, base: str, staged: bool) -> int:
    if not re.fullmatch("[a-z0-9_]+", role):
        raise ValueError(f"Invalid role {role!r}")
    root = Path(os.fsdecode(git(Path.cwd(), "rev-parse", "--show-toplevel").removesuffix(b"\n"))).resolve()
    revision = "HEAD" if staged else base
    commit = git(root, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    allowed, protected = authority(root, commit, role)
    paths = changed_paths(root, commit, staged)
    result = 0
    for name in sorted(paths):
        if reason := violation(root, name, allowed, protected):
            print(f"{role} denied {name!r} ({reason})", file=sys.stderr)
            result = 2
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Audit role write scope in the current Git checkout.", allow_abbrev=False)
    assignment = parser.add_mutually_exclusive_group(required=True)
    assignment.add_argument("--role", help="Role declared in the trusted commit")
    assignment.add_argument("--if-assigned", action="store_true", help="Hook only. Skip if STUDIO_ROLE is unset.")
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument("--base", default="HEAD", help="Trusted commit for staged, unstaged and untracked changes")
    comparison.add_argument("--staged", action="store_true", help="Audit only staged changes against HEAD")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    role = os.getenv("STUDIO_ROLE") if args.if_assigned else args.role
    if args.if_assigned and not role:
        return 0
    try:
        return audit(role, args.base, args.staged)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Cannot verify agent scope ({exc})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
