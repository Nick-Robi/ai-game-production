import argparse
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import tomllib


SOURCE = Path(__file__).resolve().parents[1]
MANIFEST = "studio/inheritance.json"
LINT = ".rehab-lint.json"
HOOK = "scripts/vocab_hook.py"
RUNTIME = {HOOK, "scripts/vocab_guards.py", "scripts/vocab_retrieval.py", "scripts/vocab_matcher.py"}
REFERENCES = ".agents/skills/mm-terminology/references"
CLAUDE = ".claude/settings.json"
GEMINI = ".gemini/settings.json"
AGENTS = ".agents/hooks.json"
KIRO = ".kiro/hooks/studio-vocabulary.json"
EXTENSIONS = {".pi/extensions/studio-vocabulary.ts", ".opencode/plugins/studio-vocabulary.ts"}
EVENTS = {
    KIRO: "UserPromptSubmit",
    CLAUDE: "UserPromptSubmit",
    ".codex/hooks.json": "UserPromptSubmit",
    GEMINI: "BeforeAgent",
    AGENTS: "PreInvocation",
}
LEGACY = {"type": "command", "command": "python -B scripts/vocab_hook.py", "timeout": 5}
PROVIDERS = set(EVENTS) | EXTENSIONS


def _path(root: Path, name: str) -> Path:
    path = root.absolute() / name
    if path.resolve() != path or any(p.is_symlink() or p.is_junction() for p in (root, path.parent, path)):
        raise ValueError(f"Linked path: {path}")
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError(f"Expected unlinked regular file: {path}")
    return path


def _unique(items: list) -> dict:
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("Duplicate JSON key in hook configuration")
    return data


def _read(root: Path, name: str) -> dict:
    path = _path(root, name)
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {name}")
    return data


def _encoded(data: dict) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def _references(value: object) -> int:
    return json.dumps(value).lower().count("vocab_hook.py")


def _merge(name: str, config: dict) -> None:
    if name == KIRO:
        template = _read(SOURCE, name)
        if config and config != template:
            raise ValueError(f"Conflicting vocabulary hook in {name}")
        config.update(template)
        return
    section = "studio-vocabulary" if name == AGENTS else "hooks"
    event = EVENTS[name]
    template = _read(SOURCE, name)[section][event]
    candidates = [handler for group in template
                  for handler in ([group] if name == AGENTS else group["hooks"]) if _references(handler)]
    if len(candidates) != 1 or _references(candidates) != 1:
        raise ValueError(f"Expected one vocabulary hook template in {name}")
    handler = candidates[0]
    hooks = config.setdefault(section, {})
    entries = hooks.setdefault(event, [])
    if not isinstance(entries, list):
        raise ValueError(f"Expected hook list in {name}")
    count = _references(config if name == AGENTS else hooks)
    if count == 0:
        if (name == AGENTS and entries) or (name == GEMINI and "studio-vocabulary" in json.dumps(entries)):
            raise ValueError(f"Conflicting studio-vocabulary hook in {name}")
        entries.append(handler if name == AGENTS else {"hooks": [handler]})
        return
    if count == 1:
        if name == AGENTS and handler in entries:
            return
        if name != AGENTS:
            for group in entries:
                if set(group) != {"hooks"}:
                    continue
                handlers = group["hooks"]
                if handler in handlers:
                    return
                if name == CLAUDE and LEGACY in handlers:
                    handlers[handlers.index(LEGACY)] = handler
                    return
    raise ValueError(f"Custom or duplicate vocabulary hook in {name}")


def _settings(root: Path) -> dict[str, bytes]:
    codex = _path(root, ".codex/config.toml")
    if codex.exists():
        inline = tomllib.loads(codex.read_text(encoding="utf-8-sig")).get("hooks")
        if _references(inline):
            raise ValueError("Conflicting inline vocabulary hook in .codex/config.toml")
    local = ".claude/settings.local.json"
    if _path(root, local).exists() and _references(_read(root, local).get("hooks")):
        raise ValueError(f"Conflicting vocabulary hook in {local}")
    for path in (root / KIRO).parent.glob("*.json"):
        rel = path.relative_to(root).as_posix()
        if rel != KIRO and _references(_read(root, rel)):
            raise ValueError(f"Conflicting vocabulary hook in {rel}")
    changes = {}
    for name in sorted(EXTENSIONS):
        extension = _path(root, name)
        source = _path(SOURCE, name).read_bytes().replace(b"\r\n", b"\n")
        if not extension.exists():
            changes[name] = source
        elif extension.read_bytes().replace(b"\r\n", b"\n") != source:
            raise ValueError(f"Conflicting vocabulary extension in {name}")
    for name in EVENTS:
        config = _read(root, name) if _path(root, name).exists() else {}
        before = _encoded(config)
        _merge(name, config)
        if before != _encoded(config):
            changes[name] = _encoded(config)
    lint = _read(root, LINT)
    protected = lint.setdefault("protected_paths", [])
    missing = sorted((RUNTIME | PROVIDERS) - set(protected))
    if missing:
        protected.extend(missing)
        changes[LINT] = _encoded(lint)
    return changes


def _replace(path: Path, content: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as stream:
        stream.write(content)
        stream.close()
        temporary = Path(stream.name)
        if path.exists():
            temporary.chmod(path.stat().st_mode)
        temporary.replace(path)


def _write(root: Path, changes: dict[str, bytes]) -> None:
    written = {}
    try:
        for name, content in changes.items():
            path = _path(root, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            original = path.read_bytes() if path.exists() else None
            _replace(path, content)
            written[path] = original
    except (OSError, ValueError):
        for path, original in reversed(written.items()):
            if original is None:
                path.unlink()
            else:
                _replace(path, original)
        raise


def install(root: Path) -> set[str]:
    _write(root, _settings(root))
    return PROVIDERS.copy()


def _digest(content: bytes) -> str:
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def upgrade(root: Path, *, apply: bool = False) -> set[str]:
    manifest = _read(root, MANIFEST)
    files = manifest["files"]
    required = RUNTIME | {LINT, CLAUDE, GEMINI, f"{REFERENCES}/vocab_index.json"}
    for directory in (REFERENCES, "studio/vocabulary", "mm-terminology/references", "vocabulary"):
        for filename in ("vocab_index.json", "vocab_hook.json"):
            name = f"{directory}/{filename}"
            if name in files or _path(root, name).exists():
                required.add(name)
    for name in required | (PROVIDERS & files.keys()):
        path = _path(root, name)
        if not path.is_file() or files.get(name) != _digest(path.read_bytes()):
            raise ValueError(f"Missing or changed inheritance file {name}")
    changes = _settings(root)
    runtime = _path(SOURCE, HOOK).read_bytes().replace(b"\r\n", b"\n")
    if files[HOOK] != _digest(runtime):
        changes[HOOK] = runtime
    before = files.copy()
    for name in PROVIDERS | changes.keys():
        content = changes[name] if name in changes else _path(root, name).read_bytes()
        files[name] = _digest(content)
    if files != before:
        changes[MANIFEST] = _encoded(manifest)
    if apply:
        _write(root, changes)
    return set(changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Preview or apply vocabulary hooks to an inherited game")
    parser.add_argument("root", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        paths = upgrade(args.root, apply=args.apply)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps({"applied": args.apply, "changes": sorted(paths)}, indent=2))
