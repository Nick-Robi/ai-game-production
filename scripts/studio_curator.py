import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
import http.client
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tomllib
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.check_repository import (
    CORE_SHARED_STUDIO_SKILLS,
    GIT_SHA_RE,
    VENDORED_STUDIO_SKILLS,
    _norm_repo_relpath,
    _parse_gitmodules,
    _read_gitlink_commits,
    parse_frontmatter,
    validate as validate_repository,
)
from scripts.option1_3d_guards import load_all_mcp_servers
from scripts.research_tracker import LEDGER_RELPATH, audit_research_ledger
from scripts.model_efficiency import (
    audit_model_efficiency,
    build_token_report,
    estimate_tokens,
    extract_generate_content_gemini_models,
    fetch_gemini_models_live,
    load_catalog,
    parse_available_models,
    sync_agents_from_catalog,
)

SCHEMA_VERSION = "1.0.0"
DEFAULT_MAX_AGENT_TOKENS = 800
DEFAULT_MAX_GEMINI_MD_TOKENS = 1200
DEFAULT_SKILL_MAX_LINES = 600
DEFAULT_WORKERS = 8
DEFAULT_TIMEOUT_S = 15
MAX_REGISTRY_BYTES = 2 * 1024 * 1024
VALID_SCOPES = ("all", "agents", "skills", "repos", "mcp", "ci")

UNPREFIXED_SEMVER_RE = re.compile(
    r"^(?:refs/tags/)?[vV]?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
PREFIXED_SEMVER_RE = re.compile(
    r"^(?:refs/tags/)?([A-Za-z0-9_@./-]+?)[-/@][vV]?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
EXCLUDED_TAG_PREFIX_RE = re.compile(
    r"^(?:archive|archived|old|legacy|backup|deprecated|test|experimental)(?:[-/@]|$)",
    re.IGNORECASE,
)
CALVER_TAG_RE = re.compile(
    r"^(?:refs/tags/)?[vV]?(\d{4})(?:([.-])(\d{2})(?:\2(\d{2}))?|(\d{2})(\d{2})?)$"
)
REV_TAG_RE = re.compile(r"^(?:refs/tags/)?[rR](\d+)$")
MAJOR_MINOR_TAG_RE = re.compile(r"^[vV]?(\d+)(?:\.(\d+))?$")
RATCHET_TAG_RE = re.compile(
    r"(?:^|[\s(:=])(?:ratchet:)?[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*@(?P<tag>[^\s,;)(\]]+)"
)
RELEASE_URL_TAG_RE = re.compile(r"https?://[^\s]+/releases/tag/(?P<tag>[^\s,;)(\]]+)")
BARE_URL_RE = re.compile(r"https?://\S+")
SEMVER_COMMENT_TAG_RE = re.compile(
    r"(?:^|[\s([:=])(?P<tag>(?:[A-Za-z0-9_.-]+[-/@])?[vV]?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)"
    r"(?=$|[\s,;)(\]]|\.(?=$|[\s,;)(\]]))"
)
LEADING_SEMVER_COMMENT_TAG_RE = re.compile(
    r"^\s*(?:(?:tag|version)\s*[:=]\s*)?(?P<tag>(?:[A-Za-z0-9_.-]+[-/@])?[vV]?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)"
    r"(?=$|[\s,;)(\]]|\.(?=$|[\s,;)(\]]))"
)
LEADING_COMMENT_TAG_RE = re.compile(
    r"^\s*(?:(?:tag|version)\s*[:=]\s*)?(?P<tag>[vV]\d+(?:\.\d+)?|\d+\.\d+|[vV]?\d{4}(?:[.-]\d{2}(?:[.-]\d{2})?|\d{2}(?:\d{2})?)|[rR]\d+)"
    r"(?=$|[\s,;)(\]]|\.(?=$|[\s,;)(\]]))"
)
CORE_CI_VALIDATION_SCRIPTS = (
    "scripts/check_repository.py",
    "scripts/model_efficiency.py",
    "scripts/studio_curator.py",
    "scripts/shader_vfx_pipeline.py",
    "scripts/release_compliance_pipeline.py",
    "scripts/studio_benchmark.py",
    "scripts/comment_rules.ts",
)
YAML_KEY_BLOCK_SCALAR_RE = re.compile(
    r"^(?P<lead>[ \t]*)(?P<dash>-\s+)?(?P<key>[A-Za-z0-9_./-]+|'[^']+'|\"[^\"]+\")\s*:\s*(?:&[A-Za-z0-9_.-]+\s+)?[|>](?:[+-][1-9]?|[1-9][+-]?)?\s*$"
)
YAML_SEQ_BLOCK_SCALAR_RE = re.compile(
    r"^(?P<lead>[ \t]*)-\s+(?:&[A-Za-z0-9_.-]+\s+)?[|>](?:[+-][1-9]?|[1-9][+-]?)?\s*$"
)
YAML_ANCHOR_PREFIX_RE = re.compile(r"^&(?P<anchor>[A-Za-z0-9_.-]+)(?:\s+(?P<rest>.*))?$")
YAML_ALIAS_RE = re.compile(r"^\*(?P<alias>[A-Za-z0-9_.-]+)$")
YAML_GENERIC_ANCHOR_RE = re.compile(
    r"^[ \t]*(?:-\s+)?(?:[A-Za-z0-9_./-]+|'[^']+'|\"[^\"]+\")\s*:\s*&(?P<anchor>[A-Za-z0-9_.-]+)\s+(?P<val>.+)$"
)
YAML_CMD_KEY_RE = re.compile(
    r"^(?P<lead>[ \t]*)(?P<dash>-\s+)?(?P<key>run|script|before_script|after_script)\s*:\s*(?P<rest>.*)$"
)
SHELL_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
PY_RUNNER_RE = re.compile(r"^python(?:3(?:\.\d+)?)?$")
GITLAB_IMAGE_LINE_RE = re.compile(r"^(?P<indent>[ \t]*)image\s*:\s*(?P<rest>.*)$")
GITLAB_IMAGE_NAME_RE = re.compile(r"^(?P<indent>[ \t]*)name\s*:\s*(?P<val>.+)$")
GITLAB_INLINE_IMAGE_NAME_RE = re.compile(
    r"""(?:^|[{,\s])(?:["'])?name(?:["'])?\s*:\s*(?P<val>'[^']*'|"[^"]*"|[^,}\s]+)"""
)
DOCKER_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
NOTICE_FIELD_RE = re.compile(
    r"^\s*[-*]\s*\*\*(Upstream Repository|Upstream Subpath|Pinned Commit|License):?\*\*:?\s*(.+?)\s*$",
    re.IGNORECASE,
)
GH_ACTION_USES_RE = re.compile(
    r"""^\s*(?:-\s*)?uses:\s*(?P<quote>['"]?)(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*)@(?P<ref>[^\s#'"]+)(?P=quote)(?:\s+#\s*(?P<comment>.*))?\s*$"""
)
FULL_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
HOSTNAME_RE = re.compile(r"^[A-Za-z0-9.-]+$")
SAFE_PKG_RE = re.compile(r"^(?:@[A-Za-z0-9_.-]+/)?[A-Za-z0-9_.-]+$")
PY_REQ_RE = re.compile(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?\s*(.*)$")
BASE_DEPRECATED_MODELS = (
    r"gemini-2\.5-(?:pro|flash|flash-lite)",
    r"openai\s+tts-1",
    r"hume\s+octave",
)
GUARD_LINE_RE = re.compile(
    r"\b(never|deprecat|sunset|block|forbid|replace|reroute|red-?list|avoid|legacy)\b",
    re.IGNORECASE,
)
SHELL_INJECT_ARGS_RE = re.compile(r"!\{[^}]*\{\{args\}\}[^}]*\}")
COPYLEFT_LICENSE_RE = re.compile(r"\b(?:a?gpl|lgpl|mpl)\b", re.IGNORECASE)
CUSTOM_OR_NC_LICENSE_RE = re.compile(
    r"\b(?:licenseref|community|proprietary|custom|eula|bsl|sspl|non[- ]?commercial|cc-by-nc)\b",
    re.IGNORECASE,
)
PERMISSIVE_LICENSE_RE = re.compile(
    r"\b(?:mit|apache-2\.0|bsd(?:-[0-9]+-clause)?|zlib|isc|cc0(?:-1\.0)?|unlicense)\b",
    re.IGNORECASE,
)
CASE_INSENSITIVE_GIT_HOSTS = frozenset({"github.com", "gitlab.com", "bitbucket.org", "codeberg.org"})
LICENSE_FILENAMES = frozenset(
    {
        "LICENSE",
        "LICENSE.txt",
        "LICENSE.md",
        "LICENSE-MIT",
        "LICENSE-APACHE",
        "LICENCE",
        "LICENCE.txt",
        "LICENCE.md",
    }
)


def normalize_repo_url(url: str) -> str:
    return url.strip().strip("`<>\"'").rstrip("/").removesuffix(".git")


def _repo_url_key(url: str) -> str:
    norm = normalize_repo_url(url)
    parsed = urllib.parse.urlsplit(norm)
    host = (parsed.hostname or "").lower()
    if parsed.scheme and host:
        scheme = parsed.scheme.lower()
        port = f":{parsed.port}" if parsed.port else ""
        path = parsed.path.lower() if host in CASE_INSENSITIVE_GIT_HOSTS else parsed.path
        return f"{scheme}://{host}{port}{path}"
    return norm.lower()


def validate_https_repo_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned or cleaned.startswith("-"):
        raise ValueError(f"Unsafe repository URL: {url!r}")
    if any(ord(ch) < 32 or ch == " " for ch in cleaned):
        raise ValueError(f"Invalid characters in URL: {url!r}")
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme != "https":
        raise ValueError(f"Only https:// URLs are permitted (got {url!r})")
    if not parsed.netloc or "@" in parsed.netloc or not HOSTNAME_RE.fullmatch(parsed.hostname or ""):
        raise ValueError(f"Invalid repository host in URL: {url!r}")
    return cleaned


def _prerelease_sort_key(prerelease: str) -> tuple[tuple[int, int, str], ...]:
    if not prerelease:
        return ()
    parts: list[tuple[int, int, str]] = []
    for ident in prerelease.split("."):
        if ident.isdigit():
            parts.append((0, int(ident), ""))
        else:
            parts.append((1, 0, ident))
    return tuple(parts)


def _semver_sort_key(
    parsed: tuple[int, int, int, int, str],
) -> tuple[int, int, int, int, tuple[tuple[int, int, str], ...]]:
    return (parsed[0], parsed[1], parsed[2], parsed[3], _prerelease_sort_key(parsed[4]))


def _parse_semver_with_prefix(raw: str) -> tuple[str | None, tuple[int, int, int, int, str]] | None:
    cleaned = raw.strip()
    if cleaned.endswith("^{}"):
        cleaned = cleaned[:-3]
    tag_part = cleaned[len("refs/tags/") :] if cleaned.startswith("refs/tags/") else cleaned
    if EXCLUDED_TAG_PREFIX_RE.match(tag_part):
        return None
    m_unpref = UNPREFIXED_SEMVER_RE.match(tag_part)
    if m_unpref:
        major, minor, patch = int(m_unpref.group(1)), int(m_unpref.group(2)), int(m_unpref.group(3))
        prerelease = m_unpref.group(4) or ""
        return None, (major, minor, patch, 0 if prerelease else 1, prerelease)
    m_pref = PREFIXED_SEMVER_RE.match(tag_part)
    if m_pref:
        prefix = m_pref.group(1).strip()
        if EXCLUDED_TAG_PREFIX_RE.match(prefix):
            return None
        major, minor, patch = int(m_pref.group(2)), int(m_pref.group(3)), int(m_pref.group(4))
        prerelease = m_pref.group(5) or ""
        return prefix.lower(), (major, minor, patch, 0 if prerelease else 1, prerelease)
    return None


def parse_semver_tuple(raw: str) -> tuple[int, int, int, int, str] | None:
    parsed = _parse_semver_with_prefix(raw)
    return parsed[1] if parsed is not None else None


def compare_semver_strings(pinned: str, candidate: str) -> int | None:
    p_tup = parse_semver_tuple(pinned)
    c_tup = parse_semver_tuple(candidate)
    if p_tup is None or c_tup is None:
        return None
    p_key = _semver_sort_key(p_tup)
    c_key = _semver_sort_key(c_tup)
    if p_key < c_key:
        return -1
    if p_key > c_key:
        return 1
    return 0


def _parse_calver_tag(raw: str) -> tuple[int, int, int] | None:
    tag_part = raw.strip()
    if tag_part.endswith("^{}"):
        tag_part = tag_part[:-3]
    if tag_part.startswith("refs/tags/"):
        tag_part = tag_part[len("refs/tags/") :]
    m = CALVER_TAG_RE.match(tag_part)
    if not m:
        return None
    year = int(m.group(1))
    month_str = m.group(3) or m.group(5)
    day_str = m.group(4) or m.group(6)
    month = int(month_str)
    day = int(day_str) if day_str is not None else 0
    if not (2000 <= year <= 2999) or not (1 <= month <= 12):
        return None
    if day_str is not None and not (1 <= day <= 31):
        return None
    return (year, month, day)


def _parse_rev_tag(raw: str) -> int | None:
    tag_part = raw.strip()
    if tag_part.endswith("^{}"):
        tag_part = tag_part[:-3]
    if tag_part.startswith("refs/tags/"):
        tag_part = tag_part[len("refs/tags/") :]
    m = REV_TAG_RE.match(tag_part)
    return int(m.group(1)) if m else None


def compare_version_strings(pinned: str, candidate: str) -> int | None:
    p_cal = _parse_calver_tag(pinned)
    c_cal = _parse_calver_tag(candidate)
    if p_cal is not None and c_cal is not None:
        if p_cal < c_cal:
            return -1
        if p_cal > c_cal:
            return 1
        return 0
    sv_cmp = compare_semver_strings(pinned, candidate)
    if sv_cmp is not None:
        return sv_cmp
    p_rev = _parse_rev_tag(pinned)
    c_rev = _parse_rev_tag(candidate)
    if p_rev is not None and c_rev is not None:
        if p_rev < c_rev:
            return -1
        if p_rev > c_rev:
            return 1
        return 0
    return None


def _format_version_label(version: str) -> str:
    cleaned = version.strip()
    if not cleaned:
        return cleaned
    if cleaned[0] in ("v", "V"):
        return cleaned
    if _parse_calver_tag(cleaned) is not None or _parse_rev_tag(cleaned) is not None:
        return cleaned
    if UNPREFIXED_SEMVER_RE.fullmatch(cleaned):
        return f"v{cleaned}"
    return cleaned


def _compare_major_minor_against_semver(floating_ref: str, latest_tag: str) -> int | None:
    m = MAJOR_MINOR_TAG_RE.match(floating_ref.strip())
    latest = parse_semver_tuple(latest_tag)
    if not m or latest is None:
        return None
    maj = int(m.group(1))
    if maj != latest[0]:
        return -1 if maj < latest[0] else 1
    if m.group(2) is not None:
        minor = int(m.group(2))
        if minor != latest[1]:
            return -1 if minor < latest[1] else 1
    return 0


def git_head_sha(root: Path) -> str:
    if not (root / ".git").exists():
        return "unknown"
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return "unknown"


def _lookup_mock_git(url: str, mock_remotes: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(mock_remotes, dict):
        return None
    git_map = mock_remotes.get("git")
    if not isinstance(git_map, dict):
        return None
    norm = normalize_repo_url(url)
    for key in (url, norm, f"{norm}.git"):
        if key in git_map and isinstance(git_map[key], dict):
            return dict(git_map[key])
    target_key = _repo_url_key(url)
    for raw_k, raw_v in git_map.items():
        if isinstance(raw_k, str) and isinstance(raw_v, dict) and _repo_url_key(raw_k) == target_key:
            return dict(raw_v)
    return None


def parse_ls_remote_output(stdout: str) -> dict[str, Any]:
    head_sha: str | None = None
    tag_shas: dict[str, str] = {}
    peeled_tags: dict[str, str] = {}
    for line in stdout.splitlines():
        parts = line.strip().split("\t")
        if len(parts) != 2:
            continue
        sha, ref = parts[0].strip().lower(), parts[1].strip()
        if not GIT_SHA_RE.fullmatch(sha):
            continue
        if ref == "HEAD":
            head_sha = sha
        elif ref.startswith("refs/tags/"):
            tag_raw = ref[len("refs/tags/") :]
            if tag_raw.endswith("^{}"):
                peeled_tags[tag_raw[:-3]] = sha
            else:
                tag_shas[tag_raw] = sha
    for tag_name, peeled_sha in peeled_tags.items():
        tag_shas[tag_name] = peeled_sha

    best_unpref_stable: tuple[Any, str] | None = None
    best_unpref_pre: tuple[Any, str] | None = None
    best_pref_stable: tuple[Any, str] | None = None
    best_pref_pre: tuple[Any, str] | None = None
    prefixed_stable_by_prefix: dict[str, tuple[Any, str]] = {}
    best_calver: tuple[tuple[int, int, int], str] | None = None
    best_rev: tuple[int, str] | None = None

    for tag_name in tag_shas:
        cv = _parse_calver_tag(tag_name)
        if cv is not None:
            if best_calver is None or cv > best_calver[0]:
                best_calver = (cv, tag_name)
            continue

        parsed_wp = _parse_semver_with_prefix(tag_name)
        if parsed_wp is not None:
            prefix, sv = parsed_wp
            skey = _semver_sort_key(sv)
            is_stable = sv[3] == 1
            if prefix is None:
                if is_stable:
                    if best_unpref_stable is None or skey > best_unpref_stable[0]:
                        best_unpref_stable = (skey, tag_name)
                else:
                    if best_unpref_pre is None or skey > best_unpref_pre[0]:
                        best_unpref_pre = (skey, tag_name)
            else:
                if is_stable:
                    if best_pref_stable is None or skey > best_pref_stable[0]:
                        best_pref_stable = (skey, tag_name)
                    prev_p = prefixed_stable_by_prefix.get(prefix)
                    if prev_p is None or skey > prev_p[0]:
                        prefixed_stable_by_prefix[prefix] = (skey, tag_name)
                else:
                    if best_pref_pre is None or skey > best_pref_pre[0]:
                        best_pref_pre = (skey, tag_name)
            continue

        rv = _parse_rev_tag(tag_name)
        if rv is not None and (best_rev is None or rv > best_rev[0]):
            best_rev = (rv, tag_name)

    latest_tag: str | None = None
    latest_prerelease_tag: str | None = None
    tag_scheme = "none"

    if best_unpref_stable is not None:
        latest_tag = best_unpref_stable[1]
        tag_scheme = "semver"
        if best_unpref_pre is not None and best_unpref_pre[0] > best_unpref_stable[0]:
            latest_prerelease_tag = best_unpref_pre[1]
    elif best_pref_stable is not None:
        latest_tag = best_pref_stable[1]
        tag_scheme = "prefixed_semver"
        if best_pref_pre is not None and best_pref_pre[0] > best_pref_stable[0]:
            latest_prerelease_tag = best_pref_pre[1]
    elif best_unpref_pre is not None:
        latest_tag = best_unpref_pre[1]
        latest_prerelease_tag = best_unpref_pre[1]
        tag_scheme = "semver_prerelease"
    elif best_pref_pre is not None:
        latest_tag = best_pref_pre[1]
        latest_prerelease_tag = best_pref_pre[1]
        tag_scheme = "prefixed_semver_prerelease"
    elif best_calver is not None:
        latest_tag = best_calver[1]
        tag_scheme = "calver"
    elif best_rev is not None:
        latest_tag = best_rev[1]
        tag_scheme = "revision"

    prefixed_latest_tags = {
        pref: {"tag": tname, "sha": tag_shas.get(tname)}
        for pref, (_, tname) in sorted(prefixed_stable_by_prefix.items())
    }
    latest_tag_sha = tag_shas.get(latest_tag) if latest_tag else None
    latest_prerelease_sha = tag_shas.get(latest_prerelease_tag) if latest_prerelease_tag else None

    return {
        "ok": bool(head_sha or tag_shas),
        "head_sha": head_sha,
        "latest_tag": latest_tag,
        "latest_tag_sha": latest_tag_sha,
        "latest_prerelease_tag": latest_prerelease_tag,
        "latest_prerelease_sha": latest_prerelease_sha,
        "tag_scheme": tag_scheme,
        "prefixed_latest_tags": prefixed_latest_tags,
        "tag_shas": tag_shas,
        "tag_count": len(tag_shas),
        "error": None if (head_sha or tag_shas) else "Remote returned no HEAD or tag refs",
    }


def _terminate_process_tree(proc: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5,
                check=False,
                stdin=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass
    try:
        proc.kill()
    except OSError:
        pass
    for stream in (proc.stdout, proc.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass
    try:
        proc.wait(timeout=2)
    except (OSError, subprocess.SubprocessError):
        pass


def _ls_remote_error(error: str) -> dict[str, Any]:
    return {
        "ok": False,
        "head_sha": None,
        "latest_tag": None,
        "latest_tag_sha": None,
        "latest_prerelease_tag": None,
        "latest_prerelease_sha": None,
        "tag_scheme": "none",
        "prefixed_latest_tags": {},
        "tag_shas": {},
        "tag_count": 0,
        "error": error,
    }


def query_git_remote(
    url: str,
    *,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        safe_url = validate_https_repo_url(url)
    except ValueError as exc:
        return _ls_remote_error(str(exc))

    mocked = _lookup_mock_git(safe_url, mock_remotes)
    if mocked is not None:
        raw_tag_shas = mocked.get("tag_shas")
        tag_shas = (
            {str(k): str(v).lower() for k, v in raw_tag_shas.items() if isinstance(k, str) and isinstance(v, str)}
            if isinstance(raw_tag_shas, dict)
            else {}
        )
        latest_tag = str(mocked["latest_tag"]) if mocked.get("latest_tag") else None
        latest_tag_sha = str(mocked["latest_tag_sha"]).lower() if mocked.get("latest_tag_sha") else None
        if latest_tag and latest_tag_sha and latest_tag not in tag_shas:
            tag_shas[latest_tag] = latest_tag_sha
        pref_map = mocked.get("prefixed_latest_tags")
        return {
            "ok": bool(mocked.get("ok", True)),
            "head_sha": str(mocked["head_sha"]).lower() if mocked.get("head_sha") else None,
            "latest_tag": latest_tag,
            "latest_tag_sha": latest_tag_sha,
            "latest_prerelease_tag": str(mocked["latest_prerelease_tag"]) if mocked.get("latest_prerelease_tag") else None,
            "latest_prerelease_sha": str(mocked["latest_prerelease_sha"]).lower() if mocked.get("latest_prerelease_sha") else None,
            "tag_scheme": str(mocked.get("tag_scheme", "semver" if latest_tag else "none")),
            "prefixed_latest_tags": dict(pref_map) if isinstance(pref_map, dict) else {},
            "tag_shas": tag_shas,
            "tag_count": int(mocked.get("tag_count", len(tag_shas) or (1 if latest_tag else 0))),
            "error": mocked.get("error"),
        }

    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    env["GIT_ASKPASS"] = ""
    cmd = [
        "git",
        "-c",
        "credential.helper=",
        "-c",
        "core.askPass=",
        "-c",
        "http.lowSpeedLimit=1",
        "-c",
        f"http.lowSpeedTime={max(1, int(timeout_s))}",
        "ls-remote",
        "--",
        safe_url,
        "HEAD",
        "refs/tags/*",
    ]
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "env": env,
    }
    if os.name != "nt":
        popen_kwargs["start_new_session"] = True
    try:
        proc = subprocess.Popen(cmd, **popen_kwargs)
    except OSError as exc:
        return _ls_remote_error(str(exc))

    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        _terminate_process_tree(proc)
        return _ls_remote_error(f"git ls-remote timed out after {timeout_s}s")
    except OSError as exc:
        _terminate_process_tree(proc)
        return _ls_remote_error(str(exc))

    if proc.returncode != 0:
        err_msg = (stderr or stdout).strip().splitlines()
        return _ls_remote_error(err_msg[0][:200] if err_msg else f"git ls-remote exited with code {proc.returncode}")
    return parse_ls_remote_output(stdout)


def query_git_remotes_parallel(
    urls: list[str],
    *,
    workers: int = DEFAULT_WORKERS,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
    cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    unique_by_key: dict[str, tuple[str, str]] = {}
    key_to_norms: dict[str, list[str]] = {}
    for url in urls:
        norm = normalize_repo_url(url)
        if not norm:
            continue
        ukey = _repo_url_key(norm)
        key_to_norms.setdefault(ukey, [])
        if norm not in key_to_norms[ukey]:
            key_to_norms[ukey].append(norm)
        if ukey not in unique_by_key:
            unique_by_key[ukey] = (norm, url.strip())

    results: dict[str, dict[str, Any]] = {}
    pending: dict[str, str] = {}
    for ukey, (_, raw_url) in unique_by_key.items():
        if cache is not None and ukey in cache:
            for norm in key_to_norms[ukey]:
                results[norm] = cache[ukey]
        else:
            pending[ukey] = raw_url

    if pending:
        max_w = max(1, min(workers, len(pending)))
        with ThreadPoolExecutor(max_workers=max_w) as pool:
            future_map = {
                pool.submit(query_git_remote, raw_url, timeout_s=timeout_s, mock_remotes=mock_remotes): ukey
                for ukey, raw_url in pending.items()
            }
            for fut in as_completed(future_map):
                ukey = future_map[fut]
                try:
                    res = fut.result()
                except Exception as exc:
                    res = _ls_remote_error(str(exc))
                if cache is not None:
                    cache[ukey] = res
                for norm in key_to_norms[ukey]:
                    results[norm] = res
    return results


def _read_bounded_json(resp: Any, *, max_bytes: int = MAX_REGISTRY_BYTES) -> Any:
    raw = resp.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError(f"Registry response exceeded {max_bytes} byte safety cap")
    return json.loads(raw.decode("utf-8"))


def query_npm_latest(
    package_name: str,
    *,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not SAFE_PKG_RE.fullmatch(package_name):
        return {"ok": False, "latest_version": None, "deprecated": None, "error": f"Invalid npm package {package_name!r}"}
    if isinstance(mock_remotes, dict) and isinstance(mock_remotes.get("npm"), dict):
        mocked = mock_remotes["npm"].get(package_name)
        if isinstance(mocked, dict):
            return {
                "ok": bool(mocked.get("ok", True)),
                "latest_version": mocked.get("latest_version") or mocked.get("version"),
                "deprecated": mocked.get("deprecated"),
                "error": mocked.get("error"),
            }
    encoded = urllib.parse.quote(package_name, safe="@/")
    url = f"https://registry.npmjs.org/{encoded}/latest"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "ai-game-production-studio-curator"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            payload = _read_bounded_json(resp)
        if not isinstance(payload, dict):
            return {"ok": False, "latest_version": None, "deprecated": None, "error": "Unexpected npm response"}
        return {
            "ok": True,
            "latest_version": str(payload.get("version", "")).strip() or None,
            "deprecated": payload.get("deprecated"),
            "error": None,
        }
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "latest_version": None, "deprecated": None, "error": str(exc)}


def query_pypi_latest(
    package_name: str,
    *,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not SAFE_PKG_RE.fullmatch(package_name) or package_name.startswith("@"):
        return {"ok": False, "latest_version": None, "yanked": False, "error": f"Invalid PyPI package {package_name!r}"}
    if isinstance(mock_remotes, dict) and isinstance(mock_remotes.get("pypi"), dict):
        mocked = mock_remotes["pypi"].get(package_name)
        if isinstance(mocked, dict):
            return {
                "ok": bool(mocked.get("ok", True)),
                "latest_version": mocked.get("latest_version") or mocked.get("version"),
                "yanked": bool(mocked.get("yanked", False)),
                "error": mocked.get("error"),
            }
    encoded = urllib.parse.quote(package_name, safe="")
    url = f"https://pypi.org/pypi/{encoded}/json"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "ai-game-production-studio-curator"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            payload = _read_bounded_json(resp)
        info = payload.get("info") if isinstance(payload, dict) else None
        if not isinstance(info, dict):
            return {"ok": False, "latest_version": None, "yanked": False, "error": "Unexpected PyPI response"}
        return {
            "ok": True,
            "latest_version": str(info.get("version", "")).strip() or None,
            "yanked": bool(info.get("yanked", False)),
            "error": None,
        }
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "latest_version": None, "yanked": False, "error": str(exc)}


def classify_license_risk(spdx_license: str, clone_mode: str = "") -> str:
    raw = (spdx_license or "").strip()
    mode_low = (clone_mode or "").strip().lower()
    if "selective" in mode_low:
        return "mixed_license_selective"
    if COPYLEFT_LICENSE_RE.search(raw):
        return "copyleft_authoring_only"
    if CUSTOM_OR_NC_LICENSE_RE.search(raw):
        return "regional_or_custom"
    if PERMISSIVE_LICENSE_RE.search(raw):
        return "permissive"
    return "review_required"


def _sha_matches(pinned: str | None, remote: str | None) -> bool:
    if not pinned or not remote:
        return False
    p = pinned.strip().lower()
    r = remote.strip().lower()
    if not GIT_SHA_RE.fullmatch(p) or not GIT_SHA_RE.fullmatch(r):
        return False
    return p == r or r.startswith(p) or p.startswith(r)


def _extract_notice_metadata(notice_path: Path) -> dict[str, str]:
    extracted: dict[str, str] = {}
    if not notice_path.is_file():
        return extracted
    for line in notice_path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = NOTICE_FIELD_RE.match(line)
        if not m:
            continue
        key = m.group(1).strip().lower().replace(" ", "_")
        val = m.group(2).strip().strip("`")
        if key == "upstream_repository":
            url_m = re.search(r"https://[^\s)>`\"']+", val)
            if url_m:
                extracted["upstream"] = normalize_repo_url(url_m.group(0))
        elif key == "pinned_commit":
            sha_m = re.search(r"\b([0-9a-fA-F]{7,40})\b", val)
            if sha_m:
                extracted["pinned_commit"] = sha_m.group(1).lower()
        elif key == "upstream_subpath":
            extracted["upstream_subpath"] = val.strip("`").strip()
        elif key == "license":
            extracted["license"] = val
    return extracted


def _load_manifest_repo_commits(root: Path) -> dict[str, dict[str, Any]]:
    by_upstream: dict[str, dict[str, Any]] = {}
    for rel in ("tools/3d-pipeline/manifest.json", "tools/gamedev-ecosystem/manifest.json"):
        mpath = root / rel
        if not mpath.is_file():
            continue
        try:
            doc = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for entry in doc.get("repositories") or []:
            if not isinstance(entry, dict):
                continue
            up = str(entry.get("upstream", "")).strip()
            if not up:
                continue
            ukey = _repo_url_key(up)
            by_upstream[ukey] = {
                "id": str(entry.get("id", "")).strip(),
                "manifest": rel,
                "commit": str(entry.get("commit", "")).strip().lower(),
                "clone_mode": str(entry.get("clone_mode", "")).strip(),
                "spdx_license": str(entry.get("spdx_license", "")).strip(),
            }
    return by_upstream


def _build_deprecated_model_pattern(root: Path) -> re.Pattern[str]:
    patterns = list(BASE_DEPRECATED_MODELS)
    catalog_path = root / "studio/model_catalog.json"
    if catalog_path.is_file():
        try:
            doc = json.loads(catalog_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            doc = None
        if isinstance(doc, dict) and isinstance(doc.get("gemini_models"), dict):
            for model_id, cfg in doc["gemini_models"].items():
                if isinstance(model_id, str) and isinstance(cfg, dict) and cfg.get("status") == "deprecated":
                    patterns.append(re.escape(model_id.strip()))
    return re.compile(r"\b(" + "|".join(dict.fromkeys(patterns)) + r")\b", re.IGNORECASE)


def _audit_gemini_commands(root: Path) -> tuple[int, list[dict[str, Any]]]:
    cmd_dir = root / ".gemini/commands"
    if not cmd_dir.is_dir():
        return 0, []
    findings: list[dict[str, Any]] = []
    count = 0
    for toml_path in sorted(cmd_dir.glob("*.toml")):
        count += 1
        rel = toml_path.relative_to(root).as_posix()
        try:
            doc = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            findings.append(
                {
                    "severity": "P0",
                    "surface": "agents",
                    "target": rel,
                    "status": "invalid_command_toml",
                    "summary": f"Invalid Gemini CLI command TOML '{rel}': {exc}",
                    "recommended_action": "Fix TOML syntax in .gemini/commands/*.toml",
                }
            )
            continue
        desc = doc.get("description")
        prompt = doc.get("prompt")
        if not isinstance(desc, str) or not desc.strip() or not isinstance(prompt, str) or not prompt.strip():
            findings.append(
                {
                    "severity": "P0",
                    "surface": "agents",
                    "target": rel,
                    "status": "invalid_command_toml",
                    "summary": f"Gemini CLI command '{rel}' must define non-empty 'description' and 'prompt' strings",
                    "recommended_action": "Restore description and prompt fields in command TOML",
                }
            )
            continue
        if SHELL_INJECT_ARGS_RE.search(prompt):
            findings.append(
                {
                    "severity": "P0",
                    "surface": "agents",
                    "target": rel,
                    "status": "unsafe_command_interpolation",
                    "summary": f"Gemini CLI command '{rel}' interpolates {{{{args}}}} inside a shell execution block !{{...}}",
                    "recommended_action": "Remove {{{{args}}}} from !{{...}} shell blocks and map arguments strictly to fixed CLI flags",
                }
            )
    return count, findings


def audit_agents(
    root: Path,
    *,
    online: bool = False,
    max_age_days: int | None = None,
    fail_on_stale: bool = False,
    today: dt.date | None = None,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    repo_errors = validate_repository(root)
    for err in repo_errors:
        findings.append(
            {
                "severity": "P0",
                "surface": "agents",
                "target": "repository_governance",
                "status": "governance_error",
                "summary": err,
                "recommended_action": "Resolve scripts/check_repository.py violation before promoting updates",
            }
        )

    commands_audited, cmd_findings = _audit_gemini_commands(root)
    findings.extend(cmd_findings)

    catalog_path = root / "studio/model_catalog.json"
    if not catalog_path.is_file():
        findings.append(
            {
                "severity": "P0",
                "surface": "agents",
                "target": "studio/model_catalog.json",
                "status": "missing_catalog",
                "summary": "Missing studio/model_catalog.json",
                "recommended_action": "Restore studio/model_catalog.json and re-run model_efficiency.py audit",
            }
        )
        return {
            "agents_audited": 0,
            "audited_roles": [],
            "commands_audited": commands_audited,
            "repo_governance_errors": repo_errors,
            "model_audit": None,
            "sync_check": None,
            "token_report": None,
            "live_gemini_sync": None,
            "findings": findings,
        }

    try:
        catalog = load_catalog(root)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        findings.append(
            {
                "severity": "P0",
                "surface": "agents",
                "target": "studio/model_catalog.json",
                "status": "invalid_catalog",
                "summary": f"Failed to load studio/model_catalog.json: {exc}",
                "recommended_action": "Fix JSON structure in studio/model_catalog.json and re-run model_efficiency.py audit",
            }
        )
        return {
            "agents_audited": 0,
            "audited_roles": [],
            "commands_audited": commands_audited,
            "repo_governance_errors": repo_errors,
            "model_audit": None,
            "sync_check": None,
            "token_report": None,
            "live_gemini_sync": None,
            "findings": findings,
        }

    available_cached: set[str] | None = None
    try:
        available_cached = parse_available_models(root)
    except (OSError, ValueError) as exc:
        findings.append(
            {
                "severity": "P0",
                "surface": "agents",
                "target": ".gemini/available_models.json",
                "status": "invalid_available_models",
                "summary": f"Corrupt .gemini/available_models.json cache: {exc}",
                "recommended_action": "Regenerate cache via python scripts/model_efficiency.py sync-gemini or remove corrupt cache file",
            }
        )

    model_audit = audit_model_efficiency(
        root,
        catalog,
        available_gemini=available_cached,
        max_age_days=max_age_days,
        fail_on_stale=fail_on_stale,
        today=today,
    )
    sync_check = sync_agents_from_catalog(root, catalog, apply_changes=False)
    token_report = build_token_report(
        root,
        max_agent_tokens=DEFAULT_MAX_AGENT_TOKENS,
        max_gemini_md_tokens=DEFAULT_MAX_GEMINI_MD_TOKENS,
    )

    for err in model_audit.get("errors") or []:
        findings.append(
            {
                "severity": "P0",
                "surface": "agents",
                "target": "studio/model_catalog.json",
                "status": "model_audit_error",
                "summary": err,
                "recommended_action": "Run python scripts/model_efficiency.py audit and remediate structural routing errors",
            }
        )
    for warn in model_audit.get("warnings") or []:
        is_deprecated_warn = "deprecated" in warn.lower()
        findings.append(
            {
                "severity": "P1" if is_deprecated_warn else "P2",
                "surface": "agents",
                "target": "studio/model_catalog.json",
                "status": "deprecated_model_warning" if is_deprecated_warn else "model_catalog_advisory",
                "summary": warn,
                "recommended_action": (
                    "Migrate deprecated model references to 'inherit' + capability_tier or active models"
                    if is_deprecated_warn
                    else "Advisory notice only; refresh studio/model_catalog.json benchmarks when convenient"
                ),
            }
        )
    for drifted in sync_check.get("drifted") or []:
        findings.append(
            {
                "severity": "P1",
                "surface": "agents",
                "target": f".gemini/agents/{drifted['role_id']}.md",
                "status": "agent_profile_drift",
                "summary": (
                    f"Profile model '{drifted['previous_model']}' drifted from expected "
                    f"'{drifted['expected_model']}' (tier '{drifted.get('expected_capability_tier')}')"
                ),
                "recommended_action": "Run python scripts/model_efficiency.py sync-agents --apply",
            }
        )
    for err in sync_check.get("errors") or []:
        findings.append(
            {
                "severity": "P0",
                "surface": "agents",
                "target": ".gemini/agents",
                "status": "agent_sync_error",
                "summary": err,
                "recommended_action": "Assign missing role in studio/model_catalog.json task_profiles",
            }
        )
    for err in token_report.get("errors") or []:
        findings.append(
            {
                "severity": "P0",
                "surface": "agents",
                "target": "token_budget",
                "status": "token_budget_exceeded",
                "summary": err,
                "recommended_action": "Prune duplicated boilerplate and keep agent profiles <= 800 tokens, GEMINI.md <= 1200 tokens (ask owner before raising)",
            }
        )
    if not (token_report.get("mcp_blender_compact") or token_report.get("mcp_blender_typed_compact")):
        findings.append(
            {
                "severity": "P2",
                "surface": "agents",
                "target": ".gemini/settings.json",
                "status": "mcp_compact_disabled",
                "summary": "Compact Blender MCP (rust_blender or blender_typed --profile compact) is not configured",
                "recommended_action": "Configure rust_blender (rust-blender-mcp --exec guarded) to minimize idle MCP schema tokens/turn",
            }
        )

    live_gemini_sync: dict[str, Any] | None = None
    if online:
        mock_gem = mock_remotes.get("gemini_api") if isinstance(mock_remotes, dict) else None
        api_key = os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GOOGLE_API_KEY", "").strip()
        if isinstance(mock_gem, dict) or api_key:
            try:
                if isinstance(mock_gem, dict):
                    payload = mock_gem
                else:
                    endpoint = str(
                        catalog.get("gemini_api_models_endpoint", "https://generativelanguage.googleapis.com/v1beta/models")
                    )
                    payload = fetch_gemini_models_live(endpoint, api_key, timeout_s=timeout_s)
                live_models = extract_generate_content_gemini_models(payload)
                catalog_models = set((catalog.get("gemini_models") or {}).keys())
                new_models = sorted(set(live_models) - catalog_models)
                live_set = set(live_models)
                active_pinned = sorted(
                    m
                    for m in (model_audit.get("gemini_model_distribution") or {}).keys()
                    if m != "inherit" and m not in live_set
                )
                live_gemini_sync = {
                    "checked": True,
                    "ok": True,
                    "available_count": len(live_models),
                    "new_unregistered_models": new_models,
                    "unavailable_pinned_models": active_pinned,
                    "error": None,
                }
                if new_models:
                    findings.append(
                        {
                            "severity": "P2",
                            "surface": "agents",
                            "target": "studio/model_catalog.json",
                            "status": "advisory_new_models_available",
                            "summary": f"New Google/Gemini models available on account not yet listed in advisory catalog: {', '.join(new_models)}",
                            "recommended_action": "Informational only; optionally record new Gemini models in advisory studio/model_catalog.json",
                        }
                    )
                if active_pinned:
                    findings.append(
                        {
                            "severity": "P1",
                            "surface": "agents",
                            "target": ".gemini/agents",
                            "status": "pinned_model_unavailable_on_account",
                            "summary": f"Pinned Gemini models not listed on live account: {', '.join(active_pinned)}",
                            "recommended_action": "Run python scripts/model_efficiency.py sync-gemini --apply for account fallback alignment",
                        }
                    )
            except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
                live_gemini_sync = {
                    "checked": True,
                    "ok": False,
                    "available_count": 0,
                    "new_unregistered_models": [],
                    "unavailable_pinned_models": [],
                    "error": str(exc),
                }
                findings.append(
                    {
                        "severity": "P2",
                        "surface": "agents",
                        "target": "gemini_api",
                        "status": "check_failed",
                        "summary": f"Live Gemini API availability check failed: {exc}",
                        "recommended_action": "Verify GEMINI_API_KEY and network access to generativelanguage.googleapis.com",
                    }
                )
        else:
            live_gemini_sync = {
                "checked": False,
                "ok": None,
                "reason": "GEMINI_API_KEY / GOOGLE_API_KEY not set in environment",
            }

    agents_dir = root / ".gemini/agents"
    audited_roles = sorted(p.stem for p in agents_dir.glob("*.md")) if agents_dir.is_dir() else []

    return {
        "agents_audited": int(model_audit.get("profiles_audited", 0)),
        "audited_roles": audited_roles,
        "commands_audited": commands_audited,
        "repo_governance_errors": repo_errors,
        "model_audit": model_audit,
        "sync_check": sync_check,
        "token_report": token_report,
        "live_gemini_sync": live_gemini_sync,
        "findings": findings,
    }


def _select_skill_remote_tag(rinfo: dict[str, Any], skill_name: str, pinned_version: str | None) -> tuple[str | None, str | None]:
    tag_scheme = str(rinfo.get("tag_scheme", "none"))
    prefixed = rinfo.get("prefixed_latest_tags")
    if pinned_version and isinstance(prefixed, dict) and prefixed:
        parsed_pin = _parse_semver_with_prefix(pinned_version)
        if parsed_pin is not None and parsed_pin[0] is not None:
            pin_prefix = parsed_pin[0]
            if pin_prefix in prefixed and isinstance(prefixed[pin_prefix], dict):
                return prefixed[pin_prefix].get("tag"), prefixed[pin_prefix].get("sha")
    if tag_scheme.startswith("prefixed") and isinstance(prefixed, dict) and prefixed:
        for candidate_key in (skill_name.lower(), "skill", "skills"):
            if candidate_key in prefixed and isinstance(prefixed[candidate_key], dict):
                return prefixed[candidate_key].get("tag"), prefixed[candidate_key].get("sha")
    latest_tag = rinfo.get("latest_tag")
    latest_sha = rinfo.get("latest_tag_sha")
    if pinned_version:
        p_tup = parse_semver_tuple(pinned_version)
        pre_tag = rinfo.get("latest_prerelease_tag")
        if p_tup is not None and p_tup[3] == 0 and pre_tag:
            return pre_tag, rinfo.get("latest_prerelease_sha")
    return latest_tag, latest_sha


def _skill_finding(
    skill_name: str,
    *,
    severity: str,
    status: str,
    summary: str,
    recommended_action: str,
) -> dict[str, Any]:
    return {
        "severity": severity,
        "surface": "skills",
        "target": f".agents/skills/{skill_name}",
        "status": status,
        "summary": summary,
        "recommended_action": recommended_action,
    }


def _record_skill_commit_check(
    findings: list[dict[str, Any]],
    check_rec: dict[str, Any],
    *,
    skill_name: str,
    pinned_commit: str,
    remote_sha: str,
    behind_label: str,
) -> bool:
    if _sha_matches(pinned_commit, remote_sha):
        check_rec["comparison"] = "up_to_date"
        return False
    check_rec["comparison"] = "update_available"
    findings.append(
        _skill_finding(
            skill_name,
            severity="P1",
            status="update_available",
            summary=f"Vendored skill '{skill_name}' pinned at {pinned_commit[:12]} behind upstream {behind_label}",
            recommended_action=(
                "Inspect upstream diff, apply 7-day cooldown (0-day for CVE), "
                "re-verify license & studio security hardening before updating"
            ),
        )
    )
    return True


def _record_skill_check_failed(
    findings: list[dict[str, Any]],
    check_rec: dict[str, Any],
    *,
    skill_name: str,
    summary: str,
    recommended_action: str,
    err_reason: str | None = None,
) -> None:
    if err_reason is not None:
        check_rec["error"] = err_reason
    check_rec["comparison"] = "check_failed"
    findings.append(
        _skill_finding(
            skill_name,
            severity="P2",
            status="check_failed",
            summary=summary,
            recommended_action=recommended_action,
        )
    )


def audit_skills(
    root: Path,
    *,
    online: bool = False,
    workers: int = DEFAULT_WORKERS,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
    remote_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    skills_dir = root / ".agents/skills"
    if not skills_dir.is_dir():
        return {
            "skills_audited": 0,
            "role_skills": 0,
            "core_shared_skills": 0,
            "vendored_skills": 0,
            "updates_available": 0,
            "remote_checks_failed": 0,
            "skills": [],
            "findings": [
                {
                    "severity": "P0",
                    "surface": "skills",
                    "target": ".agents/skills",
                    "status": "missing_skills_dir",
                    "summary": "Missing .agents/skills directory",
                    "recommended_action": "Restore .agents/skills directory",
                }
            ],
        }

    manifest_by_upstream = _load_manifest_repo_commits(root)
    deprecated_model_re = _build_deprecated_model_pattern(root)
    profile_skills = {p.stem.replace("_", "-") for p in (root / ".gemini/agents").glob("*.md")}
    vendored_set = set(VENDORED_STUDIO_SKILLS)
    core_set = set(CORE_SHARED_STUDIO_SKILLS)

    entries: list[dict[str, Any]] = []
    urls_to_query: list[str] = []

    for sdir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        sname = sdir.name
        skill_md = sdir / "SKILL.md"
        if not skill_md.is_file():
            findings.append(
                {
                    "severity": "P0",
                    "surface": "skills",
                    "target": f".agents/skills/{sname}",
                    "status": "missing_skill_md",
                    "summary": f"Skill directory '{sname}' is missing SKILL.md",
                    "recommended_action": "Restore SKILL.md or remove orphan skill directory",
                }
            )
            continue

        raw_text = skill_md.read_text(encoding="utf-8", errors="replace")
        parsed = parse_frontmatter(raw_text)
        meta = parsed[0] if parsed else {}
        body = parsed[1] if parsed else raw_text
        meta_block = meta.get("metadata") if isinstance(meta.get("metadata"), dict) else {}
        notice_info = _extract_notice_metadata(sdir / "NOTICE.md")

        upstream_urls: list[str] = []
        seen_ukeys: set[str] = set()
        for candidate_url in (
            meta_block.get("upstream"),
            meta_block.get("guidelines_upstream"),
            notice_info.get("upstream"),
        ):
            if isinstance(candidate_url, str) and candidate_url.strip().startswith("https://"):
                norm_u = normalize_repo_url(candidate_url)
                ukey = _repo_url_key(norm_u)
                if ukey not in seen_ukeys:
                    seen_ukeys.add(ukey)
                    upstream_urls.append(norm_u)

        if sname in profile_skills:
            category = "role"
        elif sname in core_set:
            category = "core_shared"
        elif sname in vendored_set or upstream_urls or notice_info:
            category = "vendored"
        else:
            category = "other"

        raw_commit = str(meta_block.get("commit", "")).strip() or notice_info.get("pinned_commit") or ""
        pinned_commit: str | None = raw_commit.lower() if raw_commit else None
        commit_valid = bool(pinned_commit and GIT_SHA_RE.fullmatch(pinned_commit))
        pinned_version = str(meta_block.get("version", "")).strip() or None
        license_val = str(meta.get("license", "")).strip() or notice_info.get("license") or None
        has_license_file = any((sdir / fname).is_file() for fname in LICENSE_FILENAMES)
        lines_count = len(raw_text.splitlines())
        est_tokens = estimate_tokens(raw_text)

        entry: dict[str, Any] = {
            "name": sname,
            "category": category,
            "lines": lines_count,
            "estimated_tokens": est_tokens,
            "license": license_val,
            "has_license_file": has_license_file,
            "upstream_urls": upstream_urls,
            "upstream_subpath": notice_info.get("upstream_subpath"),
            "pinned_commit": pinned_commit if commit_valid else None,
            "pinned_version": pinned_version,
            "status": "local_ok",
            "remote_checks": [],
        }

        if pinned_commit and not commit_valid:
            entry["status"] = "invalid_commit_pin"
            findings.append(
                {
                    "severity": "P0",
                    "surface": "skills",
                    "target": f".agents/skills/{sname}",
                    "status": "invalid_commit_pin",
                    "summary": f"Skill '{sname}' declares invalid non-hex commit pin '{pinned_commit}'",
                    "recommended_action": "Replace metadata.commit / NOTICE.md Pinned Commit with a valid 40-char Git SHA",
                }
            )

        if category == "vendored":
            if not has_license_file:
                findings.append(
                    {
                        "severity": "P0",
                        "surface": "skills",
                        "target": f".agents/skills/{sname}",
                        "status": "missing_license_file",
                        "summary": f"Vendored skill '{sname}' is missing LICENSE / LICENSE.txt / LICENSE.md",
                        "recommended_action": "Preserve verbatim upstream LICENSE file inside skill directory",
                    }
                )
            if not upstream_urls:
                findings.append(
                    {
                        "severity": "P2",
                        "surface": "skills",
                        "target": f".agents/skills/{sname}",
                        "status": "missing_upstream_metadata",
                        "summary": f"Vendored skill '{sname}' lacks upstream repository URL in frontmatter or NOTICE.md",
                        "recommended_action": "Record metadata.upstream or NOTICE.md Upstream Repository for automated update checks",
                    }
                )
            if upstream_urls and not entry["pinned_commit"] and not pinned_version and entry["status"] == "local_ok":
                entry["status"] = "unpinned_upstream"
                if not online:
                    findings.append(
                        {
                            "severity": "P2",
                            "surface": "skills",
                            "target": f".agents/skills/{sname}",
                            "status": "unpinned_upstream",
                            "summary": f"Vendored skill '{sname}' records upstream {upstream_urls[0]} without a pinned commit SHA or semver version",
                            "recommended_action": "Record metadata.commit (40-char SHA) or NOTICE.md Pinned Commit when refreshing from upstream",
                        }
                    )
            if entry["pinned_commit"] and len(entry["pinned_commit"]) < 40:
                findings.append(
                    {
                        "severity": "P3",
                        "surface": "skills",
                        "target": f".agents/skills/{sname}",
                        "status": "short_commit_sha",
                        "summary": f"Vendored skill '{sname}' uses short commit SHA '{entry['pinned_commit']}' instead of full 40-char immutable SHA",
                        "recommended_action": "Expand pinned commit to full 40-char Git SHA on next refresh",
                    }
                )

        for up_url in upstream_urls:
            m_info = manifest_by_upstream.get(_repo_url_key(up_url))
            if m_info and entry["pinned_commit"] and m_info.get("commit"):
                if not _sha_matches(entry["pinned_commit"], m_info["commit"]):
                    entry["status"] = "manifest_skill_sha_mismatch"
                    findings.append(
                        {
                            "severity": "P1",
                            "surface": "skills",
                            "target": f".agents/skills/{sname}",
                            "status": "manifest_skill_sha_mismatch",
                            "summary": (
                                f"Vendored skill '{sname}' pinned at {entry['pinned_commit'][:12]} differs from "
                                f"{m_info['manifest']} '{m_info['id']}' ({m_info['commit'][:12]})"
                            ),
                            "recommended_action": "Re-vendor skill from updated submodule/upstream preserving security hardening and update NOTICE.md",
                        }
                    )
            if online:
                urls_to_query.append(up_url)

        if category == "role" and lines_count > DEFAULT_SKILL_MAX_LINES:
            findings.append(
                {
                    "severity": "P3",
                    "surface": "skills",
                    "target": f".agents/skills/{sname}/SKILL.md",
                    "status": "large_skill_playbook",
                    "summary": f"Role skill SKILL.md has {lines_count} lines (~{est_tokens} tokens); consider splitting deep reference material into references/",
                    "recommended_action": "Apply skill-creator progressive disclosure to keep SKILL.md concise",
                }
            )

        for ln_no, line in enumerate(body.splitlines(), start=1):
            if deprecated_model_re.search(line) and not GUARD_LINE_RE.search(line):
                findings.append(
                    {
                        "severity": "P1",
                        "surface": "skills",
                        "target": f".agents/skills/{sname}/SKILL.md:{ln_no}",
                        "status": "possible_deprecated_model_ref",
                        "summary": f"Possible non-guard reference to deprecated model in '{sname}' line {ln_no}",
                        "recommended_action": "Audit line and replace deprecated model references with current active defaults",
                    }
                )
                break

        entries.append(entry)

    updates_available = 0
    remote_checks_failed = 0

    if online and urls_to_query:
        remote_map = query_git_remotes_parallel(
            urls_to_query,
            workers=workers,
            timeout_s=timeout_s,
            mock_remotes=mock_remotes,
            cache=remote_cache,
        )
        for entry in entries:
            if not entry["upstream_urls"]:
                continue
            skill_has_update = False
            skill_check_failed = False
            for up_url in entry["upstream_urls"]:
                rinfo = remote_map.get(up_url)
                if rinfo is None:
                    continue
                selected_tag, selected_tag_sha = _select_skill_remote_tag(
                    rinfo, entry["name"], entry["pinned_version"]
                )
                check_rec: dict[str, Any] = {
                    "upstream": up_url,
                    "ok": rinfo["ok"],
                    "remote_head_sha": rinfo["head_sha"],
                    "latest_tag": selected_tag,
                    "latest_tag_sha": selected_tag_sha,
                    "error": rinfo["error"],
                    "comparison": "unknown",
                }
                if not rinfo["ok"]:
                    skill_check_failed = True
                    remote_checks_failed += 1
                    _record_skill_check_failed(
                        findings,
                        check_rec,
                        skill_name=entry["name"],
                        summary=f"Failed to query upstream {up_url}: {rinfo['error'] or 'remote query failed'}",
                        recommended_action="Retry with network access or check if upstream repository moved/archived",
                    )
                elif entry["status"] == "invalid_commit_pin":
                    check_rec["comparison"] = "invalid_commit_pin"
                elif entry["pinned_commit"] and rinfo["head_sha"]:
                    tag_note = f" (latest tag {selected_tag})" if selected_tag else ""
                    if _record_skill_commit_check(
                        findings,
                        check_rec,
                        skill_name=entry["name"],
                        pinned_commit=entry["pinned_commit"],
                        remote_sha=rinfo["head_sha"],
                        behind_label=f"{up_url} HEAD {rinfo['head_sha'][:12]}{tag_note}",
                    ):
                        skill_has_update = True
                elif entry["pinned_commit"] and selected_tag_sha:
                    if _record_skill_commit_check(
                        findings,
                        check_rec,
                        skill_name=entry["name"],
                        pinned_commit=entry["pinned_commit"],
                        remote_sha=selected_tag_sha,
                        behind_label=f"{up_url} tag {selected_tag or 'latest'} ({selected_tag_sha[:12]})",
                    ):
                        skill_has_update = True
                elif (
                    entry["pinned_version"]
                    and selected_tag
                    and compare_version_strings(entry["pinned_version"], selected_tag) is not None
                ):
                    cmp_res = compare_version_strings(entry["pinned_version"], selected_tag)
                    if cmp_res is not None and cmp_res < 0:
                        check_rec["comparison"] = "update_available"
                        skill_has_update = True
                        findings.append(
                            _skill_finding(
                                entry["name"],
                                severity="P1",
                                status="update_available",
                                summary=(
                                    f"Vendored skill '{entry['name']}' pinned at {_format_version_label(entry['pinned_version'])} "
                                    f"behind upstream {up_url} tag {selected_tag}"
                                ),
                                recommended_action="Review release changelog, re-verify MIT/Apache-2.0 license & security strips, and run studio unit tests",
                            )
                        )
                    else:
                        check_rec["comparison"] = "up_to_date"
                elif entry["pinned_commit"]:
                    err_reason = rinfo["error"] or "Remote returned no HEAD ref"
                    skill_check_failed = True
                    remote_checks_failed += 1
                    _record_skill_check_failed(
                        findings,
                        check_rec,
                        skill_name=entry["name"],
                        summary=f"Failed to verify pinned commit against upstream {up_url}: {err_reason}",
                        recommended_action="Retry with network access or verify upstream default branch/HEAD ref",
                        err_reason=err_reason,
                    )
                elif entry["pinned_version"] and rinfo["head_sha"]:
                    check_rec["comparison"] = "remote_head_only"
                    findings.append(
                        _skill_finding(
                            entry["name"],
                            severity="P2",
                            status="remote_head_only",
                            summary=(
                                f"Vendored skill '{entry['name']}' pins version '{entry['pinned_version']}', "
                                f"but upstream {up_url} has no matching version tags (HEAD {rinfo['head_sha'][:12]})"
                            ),
                            recommended_action="Pin metadata.commit SHA alongside metadata.version for exact upstream diffing",
                        )
                    )
                elif entry["pinned_version"]:
                    err_reason = rinfo["error"] or "Remote returned no HEAD ref"
                    skill_check_failed = True
                    remote_checks_failed += 1
                    _record_skill_check_failed(
                        findings,
                        check_rec,
                        skill_name=entry["name"],
                        summary=f"Failed to verify pinned version '{entry['pinned_version']}' against upstream {up_url}: {err_reason}",
                        recommended_action="Pin metadata.commit SHA or verify upstream tags and HEAD ref",
                        err_reason=err_reason,
                    )
                else:
                    check_rec["comparison"] = "unpinned_upstream"
                    detail_parts: list[str] = []
                    if rinfo["head_sha"]:
                        detail_parts.append(f"live HEAD {rinfo['head_sha'][:12]}")
                    if selected_tag:
                        detail_parts.append(f"latest tag {selected_tag}")
                    detail_suffix = f" ({', '.join(detail_parts)})" if detail_parts else ""
                    findings.append(
                        _skill_finding(
                            entry["name"],
                            severity="P2",
                            status="unpinned_upstream",
                            summary=f"Vendored skill '{entry['name']}' has unpinned upstream {up_url}{detail_suffix}",
                            recommended_action="Inspect upstream diff, re-verify license & studio hardening, and pin full 40-char metadata.commit SHA",
                        )
                    )
                entry["remote_checks"].append(check_rec)

            preserve_local_error = entry["status"] in ("manifest_skill_sha_mismatch", "invalid_commit_pin")
            if skill_has_update and not preserve_local_error:
                entry["status"] = "update_available"
                updates_available += 1
            elif skill_has_update:
                updates_available += 1
            elif skill_check_failed and entry["status"] == "local_ok":
                entry["status"] = "check_failed"
            elif (
                not preserve_local_error
                and entry["remote_checks"]
                and all(c["comparison"] == "up_to_date" for c in entry["remote_checks"])
            ):
                entry["status"] = "up_to_date"
            elif (
                not preserve_local_error
                and entry["remote_checks"]
                and any(c["comparison"] == "remote_head_only" for c in entry["remote_checks"])
            ):
                entry["status"] = "remote_head_only"

    return {
        "skills_audited": len(entries),
        "role_skills": sum(1 for e in entries if e["category"] == "role"),
        "core_shared_skills": sum(1 for e in entries if e["category"] == "core_shared"),
        "vendored_skills": sum(1 for e in entries if e["category"] == "vendored"),
        "updates_available": updates_available,
        "remote_checks_failed": remote_checks_failed,
        "skills": entries,
        "findings": findings,
    }


def _check_local_submodule_working_tree(root: Path, local_path: str, expected_sha: str) -> dict[str, Any]:
    sub_dir = root / local_path
    if not sub_dir.is_dir() or not (sub_dir / ".git").exists():
        return {"initialized": False, "checked_out_sha": None, "matches_manifest": None, "dirty": False}
    try:
        head_proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=sub_dir,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            stdin=subprocess.DEVNULL,
        )
        stat_proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=sub_dir,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return {"initialized": True, "checked_out_sha": None, "matches_manifest": False, "dirty": False}
    checked_sha = head_proc.stdout.strip().lower() if head_proc.returncode == 0 and head_proc.stdout.strip() else None
    dirty = bool(stat_proc.stdout.strip()) if stat_proc.returncode == 0 else False
    return {
        "initialized": True,
        "checked_out_sha": checked_sha,
        "matches_manifest": _sha_matches(expected_sha, checked_sha) if checked_sha else False,
        "dirty": dirty,
    }


def audit_linked_repos(
    root: Path,
    *,
    online: bool = False,
    workers: int = DEFAULT_WORKERS,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
    remote_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    manifest_specs = (
        ("tools/3d-pipeline/manifest.json", "tools/3d-pipeline"),
        ("tools/gamedev-ecosystem/manifest.json", "tools/gamedev-ecosystem"),
    )
    all_gitmodules = _parse_gitmodules(root / ".gitmodules")
    gitlinks_all = _read_gitlink_commits(root, "tools")

    repos: list[dict[str, Any]] = []
    builtin_plugins: list[dict[str, Any]] = []
    seen_submodule_paths: set[str] = set()
    urls_to_query: list[str] = []

    for manifest_rel, _ in manifest_specs:
        mpath = root / manifest_rel
        if not mpath.is_file():
            continue
        try:
            doc = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            findings.append(
                {
                    "severity": "P0",
                    "surface": "repos",
                    "target": manifest_rel,
                    "status": "invalid_manifest",
                    "summary": f"Failed to parse {manifest_rel}: {exc}",
                    "recommended_action": "Fix JSON syntax in tool manifest",
                }
            )
            continue

        for plugin in doc.get("engine_builtin_plugins") or []:
            if isinstance(plugin, dict):
                builtin_plugins.append(
                    {
                        "id": str(plugin.get("id", "")).strip(),
                        "engine": str(plugin.get("engine", "")).strip(),
                        "status": str(plugin.get("status", "")).strip(),
                        "spdx_license": str(plugin.get("spdx_license", "")).strip(),
                    }
                )

        for entry in doc.get("repositories") or []:
            if not isinstance(entry, dict):
                continue
            rid = str(entry.get("id", "")).strip()
            upstream = str(entry.get("upstream", "")).strip()
            norm_up = normalize_repo_url(upstream)
            clone_mode = str(entry.get("clone_mode", "")).strip()
            local_path = entry.get("local_path")
            norm_lp = _norm_repo_relpath(local_path) if isinstance(local_path, str) and local_path.strip() else None
            raw_commit = str(entry.get("commit", "")).strip().lower()
            commit_valid = bool(raw_commit and GIT_SHA_RE.fullmatch(raw_commit))
            pinned_commit = raw_commit if commit_valid else None
            spdx_license = str(entry.get("spdx_license", "")).strip()
            license_risk = classify_license_risk(spdx_license, clone_mode)

            gitlink_sha: str | None = None
            local_status = "non_submodule_pinned"
            wt_info: dict[str, Any] | None = None

            if not commit_valid:
                local_status = "invalid_or_missing_commit"
                findings.append(
                    {
                        "severity": "P0",
                        "surface": "repos",
                        "target": f"{manifest_rel}:{rid or 'unknown'}",
                        "status": "invalid_or_missing_commit",
                        "summary": f"Repository '{rid or 'unknown'}' in {manifest_rel} has missing or invalid commit SHA {raw_commit!r}",
                        "recommended_action": "Pin a valid full 40-char Git commit SHA in the tool manifest",
                    }
                )

            if clone_mode == "git_submodule" and norm_lp:
                seen_submodule_paths.add(norm_lp)
                if norm_lp not in all_gitmodules:
                    local_status = "missing_gitmodule"
                    findings.append(
                        {
                            "severity": "P0",
                            "surface": "repos",
                            "target": f"{manifest_rel}:{rid}",
                            "status": "missing_gitmodule",
                            "summary": f"Submodule '{norm_lp}' declared in {manifest_rel} is missing from .gitmodules",
                            "recommended_action": "Synchronize .gitmodules with manifest",
                        }
                    )
                elif _repo_url_key(all_gitmodules[norm_lp]) != _repo_url_key(norm_up):
                    local_status = "url_mismatch"
                    findings.append(
                        {
                            "severity": "P0",
                            "surface": "repos",
                            "target": f"{manifest_rel}:{rid}",
                            "status": "url_mismatch",
                            "summary": f"Submodule '{norm_lp}' URL mismatch (.gitmodules vs {manifest_rel})",
                            "recommended_action": "Align .gitmodules URL with manifest upstream",
                        }
                    )
                elif local_status != "invalid_or_missing_commit":
                    local_status = "aligned"

                if gitlinks_all is not None:
                    gitlink_sha = gitlinks_all.get(norm_lp)
                    if gitlink_sha is None:
                        local_status = "missing_gitlink"
                        findings.append(
                            {
                                "severity": "P0",
                                "surface": "repos",
                                "target": norm_lp,
                                "status": "missing_gitlink",
                                "summary": f"Submodule '{norm_lp}' is missing its 160000 Git gitlink in the index",
                                "recommended_action": "Register gitlink commit for submodule",
                            }
                        )
                    elif pinned_commit and not _sha_matches(pinned_commit, gitlink_sha):
                        local_status = "gitlink_mismatch"
                        findings.append(
                            {
                                "severity": "P0",
                                "surface": "repos",
                                "target": norm_lp,
                                "status": "gitlink_mismatch",
                                "summary": f"Gitlink SHA ({gitlink_sha[:12]}) differs from {manifest_rel} commit ({pinned_commit[:12]})",
                                "recommended_action": "Update manifest commit SHA and gitlink atomically together",
                            }
                        )
                if pinned_commit:
                    wt_info = _check_local_submodule_working_tree(root, norm_lp, pinned_commit)
                    if wt_info.get("initialized"):
                        if wt_info.get("dirty"):
                            findings.append(
                                {
                                    "severity": "P2",
                                    "surface": "repos",
                                    "target": norm_lp,
                                    "status": "dirty_submodule_worktree",
                                    "summary": f"Initialized submodule working tree '{norm_lp}' has uncommitted changes",
                                    "recommended_action": "Inspect or clean local submodule changes before updating",
                                }
                            )
                        if wt_info.get("checked_out_sha") is None:
                            findings.append(
                                {
                                    "severity": "P1",
                                    "surface": "repos",
                                    "target": norm_lp,
                                    "status": "broken_submodule_worktree",
                                    "summary": f"Initialized submodule '{norm_lp}' has unreadable HEAD commit",
                                    "recommended_action": "Repair submodule via git submodule update --init --force",
                                }
                            )
                        elif not wt_info.get("matches_manifest"):
                            findings.append(
                                {
                                    "severity": "P2",
                                    "surface": "repos",
                                    "target": norm_lp,
                                    "status": "uncommitted_submodule_checkout",
                                    "summary": f"Submodule '{norm_lp}' checkout ({wt_info['checked_out_sha'][:12]}) differs from pinned manifest ({pinned_commit[:12]})",
                                    "recommended_action": "Run git submodule update --init --depth 1 or commit manifest + gitlink bump",
                                }
                            )

            if pinned_commit and len(pinned_commit) < 40:
                findings.append(
                    {
                        "severity": "P3",
                        "surface": "repos",
                        "target": f"{manifest_rel}:{rid}",
                        "status": "short_commit_sha",
                        "summary": f"Repository '{rid}' uses short SHA '{pinned_commit}' instead of full 40-char immutable SHA",
                        "recommended_action": "Expand pinned commit to full 40-char Git SHA on next refresh",
                    }
                )

            if online and norm_up.startswith("https://"):
                urls_to_query.append(norm_up)

            repos.append(
                {
                    "id": rid,
                    "manifest": manifest_rel,
                    "category": str(entry.get("category", "")).strip(),
                    "upstream": norm_up,
                    "clone_mode": clone_mode,
                    "local_path": norm_lp,
                    "spdx_license": spdx_license,
                    "license_risk": license_risk,
                    "pinned_commit": pinned_commit,
                    "gitlink_commit": gitlink_sha,
                    "local_status": local_status,
                    "working_tree": wt_info,
                    "remote_status": "not_checked",
                    "remote_head_sha": None,
                    "latest_tag": None,
                    "remote_error": None,
                }
            )

    for gm_path in sorted(all_gitmodules):
        if gm_path not in seen_submodule_paths:
            findings.append(
                {
                    "severity": "P0",
                    "surface": "repos",
                    "target": gm_path,
                    "status": "undeclared_gitmodule",
                    "summary": f"Submodule '{gm_path}' in .gitmodules is not declared in tools/*/manifest.json",
                    "recommended_action": "Register submodule in tools/3d-pipeline/manifest.json or tools/gamedev-ecosystem/manifest.json",
                }
            )

    updates_available = 0
    remote_checks_failed = 0

    if online and urls_to_query:
        remote_map = query_git_remotes_parallel(
            urls_to_query,
            workers=workers,
            timeout_s=timeout_s,
            mock_remotes=mock_remotes,
            cache=remote_cache,
        )
        for repo in repos:
            rinfo = remote_map.get(repo["upstream"])
            if rinfo is None:
                continue
            repo["remote_head_sha"] = rinfo["head_sha"]
            repo["latest_tag"] = rinfo["latest_tag"]
            if not rinfo["ok"] or not rinfo["head_sha"]:
                err_reason = rinfo["error"] or "Remote returned no HEAD ref"
                repo["remote_error"] = err_reason
                repo["remote_status"] = "check_failed"
                remote_checks_failed += 1
                findings.append(
                    {
                        "severity": "P2",
                        "surface": "repos",
                        "target": repo["id"],
                        "status": "check_failed",
                        "summary": f"Failed to reach upstream {repo['upstream']}: {err_reason}",
                        "recommended_action": "Verify upstream URL availability or archive status",
                    }
                )
            elif not repo["pinned_commit"]:
                repo["remote_status"] = "invalid_or_missing_commit"
            elif _sha_matches(repo["pinned_commit"], rinfo["head_sha"]):
                repo["remote_status"] = "up_to_date"
            else:
                repo["remote_status"] = "update_available"
                updates_available += 1
                is_high_priority = repo["category"] in {
                    "agent_skills",
                    "mcp_bridges",
                    "mcp_and_dev",
                    "ci_and_testing",
                }
                sev = "P1" if is_high_priority else "P2"
                extra_guard = ""
                if repo["license_risk"] == "mixed_license_selective":
                    extra_guard = " [MIXED-LICENSE: audit Apache-2.0 folders only]"
                elif repo["license_risk"] == "copyleft_authoring_only":
                    extra_guard = " [COPYLEFT: keep strictly outside game/]"
                elif repo["license_risk"] == "regional_or_custom":
                    extra_guard = " [CUSTOM/REGIONAL LICENSE: re-verify legal boundary]"
                findings.append(
                    {
                        "severity": sev,
                        "surface": "repos",
                        "target": repo["id"],
                        "status": "update_available",
                        "summary": (
                            f"Repo '{repo['id']}' pinned at {repo['pinned_commit'][:12]} "
                            f"behind upstream HEAD {rinfo['head_sha'][:12]}"
                            + (f" (latest tag {rinfo['latest_tag']})" if rinfo["latest_tag"] else "")
                            + extra_guard
                        ),
                        "recommended_action": (
                            f"Inspect upstream diff (enforce >=7d cooldown unless CVE), verify {repo['spdx_license']} license unchanged, "
                            f"update gitlink + {repo['manifest']}"
                        ),
                    }
                )

    return {
        "linked_repos_audited": len(repos),
        "builtin_plugins_audited": len(builtin_plugins),
        "updates_available": updates_available,
        "remote_checks_failed": remote_checks_failed,
        "repositories": repos,
        "engine_builtin_plugins": builtin_plugins,
        "findings": findings,
    }


def _parse_python_req_spec(spec: str) -> dict[str, Any]:
    cleaned = spec.split(";", 1)[0].strip()
    if cleaned.startswith(("git+", "http://", "https://")):
        return {"source": "custom", "package": cleaned, "pinned_version": None, "floating": True}
    m = PY_REQ_RE.match(cleaned)
    if not m:
        return {"source": "pypi", "package": cleaned, "pinned_version": None, "floating": True}
    pkg_name = m.group(1)
    constraint = m.group(2).strip()
    if constraint.startswith("==") and not constraint.startswith("==="):
        ver = constraint[2:].split(",", 1)[0].strip()
        is_exact = bool(ver) and "*" not in ver
        return {"source": "pypi", "package": pkg_name, "pinned_version": ver or None, "floating": not is_exact}
    if constraint:
        return {"source": "pypi", "package": pkg_name, "pinned_version": constraint, "floating": True}
    return {"source": "pypi", "package": pkg_name, "pinned_version": None, "floating": True}


def _split_npm_spec(spec: str) -> tuple[str, str | None]:
    if spec.startswith("@"):
        slash = spec.find("/")
        if slash == -1:
            return spec, None
        at_idx = spec.find("@", slash + 1)
        if at_idx == -1:
            return spec, None
        return spec[:at_idx], spec[at_idx + 1 :]
    if "@" in spec:
        name, ver = spec.split("@", 1)
        return name, ver
    return spec, None


def _parse_mcp_server_package(command: str, args: list[Any]) -> dict[str, Any]:
    str_args = [str(a) for a in args if isinstance(a, str)]
    cmd_stem = Path(command.strip()).name.lower()
    for suffix in (".cmd", ".exe", ".bat", ".sh"):
        if cmd_stem.endswith(suffix):
            cmd_stem = cmd_stem[: -len(suffix)]
            break

    from_val: str | None = None
    for idx, tok in enumerate(str_args):
        if tok == "--from" and idx + 1 < len(str_args):
            from_val = str_args[idx + 1].strip()
            break
        if tok.startswith("--from="):
            from_val = tok[len("--from=") :].strip()
            break

    if from_val:
        norm_from = _norm_repo_relpath(from_val)
        if norm_from.startswith("tools/"):
            return {
                "source": "local_submodule",
                "package": norm_from,
                "pinned_version": "submodule_sha",
                "floating": False,
            }
        if cmd_stem == "uvx":
            return _parse_python_req_spec(from_val)

    if cmd_stem == "npx":
        pkg_spec: str | None = None
        skip_next = False
        for idx, tok in enumerate(str_args):
            if skip_next:
                skip_next = False
                continue
            if tok in ("-p", "--package") and idx + 1 < len(str_args):
                pkg_spec = str_args[idx + 1].strip()
                break
            if tok.startswith("--package="):
                pkg_spec = tok[len("--package=") :].strip()
                break
            if tok in ("--registry", "--cache", "--userconfig", "-c", "--call"):
                skip_next = True
                continue
            if tok.startswith("-"):
                continue
            pkg_spec = tok.strip()
            break
        if pkg_spec:
            pkg_name, version_spec = _split_npm_spec(pkg_spec)
            is_exact = (
                bool(version_spec)
                and not version_spec.startswith(("^", "~", ">", "<", "="))
                and parse_semver_tuple(version_spec) is not None
            )
            return {
                "source": "npm",
                "package": pkg_name,
                "pinned_version": version_spec,
                "floating": not is_exact,
            }

    if cmd_stem == "uvx":
        skip_next = False
        for tok in str_args:
            if skip_next:
                skip_next = False
                continue
            if tok in ("--from", "--with", "--python", "--index-url", "--extra-index-url", "--find-links", "-w", "-p"):
                skip_next = True
                continue
            if tok.startswith("-"):
                continue
            return _parse_python_req_spec(tok)

    return {"source": "custom", "package": command, "pinned_version": None, "floating": False}


def _extract_comment_tag_token(comment: str | None) -> str | None:
    if not comment:
        return None
    text = comment.strip()
    if not text:
        return None
    m_ratchet = RATCHET_TAG_RE.search(text)
    if m_ratchet:
        return m_ratchet.group("tag").rstrip(".")
    m_url = RELEASE_URL_TAG_RE.search(text)
    if m_url:
        return m_url.group("tag").rstrip(".")
    cleaned = BARE_URL_RE.sub("", text).strip()
    if not cleaned:
        return None
    m_lead_sv = LEADING_SEMVER_COMMENT_TAG_RE.match(cleaned)
    if m_lead_sv:
        return m_lead_sv.group("tag")
    m_lead = LEADING_COMMENT_TAG_RE.match(cleaned)
    if m_lead:
        tok = m_lead.group("tag")
        if re.fullmatch(r"[vV]?\d{4}(?:[.-]\d{2}(?:[.-]\d{2})?|\d{2}(?:\d{2})?)", tok):
            if _parse_calver_tag(tok) is None:
                return None
        return tok
    m_sv = SEMVER_COMMENT_TAG_RE.search(cleaned)
    if m_sv:
        return m_sv.group("tag")
    return None


def _lookup_tag_sha(tag_shas: dict[str, str], tag_token: str) -> str | None:
    if not tag_shas or not tag_token:
        return None
    if tag_token in tag_shas:
        return tag_shas[tag_token]
    alt = tag_token[1:] if tag_token.lower().startswith("v") else f"v{tag_token}"
    if alt in tag_shas:
        return tag_shas[alt]
    lower_targets = {tag_token.lower(), alt.lower()}
    for k, v in tag_shas.items():
        if k.lower() in lower_targets:
            return v
    return None


def _strip_yaml_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if in_double and ch == "\\":
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx]
    return line


def _unquote_yaml_scalar(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        if s[0] == "'":
            return s[1:-1].replace("''", "'")
        return s[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return s


def _iter_yaml_non_block_lines(text: str) -> list[tuple[int, str, str]]:
    out: list[tuple[int, str, str]] = []
    block_parent_indent: int | None = None
    for ln_no, raw_line in enumerate(text.splitlines(), start=1):
        if block_parent_indent is not None:
            if not raw_line.strip():
                continue
            raw_indent = len(raw_line) - len(raw_line.lstrip(" \t"))
            if raw_indent > block_parent_indent:
                continue
            block_parent_indent = None
        cleaned = _strip_yaml_comment(raw_line)
        if not cleaned.strip():
            continue
        out.append((ln_no, raw_line, cleaned))
        m_kb = YAML_KEY_BLOCK_SCALAR_RE.match(cleaned)
        if m_kb:
            block_parent_indent = len(m_kb.group("lead")) + len(m_kb.group("dash") or "")
            continue
        m_sb = YAML_SEQ_BLOCK_SCALAR_RE.match(cleaned)
        if m_sb:
            block_parent_indent = len(m_sb.group("lead"))
    return out


def _extract_workflow_command_lines(workflow_text: str) -> list[str]:
    commands: list[str] = []
    block_parent_indent: int | None = None
    block_is_cmd = False
    block_is_folded = False
    block_folded_open = False
    cmd_list_indent: int | None = None

    def append_cmd(line: str, *, fold_into_prev: bool = False) -> None:
        if commands and commands[-1].endswith("\\"):
            commands[-1] = commands[-1][:-1].rstrip() + " " + line
        elif fold_into_prev and commands:
            commands[-1] = commands[-1] + " " + line
        else:
            commands.append(line)

    for raw_line in workflow_text.splitlines():
        if block_parent_indent is not None:
            if not raw_line.strip():
                block_folded_open = False
                continue
            raw_indent = len(raw_line) - len(raw_line.lstrip(" \t"))
            if raw_indent > block_parent_indent:
                if block_is_cmd:
                    cleaned_cmd = _strip_yaml_comment(raw_line).strip()
                    if cleaned_cmd:
                        append_cmd(cleaned_cmd, fold_into_prev=block_is_folded and block_folded_open)
                        block_folded_open = block_is_folded
                continue
            block_parent_indent = None
            block_is_cmd = False
            block_is_folded = False
            block_folded_open = False

        cleaned = _strip_yaml_comment(raw_line)
        stripped = cleaned.strip()
        if not stripped:
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" \t"))

        if cmd_list_indent is not None:
            if indent < cmd_list_indent or (indent == cmd_list_indent and not stripped.startswith("-")):
                cmd_list_indent = None

        m_kb = YAML_KEY_BLOCK_SCALAR_RE.match(cleaned)
        if m_kb:
            key = m_kb.group("key").strip("'\"")
            block_parent_indent = len(m_kb.group("lead")) + len(m_kb.group("dash") or "")
            block_is_cmd = key in ("run", "script", "before_script", "after_script")
            block_is_folded = ">" in cleaned.rsplit(":", 1)[1]
            block_folded_open = False
            cmd_list_indent = None
            continue

        m_sb = YAML_SEQ_BLOCK_SCALAR_RE.match(cleaned)
        if m_sb:
            block_parent_indent = len(m_sb.group("lead"))
            block_is_cmd = cmd_list_indent is not None
            block_is_folded = ">" in stripped[1:]
            block_folded_open = False
            continue

        m_ck = YAML_CMD_KEY_RE.match(cleaned)
        if m_ck:
            rest = m_ck.group("rest").strip()
            if not rest:
                cmd_list_indent = len(m_ck.group("lead")) + len(m_ck.group("dash") or "")
            elif rest.startswith("[") and rest.endswith("]"):
                for part in rest[1:-1].split(","):
                    item = _unquote_yaml_scalar(part)
                    if item:
                        commands.append(item)
                cmd_list_indent = None
            else:
                item = _unquote_yaml_scalar(rest)
                if item:
                    commands.append(item)
                cmd_list_indent = None
            continue

        if cmd_list_indent is not None:
            if stripped.startswith("- ") or stripped == "-":
                item = _unquote_yaml_scalar(stripped[1:].strip())
                if item:
                    commands.append(item)
            elif indent > cmd_list_indent:
                append_cmd(stripped, fold_into_prev=True)
    return commands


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


def _workflow_invokes_script(workflow_text: str, script_rel: str) -> bool:
    for cmd_line in _extract_workflow_command_lines(workflow_text):
        for seg_tokens in _split_shell_segments(cmd_line):
            if _segment_invokes_script(seg_tokens, script_rel):
                return True
    return False


def _resolve_yaml_image_scalar(raw_val: str, anchors: dict[str, str]) -> str | None:
    cleaned = raw_val.strip()
    if not cleaned:
        return None
    m_alias = YAML_ALIAS_RE.fullmatch(cleaned)
    if m_alias:
        return anchors.get(m_alias.group("alias"))
    val = _unquote_yaml_scalar(cleaned).strip()
    if not val or val.lower() in ("null", "~", "none"):
        return None
    return val


def _extract_gitlab_ci_images(gitlab_text: str) -> list[tuple[int, str]]:
    images: list[tuple[int, str]] = []
    anchors: dict[str, str] = {}
    in_image_indent: int | None = None
    pending_image_anchor: str | None = None

    for ln_no, _, cleaned in _iter_yaml_non_block_lines(gitlab_text):
        indent = len(cleaned) - len(cleaned.lstrip(" \t"))
        if in_image_indent is not None:
            if indent <= in_image_indent:
                in_image_indent = None
                pending_image_anchor = None
            else:
                m_name = GITLAB_IMAGE_NAME_RE.match(cleaned)
                if m_name:
                    val = _resolve_yaml_image_scalar(m_name.group("val"), anchors)
                    if val:
                        if pending_image_anchor:
                            anchors[pending_image_anchor] = val
                        images.append((ln_no, val))
                    in_image_indent = None
                    pending_image_anchor = None
                continue

        m_img = GITLAB_IMAGE_LINE_RE.match(cleaned)
        if not m_img:
            m_gen = YAML_GENERIC_ANCHOR_RE.match(cleaned)
            if m_gen:
                gen_val = m_gen.group("val").strip()
                if not gen_val.startswith(("{", "[")):
                    resolved = _resolve_yaml_image_scalar(gen_val, anchors)
                    if resolved:
                        anchors[m_gen.group("anchor")] = resolved
            continue

        rest = m_img.group("rest").strip()
        anchor_name: str | None = None
        m_anc = YAML_ANCHOR_PREFIX_RE.match(rest)
        if m_anc:
            anchor_name = m_anc.group("anchor")
            rest = (m_anc.group("rest") or "").strip()

        if not rest:
            in_image_indent = len(m_img.group("indent"))
            pending_image_anchor = anchor_name
            continue

        if rest.startswith("{"):
            m_inline = GITLAB_INLINE_IMAGE_NAME_RE.search(rest)
            if m_inline:
                val = _resolve_yaml_image_scalar(m_inline.group("val"), anchors)
                if val:
                    if anchor_name:
                        anchors[anchor_name] = val
                    images.append((ln_no, val))
            continue

        val = _resolve_yaml_image_scalar(rest, anchors)
        if val:
            if anchor_name:
                anchors[anchor_name] = val
            images.append((ln_no, val))
    return images


def _is_unpinned_docker_image(image_ref: str) -> tuple[bool, str]:
    ref = image_ref.strip()
    if not ref:
        return False, ""
    if "@sha256:" in ref.lower():
        name_part, digest = ref.lower().rsplit("@sha256:", 1)
        if not name_part.strip():
            return True, "missing image name before digest"
        if DOCKER_DIGEST_RE.fullmatch(digest):
            return False, ""
        return True, "invalid sha256 digest"
    last_slash = ref.rfind("/")
    last_colon = ref.rfind(":")
    if last_colon > last_slash:
        tag = ref[last_colon + 1 :].strip()
        if not tag:
            return True, "empty tag"
        if tag.lower() == "latest":
            return True, "uses mutable ':latest' tag"
        return False, ""
    if ref.startswith("$") and "/" not in ref:
        return False, ""
    return True, "missing explicit image tag (defaults to ':latest')"


def _audit_gitlab_ci(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    gitlab_path = root / ".gitlab-ci.yml"
    studio_ci_path = root / ".github/workflows/studio-ci.yml"
    findings: list[dict[str, Any]] = []
    if not gitlab_path.is_file():
        return {
            "present": False,
            "images": [],
            "parity_checked_against": None,
            "missing_in_gitlab": [],
            "missing_in_github": [],
        }, findings

    gitlab_text = gitlab_path.read_text(encoding="utf-8", errors="replace")
    images_report: list[dict[str, Any]] = []
    for ln_no, img_ref in _extract_gitlab_ci_images(gitlab_text):
        unpinned, reason = _is_unpinned_docker_image(img_ref)
        images_report.append(
            {
                "line": ln_no,
                "image": img_ref,
                "pinned": not unpinned,
                "reason": reason or None,
            }
        )
        if unpinned:
            findings.append(
                {
                    "severity": "P2",
                    "surface": "ci",
                    "target": f".gitlab-ci.yml:{ln_no}",
                    "status": "unpinned_ci_image",
                    "summary": f"GitLab CI Docker image '{img_ref}' is unpinned ({reason})",
                    "recommended_action": "Pin GitLab CI container image to an explicit version tag (e.g. python:3.12-slim) or immutable @sha256 digest",
                }
            )

    missing_in_gitlab: list[str] = []
    missing_in_github: list[str] = []
    parity_target: str | None = None
    if studio_ci_path.is_file():
        parity_target = ".github/workflows/studio-ci.yml"
        gh_text = studio_ci_path.read_text(encoding="utf-8", errors="replace")
        gh_scripts = {s for s in CORE_CI_VALIDATION_SCRIPTS if _workflow_invokes_script(gh_text, s)}
        gl_scripts = {s for s in CORE_CI_VALIDATION_SCRIPTS if _workflow_invokes_script(gitlab_text, s)}
        missing_in_gitlab = sorted(gh_scripts - gl_scripts)
        missing_in_github = sorted(gl_scripts - gh_scripts)
        if missing_in_gitlab:
            findings.append(
                {
                    "severity": "P1",
                    "surface": "ci",
                    "target": ".gitlab-ci.yml",
                    "status": "ci_workflow_parity_drift",
                    "summary": (
                        ".gitlab-ci.yml is missing core governance validation script(s) present in "
                        f".github/workflows/studio-ci.yml: {', '.join(missing_in_gitlab)}"
                    ),
                    "recommended_action": "Align .gitlab-ci.yml validation steps with .github/workflows/studio-ci.yml",
                }
            )
        if missing_in_github:
            findings.append(
                {
                    "severity": "P1",
                    "surface": "ci",
                    "target": ".github/workflows/studio-ci.yml",
                    "status": "ci_workflow_parity_drift",
                    "summary": (
                        ".github/workflows/studio-ci.yml is missing core governance validation script(s) present in "
                        f".gitlab-ci.yml: {', '.join(missing_in_github)}"
                    ),
                    "recommended_action": "Align .github/workflows/studio-ci.yml validation steps with .gitlab-ci.yml",
                }
            )

    return {
        "present": True,
        "images": images_report,
        "parity_checked_against": parity_target,
        "missing_in_gitlab": missing_in_gitlab,
        "missing_in_github": missing_in_github,
    }, findings


def _apply_mcp_registry_result(
    rec: dict[str, Any],
    registry_results: dict[str, dict[str, Any]],
    findings: list[dict[str, Any]],
) -> tuple[int, int]:
    source = rec["source"]
    if source not in ("npm", "pypi"):
        return 0, 0
    pkg = rec["package"]
    target = f"{source}:{pkg}"
    res = registry_results.get(target, {"ok": False, "latest_version": None, "error": "missing result"})
    if not res["ok"]:
        rec["status"] = "check_failed"
        registry_label = "npm registry" if source == "npm" else "PyPI"
        registry_host = "npmjs.org" if source == "npm" else "pypi.org"
        findings.append(
            {
                "severity": "P2",
                "surface": "mcp",
                "target": target,
                "status": "check_failed",
                "summary": f"Failed to query {registry_label} for '{pkg}': {res['error']}",
                "recommended_action": f"Verify package availability on {registry_host}",
            }
        )
        return 0, 1

    rec["latest_version"] = res["latest_version"]
    if source == "npm" and res.get("deprecated"):
        rec["status"] = "deprecated_package"
        findings.append(
            {
                "severity": "P0",
                "surface": "mcp",
                "target": target,
                "status": "deprecated_package",
                "summary": f"MCP npm package '{pkg}' is deprecated: {res['deprecated']}",
                "recommended_action": "Migrate MCP server configuration in .gemini/settings.json to maintained replacement",
            }
        )
        return 0, 0

    if source == "pypi" and res.get("yanked"):
        rec["status"] = "yanked_package"
        findings.append(
            {
                "severity": "P0",
                "surface": "mcp",
                "target": target,
                "status": "yanked_package",
                "summary": f"MCP PyPI package '{pkg}' latest release is yanked",
                "recommended_action": "Pin a verified non-yanked release or switch to local submodule MCP bridge",
            }
        )
        return 0, 0

    if rec["floating"]:
        findings.append(
            {
                "severity": "P2",
                "surface": "mcp",
                "target": f".gemini/settings.json:{rec['server']}",
                "status": "floating_version",
                "summary": (
                    f"MCP server '{rec['server']}' uses floating {source} package '{pkg}'"
                    + (f" ({rec['pinned_version']})" if rec["pinned_version"] else "")
                    + (f" (registry latest: {res['latest_version']})" if res["latest_version"] else "")
                ),
                "recommended_action": "Smoke-test MCP handshake and consider pinning exact version",
            }
        )
        return 0, 0

    if rec["pinned_version"] and res["latest_version"]:
        cmp_v = compare_semver_strings(rec["pinned_version"], res["latest_version"])
        if cmp_v is not None and cmp_v < 0:
            rec["status"] = "update_available"
            pkg_label = "npm" if source == "npm" else "PyPI"
            update_action = (
                "Test new MCP package handshake and tool-schema size before bumping"
                if source == "npm"
                else "Test new MCP package handshake before bumping"
            )
            findings.append(
                {
                    "severity": "P2",
                    "surface": "mcp",
                    "target": target,
                    "status": "update_available",
                    "summary": f"MCP {pkg_label} package '{pkg}' pinned at {rec['pinned_version']} behind {res['latest_version']}",
                    "recommended_action": update_action,
                }
            )
            return 1, 0
        if cmp_v is not None:
            rec["status"] = "up_to_date"
    return 0, 0


def audit_mcp_and_ci(
    root: Path,
    *,
    online: bool = False,
    workers: int = DEFAULT_WORKERS,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
    include_mcp: bool = True,
    include_ci: bool = True,
    remote_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    mcp_servers: list[dict[str, Any]] = []
    ci_actions: list[dict[str, Any]] = []
    gitlab_ci_audit: dict[str, Any] | None = None
    updates_available = 0
    remote_checks_failed = 0

    if include_mcp:
        loaded_servers, parse_errs = load_all_mcp_servers(root)
        for rel_src, exc_msg in parse_errs:
            findings.append(
                {
                    "severity": "P0", "surface": "mcp", "target": rel_src,
                    "status": "invalid_json", "summary": f"Invalid {rel_src}: {exc_msg}",
                    "recommended_action": f"Fix JSON syntax in {rel_src}",
                }
            )
        for sname, meta in sorted(loaded_servers.items()):
            scfg, rel_src, cmd = meta["config"], meta["source"], meta["command"]
            args = scfg.get("args") if isinstance(scfg.get("args"), list) else []
            parsed_pkg = _parse_mcp_server_package(cmd, args)
            rec: dict[str, Any] = {
                "server": sname, "config_source": rel_src, "command": cmd,
                "source": parsed_pkg["source"], "package": parsed_pkg["package"],
                "pinned_version": parsed_pkg["pinned_version"], "floating": parsed_pkg["floating"],
                "latest_version": None, "status": "local_ok",
            }
            if parsed_pkg["floating"]:
                rec["status"] = "floating_version"
                if not online:
                    findings.append(
                        {
                            "severity": "P2", "surface": "mcp", "target": f"{rel_src}:{sname}",
                            "status": "floating_version",
                            "summary": f"MCP server '{sname}' uses unpinned/floating {parsed_pkg['source']} package '{parsed_pkg['package']}'",
                            "recommended_action": "Verify registry latest version and consider pinning exact version after smoke-testing MCP handshake",
                        }
                    )
            mcp_servers.append(rec)

        if online and mcp_servers:
            registry_targets = [rec for rec in mcp_servers if rec["source"] in ("npm", "pypi")]
            registry_results: dict[str, dict[str, Any]] = {}
            if registry_targets:
                max_w = max(1, min(workers, len(registry_targets)))
                with ThreadPoolExecutor(max_workers=max_w) as pool:
                    futs = {}
                    seen_keys: set[str] = set()
                    for rec in registry_targets:
                        key = f"{rec['source']}:{rec['package']}"
                        if key in seen_keys:
                            continue
                        seen_keys.add(key)
                        fn = query_npm_latest if rec["source"] == "npm" else query_pypi_latest
                        futs[pool.submit(fn, rec["package"], timeout_s=timeout_s, mock_remotes=mock_remotes)] = key
                    for fut in as_completed(futs):
                        key = futs[fut]
                        try:
                            registry_results[key] = fut.result()
                        except Exception as exc:
                            registry_results[key] = {"ok": False, "latest_version": None, "error": str(exc)}

            for rec in mcp_servers:
                upd_inc, fail_inc = _apply_mcp_registry_result(rec, registry_results, findings)
                updates_available += upd_inc
                remote_checks_failed += fail_inc

    if include_ci:
        wf_dir = root / ".github/workflows"
        action_urls: list[str] = []
        seen_actions: set[tuple[str, str, str, str]] = set()
        if wf_dir.is_dir():
            for wf_path in sorted(wf_dir.iterdir()):
                if not wf_path.is_file() or wf_path.suffix.lower() not in (".yml", ".yaml"):
                    continue
                rel_wf = wf_path.relative_to(root).as_posix()
                wf_text = wf_path.read_text(encoding="utf-8", errors="replace")
                for ln_no, line, _ in _iter_yaml_non_block_lines(wf_text):
                    m = GH_ACTION_USES_RE.match(line)
                    if not m:
                        continue
                    action_repo_full = m.group("repo").strip()
                    owner_repo = "/".join(action_repo_full.split("/")[:2])
                    ref = m.group("ref").strip()
                    comment_raw = (m.group("comment") or "").strip()
                    comment_tag = _extract_comment_tag_token(comment_raw)
                    is_sha = bool(FULL_SHA_RE.fullmatch(ref))
                    key = (rel_wf, owner_repo, ref, comment_tag or "")
                    if key in seen_actions:
                        continue
                    seen_actions.add(key)
                    up_url = f"https://github.com/{owner_repo}"
                    rec_a: dict[str, Any] = {
                        "workflow": rel_wf,
                        "line": ln_no,
                        "action": owner_repo,
                        "ref": ref,
                        "comment_tag": comment_tag or None,
                        "sha_pinned": is_sha,
                        "upstream": up_url,
                        "latest_tag": None,
                        "latest_tag_sha": None,
                        "status": "sha_pinned" if is_sha else "unpinned_action_ref",
                    }
                    if not is_sha:
                        findings.append(
                            {
                                "severity": "P1",
                                "surface": "ci",
                                "target": f"{rel_wf}:{ln_no}",
                                "status": "unpinned_action_ref",
                                "summary": f"GitHub Action '{owner_repo}@{ref}' is not pinned to a 40-char commit SHA",
                                "recommended_action": "Pin action to full 40-char commit SHA with # vX.Y.Z tag comment",
                            }
                        )
                    if online:
                        action_urls.append(up_url)
                    ci_actions.append(rec_a)

        if online and action_urls:
            remote_actions = query_git_remotes_parallel(
                action_urls,
                workers=workers,
                timeout_s=timeout_s,
                mock_remotes=mock_remotes,
                cache=remote_cache,
            )
            for rec_a in ci_actions:
                rinfo = remote_actions.get(rec_a["upstream"])
                if rinfo is None:
                    continue
                rec_a["latest_tag"] = rinfo["latest_tag"]
                rec_a["latest_tag_sha"] = rinfo["latest_tag_sha"]
                if not rinfo["ok"]:
                    remote_checks_failed += 1
                    rec_a["status"] = "check_failed"
                    findings.append(
                        {
                            "severity": "P2",
                            "surface": "ci",
                            "target": f"{rec_a['workflow']}:{rec_a['action']}",
                            "status": "check_failed",
                            "summary": f"Failed to query GitHub Action upstream {rec_a['upstream']}: {rinfo['error'] or 'remote query failed'}",
                            "recommended_action": "Verify action upstream repository status",
                        }
                    )
                    continue

                if rec_a["sha_pinned"]:
                    tag_shas = rinfo.get("tag_shas") if isinstance(rinfo.get("tag_shas"), dict) else {}
                    claimed_sha = _lookup_tag_sha(tag_shas, rec_a["comment_tag"]) if rec_a["comment_tag"] else None
                    if claimed_sha is None and rec_a["comment_tag"] and rinfo["latest_tag"] and rinfo["latest_tag_sha"]:
                        claimed_sha = _lookup_tag_sha(
                            {rinfo["latest_tag"]: rinfo["latest_tag_sha"]}, rec_a["comment_tag"]
                        )
                    if claimed_sha and not _sha_matches(rec_a["ref"], claimed_sha):
                        rec_a["status"] = "action_sha_tag_mismatch"
                        findings.append(
                            {
                                "severity": "P0",
                                "surface": "ci",
                                "target": f"{rec_a['workflow']}:{rec_a['line']}",
                                "status": "action_sha_tag_mismatch",
                                "summary": (
                                    f"GitHub Action '{rec_a['action']}' SHA {rec_a['ref'][:12]} does NOT match claimed tag "
                                    f"{rec_a['comment_tag']} (upstream {claimed_sha[:12]})"
                                ),
                                "recommended_action": "Immediately verify commit provenance and align pinned 40-char SHA with verified upstream tag",
                            }
                        )
                        continue

                    if rec_a["comment_tag"] and claimed_sha is None and tag_shas:
                        rec_a["status"] = "action_tag_unverified"
                        findings.append(
                            {
                                "severity": "P1",
                                "surface": "ci",
                                "target": f"{rec_a['workflow']}:{rec_a['line']}",
                                "status": "action_tag_unverified",
                                "summary": (
                                    f"GitHub Action '{rec_a['action']}' SHA {rec_a['ref'][:12]} claims tag "
                                    f"'{rec_a['comment_tag']}' not found in upstream tags"
                                    + (
                                        f" (latest tag {rinfo['latest_tag']} at {rinfo['latest_tag_sha'][:12]})"
                                        if rinfo["latest_tag"] and rinfo["latest_tag_sha"]
                                        else ""
                                    )
                                ),
                                "recommended_action": "Verify action commit SHA against upstream release tags and align pinned 40-char SHA + tag comment",
                            }
                        )
                        continue

                    if rinfo["latest_tag_sha"]:
                        if _sha_matches(rec_a["ref"], rinfo["latest_tag_sha"]):
                            rec_a["status"] = "up_to_date"
                        else:
                            cmp_tag = (
                                compare_version_strings(rec_a["comment_tag"], rinfo["latest_tag"])
                                if rec_a["comment_tag"] and rinfo["latest_tag"]
                                else -1
                            )
                            if cmp_tag is None and rec_a["comment_tag"] and rinfo["latest_tag"]:
                                cmp_tag = _compare_major_minor_against_semver(rec_a["comment_tag"], rinfo["latest_tag"])
                            if claimed_sha is not None or cmp_tag is None or cmp_tag < 0:
                                rec_a["status"] = "update_available"
                                updates_available += 1
                                findings.append(
                                    {
                                        "severity": "P2",
                                        "surface": "ci",
                                        "target": f"{rec_a['workflow']}:{rec_a['action']}",
                                        "status": "update_available",
                                        "summary": (
                                            f"GitHub Action '{rec_a['action']}' pinned at {rec_a['ref'][:12]}"
                                            + (f" ({rec_a['comment_tag']})" if rec_a["comment_tag"] else "")
                                            + f" behind {rinfo['latest_tag']} ({rinfo['latest_tag_sha'][:12]})"
                                        ),
                                        "recommended_action": "Verify release notes & cooldown, then update pinned 40-char SHA + tag comment",
                                    }
                                )
                            else:
                                rec_a["status"] = "action_tag_unverified"
                                findings.append(
                                    {
                                        "severity": "P1",
                                        "surface": "ci",
                                        "target": f"{rec_a['workflow']}:{rec_a['line']}",
                                        "status": "action_tag_unverified",
                                        "summary": (
                                            f"GitHub Action '{rec_a['action']}' SHA {rec_a['ref'][:12]} does not match "
                                            f"latest tag {rinfo['latest_tag']} ({rinfo['latest_tag_sha'][:12]}) despite comment '{rec_a['comment_tag']}'"
                                        ),
                                        "recommended_action": "Verify action commit SHA against upstream release tags",
                                    }
                                )
                elif rinfo["latest_tag"]:
                    cmp_unpinned = compare_version_strings(rec_a["ref"], rinfo["latest_tag"])
                    if cmp_unpinned is None:
                        cmp_unpinned = _compare_major_minor_against_semver(rec_a["ref"], rinfo["latest_tag"])
                    if cmp_unpinned is not None and cmp_unpinned < 0:
                        updates_available += 1
                        findings.append(
                            {
                                "severity": "P2",
                                "surface": "ci",
                                "target": f"{rec_a['workflow']}:{rec_a['action']}",
                                "status": "update_available",
                                "summary": (
                                    f"Unpinned GitHub Action '{rec_a['action']}@{rec_a['ref']}' is behind "
                                    f"{rinfo['latest_tag']}"
                                    + (f" ({rinfo['latest_tag_sha'][:12]})" if rinfo["latest_tag_sha"] else "")
                                ),
                                "recommended_action": (
                                    f"Pin '{rec_a['action']}' to {rinfo['latest_tag_sha']} # {rinfo['latest_tag']}"
                                    if rinfo["latest_tag_sha"]
                                    else f"Upgrade and SHA-pin '{rec_a['action']}' to {rinfo['latest_tag']}"
                                ),
                            }
                        )

        gitlab_ci_audit, gitlab_findings = _audit_gitlab_ci(root)
        findings.extend(gitlab_findings)

    return {
        "mcp_servers_audited": len(mcp_servers),
        "ci_actions_audited": len(ci_actions),
        "updates_available": updates_available,
        "remote_checks_failed": remote_checks_failed,
        "mcp_servers": mcp_servers,
        "ci_actions": ci_actions,
        "gitlab_ci": gitlab_ci_audit,
        "findings": findings,
    }


def run_curator_audit(
    root: Path,
    *,
    scope: str = "all",
    online: bool = False,
    max_age_days: int | None = None,
    fail_on_stale: bool = False,
    fail_on_updates: bool = False,
    today: dt.date | None = None,
    workers: int = DEFAULT_WORKERS,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    mock_remotes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not root.is_dir():
        raise FileNotFoundError(f"Repository root directory not found: {root}")
    if scope not in VALID_SCOPES:
        raise ValueError(f"Unsupported scope '{scope}'; expected one of {', '.join(VALID_SCOPES)}")
    if workers < 1:
        raise ValueError(f"workers must be >= 1 (got {workers})")
    if timeout_s < 1:
        raise ValueError(f"timeout_s must be >= 1 (got {timeout_s})")
    if max_age_days is not None and max_age_days < 0:
        raise ValueError(f"max_age_days must be >= 0 (got {max_age_days})")

    sections: dict[str, Any] = {}
    all_findings: list[dict[str, Any]] = []
    shared_git_cache: dict[str, dict[str, Any]] = {}

    run_agents = scope in ("all", "agents")
    run_skills = scope in ("all", "skills")
    run_repos = scope in ("all", "repos")
    run_mcp = scope in ("all", "mcp")
    run_ci = scope in ("all", "ci")

    if run_agents:
        sec_agents = audit_agents(
            root,
            online=online,
            max_age_days=max_age_days,
            fail_on_stale=fail_on_stale,
            today=today,
            timeout_s=timeout_s,
            mock_remotes=mock_remotes,
        )
        sections["agents"] = sec_agents
        all_findings.extend(sec_agents["findings"])

    if run_skills:
        sec_skills = audit_skills(
            root,
            online=online,
            workers=workers,
            timeout_s=timeout_s,
            mock_remotes=mock_remotes,
            remote_cache=shared_git_cache,
        )
        sections["skills"] = sec_skills
        all_findings.extend(sec_skills["findings"])

    if run_repos:
        sec_repos = audit_linked_repos(root, online=online, workers=workers, timeout_s=timeout_s, mock_remotes=mock_remotes, remote_cache=shared_git_cache)
        sections["repos"] = sec_repos
        all_findings.extend(sec_repos["findings"])

    if run_mcp or run_ci:
        sec_mcp_ci = audit_mcp_and_ci(root, online=online, workers=workers, timeout_s=timeout_s, mock_remotes=mock_remotes, include_mcp=run_mcp, include_ci=run_ci, remote_cache=shared_git_cache)
        sections["mcp_and_ci"] = sec_mcp_ci
        all_findings.extend(sec_mcp_ci["findings"])

    if scope == "all" and (root / LEDGER_RELPATH).is_file():
        sec_research = audit_research_ledger(root, today=today)
        sections["research"] = sec_research
        all_findings.extend(sec_research["findings"])

    sev_rank = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    all_findings.sort(key=lambda f: (sev_rank.get(f["severity"], 9), f["surface"], f["target"], f["status"]))

    p0 = sum(1 for f in all_findings if f["severity"] == "P0")
    p1 = sum(1 for f in all_findings if f["severity"] == "P1")
    p2 = sum(1 for f in all_findings if f["severity"] == "P2")
    p3 = sum(1 for f in all_findings if f["severity"] == "P3")

    updates_available = sum(1 for f in all_findings if f["status"] == "update_available")
    remote_checks_failed = sum(1 for f in all_findings if f["status"] == "check_failed")

    if p0 > 0 or (fail_on_updates and updates_available > 0):
        verdict = "FAIL"
    elif p1 > 0 or updates_available > 0 or remote_checks_failed > 0:
        verdict = "HOLD"
    else:
        verdict = "PASS"

    next_steps: list[str] = []
    if p0 > 0:
        next_steps.append("Remediate all P0 blocking governance, model, license, SHA-mismatch, or gitlink errors immediately.")
    if updates_available > 0:
        next_steps.append(
            "Group updates by blast radius (1: Models/Agents, 2: Vendored Skills + Security Strips, 3: Linked Submodules, 4: MCP/CI) and enforce >=7-day cooldown (0-day for verified CVEs)."
        )
    if not online:
        next_steps.append("Run with --online to query live upstream Git refs, npm/PyPI MCP registries, and Google/Gemini API availability.")
    next_steps.append(
        "After applying any update batch, verify with check_repository.py, model_efficiency.py audit/sync-agents/token-report, studio_benchmark.py --strict, comment_rules.ts --strict, and full Python + Node test suites."
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "role": "studio_curator",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit_sha": git_head_sha(root),
        "mode": "online" if online else "offline",
        "scope": scope,
        "verdict": verdict,
        "summary": {
            "p0_blocking": p0,
            "p1_high": p1,
            "p2_routine": p2,
            "p3_advisory": p3,
            "agents_audited": sections.get("agents", {}).get("agents_audited", 0),
            "skills_audited": sections.get("skills", {}).get("skills_audited", 0),
            "vendored_skills_audited": sections.get("skills", {}).get("vendored_skills", 0),
            "linked_repos_audited": sections.get("repos", {}).get("linked_repos_audited", 0),
            "mcp_servers_audited": sections.get("mcp_and_ci", {}).get("mcp_servers_audited", 0),
            "ci_actions_audited": sections.get("mcp_and_ci", {}).get("ci_actions_audited", 0),
            "updates_available": updates_available,
            "remote_checks_failed": remote_checks_failed,
        },
        "sections": sections,
        "findings": all_findings,
        "next_steps": next_steps,
    }


def _escape_md_cell(value: Any, *, code: bool = False) -> str:
    text = " ".join(str(value).replace("\r\n", "\n").replace("\r", "\n").splitlines()).strip()
    text = text.replace("|", "\\|")
    if code:
        return text.replace("`", "'")
    return text


def format_markdown_report(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        f"# Studio Curator Audit Report (`{report['verdict']}`)",
        "",
        f"- **Mode**: `{report['mode']}` · **Scope**: `{report['scope']}` · **Commit**: `{report['commit_sha']}` · **UTC**: `{report['generated_at_utc']}`",
        "",
        "## Coverage & Triage Summary",
        "",
        "| Metric | Count |",
        "|---|---:|",
        f"| Agents Audited | {s['agents_audited']} |",
        f"| Skills Audited (Vendored) | {s['skills_audited']} ({s['vendored_skills_audited']}) |",
        f"| Linked Repositories Audited | {s['linked_repos_audited']} |",
        f"| MCP Servers Audited | {s['mcp_servers_audited']} |",
        f"| CI Actions Audited | {s['ci_actions_audited']} |",
        f"| Updates Available | {s['updates_available']} |",
        f"| Remote Checks Failed | {s['remote_checks_failed']} |",
        f"| P0 Blocking / P1 High / P2 Routine / P3 Advisory | {s['p0_blocking']} / {s['p1_high']} / {s['p2_routine']} / {s['p3_advisory']} |",
        "",
    ]

    findings = report.get("findings") or []
    lines.append("## Prioritized Findings (P0-P3)")
    lines.append("")
    if not findings:
        lines.append("No drift, errors, or pending updates detected in the audited scope.")
    else:
        lines.append("| Severity | Surface | Target | Status | Summary | Recommended Action |")
        lines.append("|---|---|---|---|---|---|")
        for f in findings:
            sev_esc = _escape_md_cell(f["severity"], code=True)
            surf_esc = _escape_md_cell(f["surface"], code=True)
            tgt_esc = _escape_md_cell(f["target"], code=True)
            stat_esc = _escape_md_cell(f["status"], code=True)
            summary_esc = _escape_md_cell(f["summary"])
            action_esc = _escape_md_cell(f["recommended_action"])
            lines.append(
                f"| `{sev_esc}` | `{surf_esc}` | `{tgt_esc}` | `{stat_esc}` | {summary_esc} | {action_esc} |"
            )

    lines.append("")
    lines.append("## Next Steps")
    lines.append("")
    for step in report.get("next_steps") or []:
        lines.append(f"- {step}")
    return "\n".join(lines) + "\n"


def build_curator_briefing(report: dict[str, Any], *, format_name: str = "markdown") -> str:
    s = report["summary"]
    invocation_prompt = (
        "Act as `studio_curator` (.gemini/agents/studio_curator.md + .agents/skills/studio-curator/SKILL.md). "
        f"Review the deterministic audit below (verdict={report['verdict']}, mode={report['mode']}, scope={report['scope']}, "
        f"updates_available={s['updates_available']}, P0={s['p0_blocking']}, P1={s['p1_high']}, P2={s['p2_routine']}). "
        "Apply 7-day maturity cooldown (0-day for verified CVEs), re-verify SPDX licenses and vendored security hardening, "
        "batch approved updates by blast radius, run skill-creator trigger/quality checks on modified skills, and emit a Default-FAIL typed JSON handoff."
    )
    if format_name == "json":
        payload = {
            "schema_version": SCHEMA_VERSION,
            "target_agent": "studio_curator",
            "agent_profile": ".gemini/agents/studio_curator.md",
            "primary_skill": ".agents/skills/studio-curator/SKILL.md",
            "slash_command": "/studio-updates",
            "cli_invocation": f"python scripts/studio_curator.py check {'--online ' if report['mode'] == 'online' else ''}--scope {report['scope']} --format markdown",
            "invocation_prompt": invocation_prompt,
            "audit_report": report,
        }
        return json.dumps(payload, indent=2) + "\n"

    md_report = format_markdown_report(report)
    packet = [
        "# Studio Curator Dispatch Briefing",
        "",
        "## How to Invoke `studio_curator`",
        "",
        "- **Gemini CLI Agent**: `@studio_curator`",
        "- **Gemini CLI Slash Command**: `/studio-updates` (or `/studio-updates online`, `/studio-updates repos`, `/studio-updates skills`)",
        f"- **Deterministic CLI**: `python scripts/studio_curator.py check {'--online ' if report['mode'] == 'online' else ''}--scope {report['scope']} --format markdown`",
        "",
        "## Ready-to-Send Prompt",
        "",
        "```text",
        invocation_prompt,
        "```",
        "",
        "---",
        "",
        md_report.rstrip(),
        "",
    ]
    return "\n".join(packet)


def _load_mock_remotes(path_str: str | None) -> dict[str, Any] | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.is_file():
        raise FileNotFoundError(f"Mock remotes file not found: {p}")
    doc = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{p}: mock remotes root must be a JSON object")
    return doc


def _emit_output(text: str, output_path: str | None) -> None:
    if output_path:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(text, encoding="utf-8")
    sys.stdout.write(text)


def _run_scoped_command(args: argparse.Namespace, fixed_scope: str | None = None, *, briefing: bool = False) -> int:
    root = Path(args.root).resolve()
    scope = fixed_scope if fixed_scope is not None else args.scope
    today = dt.date.fromisoformat(args.today) if args.today else None
    mock_remotes = _load_mock_remotes(args.mock_remotes)
    report = run_curator_audit(
        root,
        scope=scope,
        online=bool(args.online or mock_remotes is not None),
        max_age_days=args.max_age_days,
        fail_on_stale=bool(args.fail_on_stale),
        fail_on_updates=bool(args.fail_on_updates),
        today=today,
        workers=args.workers,
        timeout_s=args.timeout,
        mock_remotes=mock_remotes,
    )
    if briefing:
        rendered = build_curator_briefing(report, format_name=args.format)
    elif args.format == "markdown":
        rendered = format_markdown_report(report)
    else:
        rendered = json.dumps(report, indent=2) + "\n"
    _emit_output(rendered, args.output)
    return 1 if report["verdict"] == "FAIL" else 0


def _add_common_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--root", default=str(REPO_ROOT), help="Repository root directory")
    p.add_argument("--online", action="store_true", help="Query live upstream Git remotes, npm/PyPI MCP registries, and Gemini API")
    p.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")
    p.add_argument("--output", help="Optional path to write rendered report")
    p.add_argument("--fail-on-updates", action="store_true", help="Exit non-zero (verdict=FAIL) when upstream updates are available")
    p.add_argument("--fail-on-stale", action="store_true", help="Accepted for CLI compatibility; catalog staleness is strictly non-blocking P2 advisory info")
    p.add_argument("--max-age-days", type=int, help="Override catalog staleness threshold in days")
    p.add_argument("--today", help="Override reference ISO date YYYY-MM-DD")
    p.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="Max concurrent remote git ls-remote workers")
    p.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S, help="Per-remote network timeout in seconds")
    p.add_argument("--mock-remotes", help="JSON fixture mocking git/npm/pypi/gemini_api remote responses for offline testing")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="studio_curator.py",
        description="Deterministic update & freshness auditor for studio agents, skills, linked repos, MCPs, and CI workflows.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Run full or scoped update & freshness audit across studio ecosystem")
    _add_common_flags(p_check)
    p_check.add_argument("--scope", choices=VALID_SCOPES, default="all", help="Audit scope")

    p_agents = sub.add_parser("check-agents", help="Audit agent profiles, ROSTER.md, model_catalog.json, token budgets, and live Gemini models")
    _add_common_flags(p_agents)

    p_skills = sub.add_parser("check-skills", help="Audit all skills and vendored upstream provenance/updates")
    _add_common_flags(p_skills)

    p_repos = sub.add_parser("check-repos", help="Audit all linked repos in tools/*/manifest.json and .gitmodules")
    _add_common_flags(p_repos)

    p_brief = sub.add_parser("briefing", help="Generate a ready-to-invoke @studio_curator dispatch packet with raw audit evidence")
    _add_common_flags(p_brief)
    p_brief.add_argument("--scope", choices=VALID_SCOPES, default="all", help="Audit scope")
    p_brief.set_defaults(format="markdown")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            return _run_scoped_command(args)
        if args.command == "check-agents":
            return _run_scoped_command(args, fixed_scope="agents")
        if args.command == "check-skills":
            return _run_scoped_command(args, fixed_scope="skills")
        if args.command == "check-repos":
            return _run_scoped_command(args, fixed_scope="repos")
        if args.command == "briefing":
            return _run_scoped_command(args, briefing=True)
    except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
