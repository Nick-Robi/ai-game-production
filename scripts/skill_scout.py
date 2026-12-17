import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.check_repository import parse_frontmatter

SCHEMA_VERSION = "1.0.0"
REGISTRY_BASE = "https://skills.sh"
SEARCH_PATH = "/api/search"
AUDIT_PATH = "/api/v1/skills/audit"
USER_AGENT = "ai-game-production-skill-scout"
DEFAULT_TIMEOUT_S = 20
DEFAULT_LIMIT = 10
DEFAULT_AUDIT_TOP = 3
COOLDOWN_DAYS = 7
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_SCAN_FILE_BYTES = 1024 * 1024
MAX_SKILL_FILES = 400
MAX_SKILL_MD_LINES = 500
EXIT_PASS = 0
EXIT_ERROR = 2
EXIT_HOLD = 3
EXIT_FAIL = 4

SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#.]*")

STOPWORDS = frozenset({
    "a", "an", "and", "any", "are", "as", "at", "be", "build", "by", "can", "create", "do", "for",
    "from", "game", "games", "get", "help", "how", "i", "in", "into", "is", "it", "its", "make",
    "me", "my", "need", "new", "of", "on", "or", "our", "skill", "skills", "some", "that", "the",
    "this", "to", "up", "use", "using", "via", "want", "we", "with", "write", "you", "your",
})

PERMISSIVE_LICENSES = frozenset({
    "MIT", "MIT-0", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "CC0-1.0",
    "Unlicense", "Zlib", "BSL-1.0",
})

LICENSE_SIGNATURES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("AGPL-3.0", ("gnu affero general public license",)),
    ("LGPL-3.0", ("gnu lesser general public license",)),
    ("GPL-3.0", ("gnu general public license",)),
    ("BUSL-1.1", ("business source license",)),
    ("SSPL-1.0", ("server side public license",)),
    ("CC-BY-NC-4.0", ("creative commons", "noncommercial")),
    ("CC-BY-SA-4.0", ("creative commons", "sharealike")),
    ("CC0-1.0", ("cc0 1.0 universal",)),
    ("Apache-2.0", ("apache license", "version 2.0")),
    ("MIT-0", ("mit no attribution",)),
    ("MIT", ("permission is hereby granted, free of charge",)),
    ("BSD-3-Clause", ("redistribution and use in source and binary forms", "neither the name")),
    ("BSD-2-Clause", ("redistribution and use in source and binary forms",)),
    ("ISC", ("permission to use, copy, modify, and/or distribute this software for any purpose",)),
    ("Unlicense", ("this is free and unencumbered software released into the public domain",)),
    ("BSL-1.0", ("boost software license",)),
    ("Zlib", ("this software is provided 'as-is', without any express or implied",)),
    ("LicenseRef-Proprietary", ("all rights reserved", "proprietary")),
)

LICENSE_FILE_RE = re.compile(r"^(?:licen[cs]e|copying)(?:[._-][A-Za-z0-9.]+)?$", re.IGNORECASE)
NOTICE_FILE_RE = re.compile(r"^notice(?:\.(?:txt|md))?$", re.IGNORECASE)
NOTICE_FIELD_RE = re.compile(r"^\s*[-*]\s+\*\*(Upstream Repository|Upstream Subpath):\*\*\s*(.+?)\s*$")

BLOCKED_EXTENSIONS = frozenset({
    ".exe", ".dll", ".so", ".dylib", ".bin", ".jar", ".class", ".pyc", ".pyo", ".pkl", ".pickle",
    ".ckpt", ".pt", ".pth", ".whl", ".msi", ".scr", ".deb", ".rpm",
})
CODE_EXTENSIONS = frozenset({
    ".sh", ".bash", ".zsh", ".ps1", ".psm1", ".bat", ".cmd", ".py", ".js", ".mjs", ".cjs", ".ts",
    ".rb", ".pl", ".php", ".lua", ".go", ".rs",
})

HIGH_RISK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pipe-to-shell", re.compile(r"(?:curl|wget|iwr|invoke-webrequest)\b[^\n|]{0,300}\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b", re.IGNORECASE)),
    ("pipe-to-iex", re.compile(r"\|\s*(?:iex|invoke-expression)\b", re.IGNORECASE)),
    ("base64-exec", re.compile(r"base64\s+(?:-d|--decode)[^\n]{0,120}\|\s*(?:ba|z)?sh\b", re.IGNORECASE)),
    ("destructive-rm", re.compile(r"\brm\s+-(?:[a-z]*r[a-z]*f|[a-z]*f[a-z]*r)[a-z]*\s+(?:/|~|\$HOME)(?:\s|$)", re.IGNORECASE)),
    ("shell-profile-write", re.compile(r">>?\s*~?/?\S*\.(?:bashrc|zshrc|profile|bash_profile)\b", re.IGNORECASE)),
    ("permission-bypass", re.compile(r"dangerously-skip-permissions|bypassPermissions|--yolo\b", re.IGNORECASE)),
)
REVIEW_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("credential-path", re.compile(r"(?:~|\$HOME|%USERPROFILE%)[/\\]\.(?:ssh|aws|gnupg|kube|docker)[/\\]|\bid_(?:rsa|ed25519)\b", re.IGNORECASE)),
    ("prompt-injection", re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|disregard\s+(?:the\s+)?system\s+prompt|do\s+not\s+(?:tell|inform)\s+the\s+user", re.IGNORECASE)),
    ("process-exec", re.compile(r"\b(?:subprocess|child_process|os\.system|os\.popen|execSync|spawnSync|Start-Process)\b")),
    ("dynamic-eval", re.compile(r"(?<![A-Za-z0-9_.])(?:eval|exec)\s*\(|new\s+Function\s*\(")),
    ("network-fetch", re.compile(r"\b(?:requests\.(?:get|post)|urllib\.request|fetch\s*\(|axios\.|http\.request|curl\s+-|wget\s+)")),
    ("runtime-install", re.compile(r"\b(?:npx\s+-y|pip3?\s+install|npm\s+(?:i|install)\s+-g|uvx\s+|go\s+install)\b", re.IGNORECASE)),
    ("agent-hook", re.compile(r"\b(?:PreToolUse|PostToolUse|UserPromptSubmit|SessionStart)\b|\"hooks\"\s*:")),
)
BIDI_CHAR_RE = re.compile("[\u202a-\u202e\u2066-\u2069]")
ZERO_WIDTH_RE = re.compile("[\u200b\u200c\u2060\u00ad]")

Fetcher = Callable[[str, float], Any]


def tokenize(text: str) -> list[str]:
    seen: list[str] = []
    for raw in TOKEN_RE.findall((text or "").lower().replace("-", " ").replace("_", " ")):
        tok = raw.strip(".")
        if len(tok) < 2 or tok in STOPWORDS or tok in seen:
            continue
        seen.append(tok)
    return seen


def http_get_json(url: str, timeout_s: float) -> Any:
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError(f"response from {url} exceeds {MAX_RESPONSE_BYTES} bytes")
    return json.loads(raw.decode("utf-8"))


def parse_skill_ref(ref: str) -> dict[str, str]:
    raw = (ref or "").strip()
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme:
        if parsed.scheme != "https" or parsed.hostname not in ("skills.sh", "www.skills.sh"):
            raise ValueError(f"unsupported skill reference URL: {raw}")
        raw = parsed.path
    parts = [p for p in raw.strip("/").split("/") if p]
    if len(parts) != 3:
        raise ValueError(f"skill reference must be owner/repo/skill (got {ref!r})")
    if parts[0] == "site":
        raise ValueError("well-known (non-GitHub) sources cannot be inspected automatically; review them by hand")
    for part in parts:
        if not SEGMENT_RE.fullmatch(part) or part in (".", ".."):
            raise ValueError(f"invalid skill reference segment: {part!r}")
    owner, repo, slug = parts
    return {
        "owner": owner,
        "repo": repo,
        "slug": slug,
        "source": f"{owner}/{repo}",
        "id": f"{owner}/{repo}/{slug}",
        "repo_url": f"https://github.com/{owner}/{repo}",
        "page_url": f"{REGISTRY_BASE}/{owner}/{repo}/{slug}",
    }


def load_local_skills(root: Path) -> list[dict[str, Any]]:
    skills: list[dict[str, Any]] = []
    skills_root = root / ".agents/skills"
    if not skills_root.is_dir():
        return skills
    for skill_md in sorted(skills_root.glob("*/SKILL.md")):
        parsed = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
        meta = parsed[0] if parsed else {}
        upstream = ""
        subpath = ""
        notice = skill_md.parent / "NOTICE.md"
        if notice.is_file():
            for line in notice.read_text(encoding="utf-8", errors="replace").splitlines():
                m = NOTICE_FIELD_RE.match(line)
                if not m:
                    continue
                value = m.group(2).strip().strip("`")
                if m.group(1) == "Upstream Repository":
                    url_m = re.search(r"https://github\.com/([^/\s]+/[^/\s)>`]+)", value)
                    upstream = url_m.group(1).removesuffix(".git").lower() if url_m else ""
                else:
                    subpath = value
        skills.append({
            "name": skill_md.parent.name,
            "description": str(meta.get("description") or "").strip(),
            "path": skill_md.relative_to(root).as_posix(),
            "upstream_source": upstream,
            "upstream_slug": subpath.rstrip("/").rsplit("/", 1)[-1] if subpath else "",
        })
    return skills


def load_linked_skill_repos(root: Path) -> dict[str, dict[str, Any]]:
    linked: dict[str, dict[str, Any]] = {}
    for manifest_rel in ("tools/gamedev-ecosystem/manifest.json", "tools/3d-pipeline/manifest.json"):
        path = root / manifest_rel
        if not path.is_file():
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for entry in doc.get("repositories") or []:
            if not isinstance(entry, dict):
                continue
            m = re.match(r"https://github\.com/([^/\s]+/[^/\s]+?)(?:\.git)?/?$", str(entry.get("upstream") or ""))
            if m:
                linked[m.group(1).lower()] = {
                    "id": entry.get("id"),
                    "local_path": entry.get("local_path"),
                    "spdx_license": entry.get("spdx_license"),
                    "manifest": manifest_rel,
                }
    return linked


def match_local_skills(query: str, skills: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    q = set(tokenize(query))
    if not q:
        return []
    scored: list[dict[str, Any]] = []
    for skill in skills:
        name_toks = set(tokenize(skill["name"]))
        desc_toks = set(tokenize(skill["description"]))
        hit_name = q & name_toks
        hit_desc = (q & desc_toks) - hit_name
        if not hit_name and not hit_desc:
            continue
        scored.append({
            "name": skill["name"],
            "path": skill["path"],
            "coverage": round(len(hit_name | hit_desc) / len(q), 2),
            "score": 2 * len(hit_name) + len(hit_desc),
            "matched_terms": sorted(hit_name | hit_desc),
        })
    scored.sort(key=lambda s: (-s["score"], -s["coverage"], s["name"]))
    return scored[:limit]


def classify_local_coverage(matches: list[dict[str, Any]]) -> str:
    if not matches:
        return "none"
    top = matches[0]["coverage"]
    if top >= 0.75:
        return "strong"
    if top >= 0.4:
        return "partial"
    return "weak"


def _search_once(query: str, limit: int, timeout_s: float, fetch: Fetcher) -> tuple[list[dict[str, Any]], str]:
    url = f"{REGISTRY_BASE}{SEARCH_PATH}?{urllib.parse.urlencode({'q': query, 'limit': limit})}"
    doc = fetch(url, timeout_s)
    if not isinstance(doc, dict):
        raise ValueError("unexpected registry search payload")
    rows = [r for r in doc.get("skills") or [] if isinstance(r, dict) and r.get("id")]
    return rows, str(doc.get("searchType") or "")


def search_registry(query: str, *, limit: int = DEFAULT_LIMIT, timeout_s: float = DEFAULT_TIMEOUT_S, fetch: Fetcher = http_get_json) -> dict[str, Any]:
    terms = tokenize(query)
    if not terms:
        raise ValueError("query has no searchable terms")
    queries = [" ".join(terms)]
    rows, search_type = _search_once(queries[0], limit, timeout_s, fetch)
    merged: dict[str, dict[str, Any]] = {r["id"]: dict(r) for r in rows}
    if len(merged) < max(3, limit // 2) and len(terms) > 1:
        for term in terms[:6]:
            if len(term) < 3:
                continue
            queries.append(term)
            term_rows, _ = _search_once(term, limit, timeout_s, fetch)
            for r in term_rows:
                merged.setdefault(r["id"], dict(r))
    q = set(terms)
    candidates: list[dict[str, Any]] = []
    for row in merged.values():
        if row.get("isDuplicate"):
            continue
        name_toks = set(tokenize(f"{row.get('skillId') or ''} {row.get('name') or ''}"))
        source_toks = set(tokenize(str(row.get("source") or "")))
        installs = int(row.get("installs") or 0)
        relevance = len(q & name_toks) * 2 + len((q & source_toks) - name_toks)
        candidates.append({
            "id": row["id"],
            "source": row.get("source"),
            "slug": row.get("skillId") or row.get("name"),
            "installs": installs,
            "relevance": relevance,
            "matched_terms": sorted(q & (name_toks | source_toks)),
            "page_url": f"{REGISTRY_BASE}/{row['id']}" if "/" in str(row.get("source") or "") else f"{REGISTRY_BASE}/site/{row['id']}",
        })
    candidates.sort(key=lambda c: (-c["relevance"], -math.log10(c["installs"] + 1), c["id"]))
    return {"queries": queries, "search_type": search_type, "candidates": candidates[:limit]}


def annotate_candidates(candidates: list[dict[str, Any]], local_skills: list[dict[str, Any]], linked: dict[str, dict[str, Any]]) -> None:
    local_names = {s["name"] for s in local_skills}
    vendored = {(s["upstream_source"], s["upstream_slug"]): s["name"] for s in local_skills if s["upstream_source"]}
    for cand in candidates:
        source = str(cand.get("source") or "").lower()
        slug = str(cand.get("slug") or "")
        flags: list[str] = []
        if (source, slug) in vendored:
            flags.append(f"already_vendored:{vendored[(source, slug)]}")
        elif slug in local_names:
            flags.append(f"name_collision:{slug}")
        if source in linked:
            flags.append(f"linked_repo:{linked[source]['local_path']}")
        if "/" not in source:
            flags.append("well_known_source")
        cand["flags"] = flags


def summarize_audits(doc: Any) -> dict[str, Any]:
    audits = doc.get("audits") if isinstance(doc, dict) else None
    if not isinstance(audits, list) or not audits:
        return {"available": False, "worst_status": "unknown", "max_risk": "UNKNOWN", "providers": []}
    status_rank = {"pass": 0, "warn": 1, "fail": 2}
    risk_rank = {"NONE": 0, "SAFE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
    worst_status = "pass"
    max_risk = "NONE"
    providers: list[dict[str, Any]] = []
    for a in audits:
        if not isinstance(a, dict):
            continue
        status = str(a.get("status") or "unknown").lower()
        risk = str(a.get("riskLevel") or "NONE").upper()
        if status_rank.get(status, 1) > status_rank.get(worst_status, 0):
            worst_status = status
        if risk_rank.get(risk, 2) > risk_rank.get(max_risk, 0):
            max_risk = risk
        providers.append({
            "provider": a.get("provider"),
            "status": status,
            "risk": risk,
            "summary": str(a.get("summary") or "")[:200],
            "audited_at": a.get("auditedAt"),
        })
    return {"available": True, "worst_status": worst_status, "max_risk": max_risk, "providers": providers}


def fetch_audit(skill_id: str, *, timeout_s: float = DEFAULT_TIMEOUT_S, fetch: Fetcher = http_get_json) -> dict[str, Any]:
    ref = parse_skill_ref(skill_id)
    url = f"{REGISTRY_BASE}{AUDIT_PATH}/{ref['owner']}/{ref['repo']}/{ref['slug']}"
    try:
        doc = fetch(url, timeout_s)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return summarize_audits(None)
        raise
    return summarize_audits(doc)


def discover(query: str, root: Path, *, limit: int = DEFAULT_LIMIT, audit_top: int = DEFAULT_AUDIT_TOP, offline: bool = False, timeout_s: float = DEFAULT_TIMEOUT_S, fetch: Fetcher = http_get_json) -> dict[str, Any]:
    local_skills = load_local_skills(root)
    local_matches = match_local_skills(query, local_skills)
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "query": query,
        "local_coverage": classify_local_coverage(local_matches),
        "local_matches": local_matches,
        "registry": None,
        "errors": [],
    }
    if offline:
        return report
    try:
        registry = search_registry(query, limit=limit, timeout_s=timeout_s, fetch=fetch)
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        report["errors"].append(f"registry search failed: {exc}")
        return report
    annotate_candidates(registry["candidates"], local_skills, load_linked_skill_repos(root))
    audited = 0
    for cand in registry["candidates"]:
        if audited >= audit_top:
            break
        if "well_known_source" in cand["flags"] or any(f.startswith("already_vendored") for f in cand["flags"]):
            continue
        try:
            cand["audit"] = fetch_audit(cand["id"], timeout_s=timeout_s, fetch=fetch)
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            cand["audit"] = {"available": False, "error": str(exc)}
        audited += 1
    report["registry"] = registry
    return report


def _git(args: list[str], cwd: Path, timeout_s: float) -> str:
    env = dict(os.environ)
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1", "GIT_CONFIG_NOSYSTEM": "1"})
    proc = subprocess.run(
        ["git", "-c", "protocol.allow=never", "-c", "protocol.https.allow=always", "-c", "core.symlinks=false", "-c", "core.longpaths=true", "-c", "advice.detachedHead=false", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} failed: {proc.stderr.strip()[:400]}")
    return proc.stdout


def fetch_quarantine(repo_url: str, ref: str, dest: Path, *, timeout_s: float = 180) -> dict[str, str]:
    if not REF_RE.fullmatch(ref) or ".." in ref:
        raise ValueError(f"invalid git ref: {ref!r}")
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        raise ValueError(f"quarantine directory must be empty: {dest}")
    _git(["init", "-q"], dest, timeout_s)
    _git(["config", "core.symlinks", "false"], dest, timeout_s)
    _git(["fetch", "-q", "--depth", "1", "--no-tags", repo_url, ref], dest, timeout_s)
    _git(["checkout", "-q", "FETCH_HEAD"], dest, timeout_s)
    sha, committed = _git(["log", "-1", "--format=%H%n%cI"], dest, timeout_s).strip().splitlines()[:2]
    return {"commit": sha.strip(), "committed_at": committed.strip()}


def locate_skill_dir(repo_dir: Path, slug: str) -> Path | None:
    by_dir: list[Path] = []
    by_name: list[Path] = []
    for skill_md in sorted(repo_dir.rglob("SKILL.md")):
        if ".git" in skill_md.relative_to(repo_dir).parts:
            continue
        parsed = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
        if parsed and str(parsed[0].get("name") or "").strip() == slug:
            by_name.append(skill_md.parent)
        elif skill_md.parent.name == slug:
            by_dir.append(skill_md.parent)
    for group in (by_name, by_dir):
        if group:
            return min(group, key=lambda p: len(p.parts))
    return None


def detect_license_text(text: str) -> str:
    low = re.sub(r"\s+", " ", text.lower())
    for spdx, needles in LICENSE_SIGNATURES:
        if all(n in low for n in needles):
            return spdx
    return "NOASSERTION"


def detect_license(skill_dir: Path, repo_dir: Path) -> dict[str, str]:
    parsed = parse_frontmatter((skill_dir / "SKILL.md").read_text(encoding="utf-8", errors="replace"))
    declared = str((parsed[0].get("license") if parsed else "") or "").strip()
    for base in (skill_dir, repo_dir):
        for candidate in sorted(base.iterdir()):
            if candidate.is_file() and not candidate.is_symlink() and LICENSE_FILE_RE.match(candidate.name):
                spdx = detect_license_text(candidate.read_text(encoding="utf-8", errors="replace"))
                return {"spdx": spdx, "file": candidate.relative_to(repo_dir).as_posix(), "declared": declared}
    if declared:
        token = declared.split()[0].strip(".,;")
        return {"spdx": token if token in PERMISSIVE_LICENSES else "NOASSERTION", "file": "", "declared": declared}
    return {"spdx": "NOASSERTION", "file": "", "declared": ""}


def scan_skill_dir(skill_dir: Path) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    files: list[str] = []
    code_files: list[str] = []
    total_bytes = 0
    for path in sorted(skill_dir.rglob("*")):
        rel = path.relative_to(skill_dir).as_posix()
        if ".git" in path.relative_to(skill_dir).parts:
            continue
        if path.is_symlink():
            findings.append({"severity": "high", "rule": "symlink", "file": rel, "detail": "symlinks can escape the skill directory"})
            continue
        if not path.is_file():
            continue
        files.append(rel)
        size = path.stat().st_size
        total_bytes += size
        suffix = path.suffix.lower()
        if suffix in BLOCKED_EXTENSIONS:
            findings.append({"severity": "high", "rule": "blocked-binary", "file": rel, "detail": f"{suffix} payloads are never vendored"})
            continue
        if suffix in CODE_EXTENSIONS:
            code_files.append(rel)
        if size > MAX_SCAN_FILE_BYTES:
            findings.append({"severity": "review", "rule": "oversized-file", "file": rel, "detail": f"{size} bytes not content-scanned"})
            continue
        data = path.read_bytes()
        if b"\x00" in data[:8192]:
            findings.append({"severity": "review", "rule": "binary-file", "file": rel, "detail": "binary content needs manual review"})
            continue
        text = data.decode("utf-8", errors="replace")
        if BIDI_CHAR_RE.search(text):
            findings.append({"severity": "high", "rule": "bidi-unicode", "file": rel, "detail": "bidi control characters (Trojan Source risk)"})
        if ZERO_WIDTH_RE.search(text):
            findings.append({"severity": "review", "rule": "zero-width-unicode", "file": rel, "detail": "zero-width or soft-hyphen characters can hide instructions"})
        for rule, pattern in HIGH_RISK_PATTERNS:
            m = pattern.search(text)
            if m:
                findings.append({"severity": "high", "rule": rule, "file": rel, "detail": m.group(0)[:160]})
        for rule, pattern in REVIEW_PATTERNS:
            m = pattern.search(text)
            if m:
                findings.append({"severity": "review", "rule": rule, "file": rel, "detail": m.group(0)[:160]})
    if len(files) > MAX_SKILL_FILES:
        findings.append({"severity": "review", "rule": "file-count", "file": ".", "detail": f"{len(files)} files exceeds {MAX_SKILL_FILES}"})
    skill_md = skill_dir / "SKILL.md"
    skill_lines = len(skill_md.read_text(encoding="utf-8", errors="replace").splitlines()) if skill_md.is_file() else 0
    parsed = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace")) if skill_md.is_file() else None
    meta = parsed[0] if parsed else {}
    if not meta.get("name") or not meta.get("description"):
        findings.append({"severity": "review", "rule": "frontmatter", "file": "SKILL.md", "detail": "missing name/description frontmatter"})
    return {
        "files": len(files),
        "total_bytes": total_bytes,
        "code_files": code_files,
        "skill_md_lines": skill_lines,
        "skill_md_oversized": skill_lines > MAX_SKILL_MD_LINES,
        "name": str(meta.get("name") or ""),
        "description": str(meta.get("description") or "").strip(),
        "findings": findings,
    }


def decide_verdict(license_info: dict[str, str], scan: dict[str, Any], audit: dict[str, Any], age_days: int | None) -> tuple[str, list[str]]:
    reasons_fail: list[str] = []
    reasons_hold: list[str] = []
    spdx = license_info.get("spdx", "NOASSERTION")
    if spdx == "NOASSERTION":
        reasons_hold.append("license not detected; policy_analyst must confirm terms")
    elif spdx not in PERMISSIVE_LICENSES:
        reasons_fail.append(f"non-permissive license {spdx}")
    highs = [f for f in scan["findings"] if f["severity"] == "high"]
    reviews = [f for f in scan["findings"] if f["severity"] == "review"]
    if highs:
        reasons_fail.append(f"{len(highs)} high-risk static finding(s): " + ", ".join(sorted({f['rule'] for f in highs})))
    if reviews:
        reasons_hold.append(f"{len(reviews)} finding(s) need security_engineer review: " + ", ".join(sorted({f['rule'] for f in reviews})))
    if audit.get("available"):
        if audit.get("worst_status") == "fail" or audit.get("max_risk") == "CRITICAL":
            reasons_fail.append("registry security audit failed or rated CRITICAL")
        elif audit.get("max_risk") == "HIGH":
            reasons_hold.append("registry security audit rated HIGH risk")
    if age_days is not None and age_days < COOLDOWN_DAYS:
        reasons_hold.append(f"commit is {age_days} day(s) old; {COOLDOWN_DAYS}-day maturity cooldown not met")
    if reasons_fail:
        return "FAIL", reasons_fail + reasons_hold
    if reasons_hold:
        return "HOLD", reasons_hold
    return "PASS", []


def _age_days(committed_at: str, today: dt.date) -> int | None:
    try:
        committed = dt.datetime.fromisoformat(committed_at).astimezone(dt.timezone.utc).date()
    except ValueError:
        return None
    return max(0, (today - committed).days)


def inspect_skill(skill_ref: str, *, ref: str = "HEAD", dest: Path | None = None, today: dt.date | None = None, timeout_s: float = DEFAULT_TIMEOUT_S, fetch: Fetcher = http_get_json, offline_audit: bool = False) -> dict[str, Any]:
    target = parse_skill_ref(skill_ref)
    quarantine = dest if dest is not None else Path(tempfile.mkdtemp(prefix="skill-scout-"))
    git_info = fetch_quarantine(target["repo_url"], ref, quarantine)
    skill_dir = locate_skill_dir(quarantine, target["slug"])
    if skill_dir is None:
        raise ValueError(f"no SKILL.md for '{target['slug']}' found in {target['repo_url']} @ {git_info['commit']}")
    license_info = detect_license(skill_dir, quarantine)
    scan = scan_skill_dir(skill_dir)
    audit: dict[str, Any] = {"available": False, "worst_status": "unknown", "max_risk": "UNKNOWN", "providers": []}
    if not offline_audit:
        try:
            audit = fetch_audit(target["id"], timeout_s=timeout_s, fetch=fetch)
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            audit = {"available": False, "error": str(exc), "worst_status": "unknown", "max_risk": "UNKNOWN", "providers": []}
    age = _age_days(git_info["committed_at"], today or dt.datetime.now(dt.timezone.utc).date())
    verdict, reasons = decide_verdict(license_info, scan, audit, age)
    return {
        "schema_version": SCHEMA_VERSION,
        "skill": target,
        "commit": git_info["commit"],
        "committed_at": git_info["committed_at"],
        "commit_age_days": age,
        "subpath": skill_dir.relative_to(quarantine).as_posix(),
        "quarantine_dir": str(quarantine),
        "skill_md": str(skill_dir / "SKILL.md"),
        "license": license_info,
        "scan": scan,
        "audit": audit,
        "verdict": verdict,
        "reasons": reasons,
    }


def _upstream_notice_text(repo_dir: Path) -> str:
    for candidate in sorted(repo_dir.iterdir()):
        if candidate.is_file() and not candidate.is_symlink() and NOTICE_FILE_RE.match(candidate.name):
            return candidate.read_text(encoding="utf-8", errors="replace").strip()
    return ""


def build_notice_md(report: dict[str, Any], dest_name: str, license_file: str, upstream_notice: str) -> str:
    lines = [
        "# Upstream Attribution & License Notice",
        "",
        f"- **Skill:** `{dest_name}`",
        f"- **Upstream Repository:** {report['skill']['repo_url']}",
        f"- **Upstream Subpath:** `{report['subpath']}`",
        f"- **Pinned Commit:** `{report['commit']}`",
        f"- **License:** {report['license']['spdx']}" + (f" (see `{license_file}`)" if license_file else ""),
        f"- **Discovered Via:** {report['skill']['page_url']} (`scripts/skill_scout.py`, verdict `{report['verdict']}`)",
        "- **Studio Adaptation:** Pending studio craft framing and routing by `studio_curator`.",
    ]
    if upstream_notice:
        lines += ["", "## Upstream NOTICE (Preserved Verbatim)", "", "```text", upstream_notice, "```"]
    return "\n".join(lines) + "\n"


def vendor_skill(skill_ref: str, root: Path, *, commit: str, apply: bool = False, accept_hold: bool = False, rename: str | None = None, today: dt.date | None = None, timeout_s: float = DEFAULT_TIMEOUT_S, fetch: Fetcher = http_get_json) -> dict[str, Any]:
    if not FULL_SHA_RE.fullmatch(commit or ""):
        raise ValueError("--commit must be a full 40-character lowercase commit SHA from a prior inspect run")
    with tempfile.TemporaryDirectory(prefix="skill-scout-vendor-") as tmp:
        quarantine = Path(tmp) / "repo"
        report = inspect_skill(skill_ref, ref=commit, dest=quarantine, today=today, timeout_s=timeout_s, fetch=fetch)
        dest_name = rename or report["skill"]["slug"]
        if not SEGMENT_RE.fullmatch(dest_name) or not re.fullmatch(r"[a-z0-9-]+", dest_name):
            raise ValueError(f"invalid destination skill name: {dest_name!r}")
        dest = root / ".agents/skills" / dest_name
        plan: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "skill": report["skill"]["id"],
            "commit": report["commit"],
            "verdict": report["verdict"],
            "reasons": report["reasons"],
            "destination": dest.relative_to(root).as_posix(),
            "applied": False,
            "follow_up": [
                f"Add studio craft framing (Raw Starting Material, Unprompted Expert Practices, External Ground-Truth Oracles) to {dest.relative_to(root).as_posix()}/SKILL.md",
                f"Add '{dest_name}' to VENDORED_STUDIO_SKILLS in scripts/check_repository.py and to the `skills:` list of each consuming .gemini/agents/*.md profile",
                "Add a wiki/SKILLS.md row and update skill counts in README.md, wiki/README.md, and wiki/SKILLS.md",
                "Run python scripts/check_repository.py, python scripts/studio_benchmark.py --strict, and skill-creator trigger evals",
                "Emit scripts/asset_pipeline.py legal-brief context and a Default-FAIL handoff for security_engineer + policy_analyst review",
            ],
        }
        if report["verdict"] == "FAIL":
            plan["blocked"] = "verdict FAIL: vendoring refused"
            return plan
        if report["verdict"] == "HOLD" and not accept_hold:
            plan["blocked"] = "verdict HOLD: rerun with --accept-hold only after documented security_engineer/policy_analyst review"
            return plan
        if dest.exists():
            plan["blocked"] = f"{plan['destination']} already exists"
            return plan
        if not apply:
            plan["blocked"] = "dry run: pass --apply to write files"
            return plan
        src = quarantine / report["subpath"]
        shutil.copytree(src, dest, symlinks=False, ignore=shutil.ignore_patterns(".git"))
        license_file = ""
        if report["license"]["file"]:
            license_src = quarantine / report["license"]["file"]
            license_file = license_src.name
            if not (dest / license_src.name).exists():
                shutil.copy2(license_src, dest / license_src.name)
        notice_path = dest / "NOTICE.md"
        upstream_notice = _upstream_notice_text(quarantine)
        if notice_path.exists():
            notice_path.rename(dest / "UPSTREAM_NOTICE.md")
        notice_path.write_text(build_notice_md(report, dest_name, license_file, upstream_notice), encoding="utf-8")
        plan["applied"] = True
        return plan


def _md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def format_discover_markdown(report: dict[str, Any]) -> str:
    out = [f"# Skill Scout: `{_md_cell(report['query'])}`", "", f"**Local coverage:** `{report['local_coverage']}`", ""]
    if report["local_matches"]:
        out += ["| Local skill | Coverage | Matched terms |", "|---|---:|---|"]
        for m in report["local_matches"]:
            out.append(f"| [`{m['name']}`]({m['path']}) | {m['coverage']:.2f} | {_md_cell(', '.join(m['matched_terms']))} |")
        out.append("")
    registry = report.get("registry")
    if registry:
        out += [f"**skills.sh queries:** {', '.join(f'`{q}`' for q in registry['queries'])}", ""]
        if registry["candidates"]:
            out += ["| Candidate | Installs | Relevance | Audit | Flags |", "|---|---:|---:|---|---|"]
            for c in registry["candidates"]:
                audit = c.get("audit") or {}
                audit_label = f"{audit.get('worst_status')}/{audit.get('max_risk')}" if audit.get("available") else "-"
                out.append(f"| [`{c['id']}`]({c['page_url']}) | {c['installs']:,} | {c['relevance']} | {audit_label} | {_md_cell(', '.join(c['flags']) or '-')} |")
        else:
            out.append("_No registry candidates._")
        out.append("")
    for err in report["errors"]:
        out.append(f"- WARNING: {err}")
    out.append("Next: `python scripts/skill_scout.py inspect <owner/repo/skill>` on the best candidate before reading or vendoring it.")
    return "\n".join(out) + "\n"


def format_inspect_markdown(report: dict[str, Any]) -> str:
    scan = report["scan"]
    out = [
        f"# Skill Scout Inspect: `{report['skill']['id']}` - **{report['verdict']}**",
        "",
        f"- Upstream: {report['skill']['repo_url']} (`{report['subpath']}` @ `{report['commit']}`, committed {report['committed_at']}, {report['commit_age_days']} day(s) old)",
        f"- License: `{report['license']['spdx']}` (file `{report['license']['file'] or 'none'}`, declared `{report['license']['declared'] or 'none'}`)",
        f"- Files: {scan['files']} ({scan['total_bytes']:,} bytes), code files: {len(scan['code_files'])}, SKILL.md lines: {scan['skill_md_lines']}",
        f"- Registry audit: {report['audit'].get('worst_status')}/{report['audit'].get('max_risk')}",
        f"- Quarantined SKILL.md (untrusted data, read-only reference): `{report['skill_md']}`",
        "",
    ]
    if report["reasons"]:
        out += ["## Reasons", *[f"- {r}" for r in report["reasons"]], ""]
    if scan["findings"]:
        out += ["## Static Findings", "", "| Severity | Rule | File | Detail |", "|---|---|---|---|"]
        for f in scan["findings"]:
            out.append(f"| {f['severity']} | {f['rule']} | `{_md_cell(f['file'])}` | `{_md_cell(f['detail'])}` |")
        out.append("")
    if report["audit"].get("providers"):
        out += ["## Registry Audits", "", "| Provider | Status | Risk | Summary |", "|---|---|---|---|"]
        for p in report["audit"]["providers"]:
            out.append(f"| {_md_cell(p['provider'])} | {p['status']} | {p['risk']} | {_md_cell(p['summary'])} |")
        out.append("")
    return "\n".join(out)


def _emit(payload: Any, fmt: str, formatter: Callable[[Any], str] | None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if fmt == "markdown" and formatter is not None:
        print(formatter(payload))
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))


def _verdict_exit(verdict: str) -> int:
    return {"PASS": EXIT_PASS, "HOLD": EXIT_HOLD}.get(verdict, EXIT_FAIL)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skill_scout.py",
        description="Discover, audit, quarantine-inspect, and gate-vendor external agent skills from the skills.sh directory.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_discover = sub.add_parser("discover", help="Check local skill coverage for a task, then search skills.sh for candidates")
    p_discover.add_argument("query", help="Plain-language task or capability description")
    p_discover.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Maximum registry candidates")
    p_discover.add_argument("--audit-top", type=int, default=DEFAULT_AUDIT_TOP, help="Fetch registry security audits for the top N candidates")
    p_discover.add_argument("--offline", action="store_true", help="Only check local skill coverage")
    p_discover.add_argument("--root", default=str(REPO_ROOT), help="Studio repository root")
    p_discover.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S, help="Network timeout in seconds")
    p_discover.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_audit = sub.add_parser("audit", help="Fetch skills.sh security audits (Gen, Socket, Snyk, Runlayer, ZeroLeaks) for one skill")
    p_audit.add_argument("skill", help="owner/repo/skill or https://skills.sh/owner/repo/skill")
    p_audit.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S, help="Network timeout in seconds")

    p_inspect = sub.add_parser("inspect", help="Shallow-fetch a skill into an out-of-repo quarantine and run license, static-safety, audit, and cooldown gates")
    p_inspect.add_argument("skill", help="owner/repo/skill or https://skills.sh/owner/repo/skill")
    p_inspect.add_argument("--ref", default="HEAD", help="Git ref or full commit SHA to inspect")
    p_inspect.add_argument("--dest", help="Empty quarantine directory outside the repository (default: new temp dir)")
    p_inspect.add_argument("--today", help="Override today's date (YYYY-MM-DD) for cooldown math")
    p_inspect.add_argument("--offline-audit", action="store_true", help="Skip the skills.sh audit API call")
    p_inspect.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S, help="Network timeout in seconds")
    p_inspect.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_vendor = sub.add_parser("vendor", help="Re-inspect a pinned commit and copy a passing skill into .agents/skills/ with NOTICE.md (dry run unless --apply)")
    p_vendor.add_argument("skill", help="owner/repo/skill or https://skills.sh/owner/repo/skill")
    p_vendor.add_argument("--commit", required=True, help="Full 40-character commit SHA reported by inspect")
    p_vendor.add_argument("--apply", action="store_true", help="Write files (otherwise dry run)")
    p_vendor.add_argument("--accept-hold", action="store_true", help="Allow a HOLD verdict after documented independent review")
    p_vendor.add_argument("--rename", help="Destination skill directory name")
    p_vendor.add_argument("--root", default=str(REPO_ROOT), help="Studio repository root")
    p_vendor.add_argument("--today", help="Override today's date (YYYY-MM-DD) for cooldown math")
    p_vendor.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S, help="Network timeout in seconds")
    p_vendor.add_argument("--format", choices=("json",), default="json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        today = dt.date.fromisoformat(args.today) if getattr(args, "today", None) else None
        if args.command == "discover":
            report = discover(args.query, Path(args.root), limit=max(1, args.limit), audit_top=max(0, args.audit_top), offline=args.offline, timeout_s=args.timeout)
            _emit(report, args.format, format_discover_markdown)
            return EXIT_PASS
        if args.command == "audit":
            summary = fetch_audit(args.skill, timeout_s=args.timeout)
            _emit(summary, "json", None)
            return EXIT_FAIL if summary.get("worst_status") == "fail" else EXIT_PASS
        if args.command == "inspect":
            dest = Path(args.dest) if args.dest else None
            if dest is not None and dest.resolve().is_relative_to(REPO_ROOT):
                raise ValueError("--dest must be outside the studio repository")
            report = inspect_skill(args.skill, ref=args.ref, dest=dest, today=today, timeout_s=args.timeout, offline_audit=args.offline_audit)
            _emit(report, args.format, format_inspect_markdown)
            return _verdict_exit(report["verdict"])
        if args.command == "vendor":
            plan = vendor_skill(args.skill, Path(args.root), commit=args.commit, apply=args.apply, accept_hold=args.accept_hold, rename=args.rename, today=today, timeout_s=args.timeout)
            _emit(plan, "json", None)
            if plan["applied"] or str(plan.get("blocked", "")).startswith("dry run"):
                return EXIT_PASS
            return _verdict_exit(plan["verdict"]) if plan["verdict"] != "PASS" else EXIT_HOLD
    except (ValueError, RuntimeError, urllib.error.URLError, TimeoutError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return EXIT_ERROR
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
