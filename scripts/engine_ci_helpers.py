#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "1.0.0"
DEFAULT_LANG_VERSION = "9.0"
RUNTIME_REF_DLLS: tuple[str, ...] = (
    "System.Private.CoreLib.dll", "System.Runtime.dll", "System.Console.dll", "System.Collections.dll",
    "System.Linq.dll", "System.Memory.dll", "System.Security.Cryptography.dll",
    "System.Security.Cryptography.Primitives.dll", "System.IO.FileSystem.dll", "System.Runtime.Extensions.dll",
    "System.Text.Encoding.Extensions.dll", "System.Threading.dll", "System.Reflection.dll", "netstandard.dll", "mscorlib.dll",
)
DEFAULT_UNITY_ROUTING: dict[str, Any] = {
    "asset_roots": ["game/assets/", "game/Assets/", "Assets/"],
    "full_prefixes": ["game/Packages/", "game/ProjectSettings/", "Packages/", "ProjectSettings/"],
    "full_exact": ["scripts/engine_ci_helpers.py", "game/scripts/run_unity_tests.py", "game/scripts/child_process.py"],
    "full_suffixes": [".asmdef", ".asmdef.meta", ".asmref", ".asmref.meta", ".rsp", ".rsp.meta"],
    "edit_prefixes": ["game/data/schemas/", "game/data/contracts/", "game/data/fixtures/", "game/narrative/authoring/"],
    "edit_suffixes": [".schema.json"],
    "edit_test_prefixes": ["game/assets/Tests/EditMode/", "game/Assets/Tests/EditMode/", "Assets/Tests/EditMode/"],
    "play_test_prefixes": ["game/assets/Tests/PlayMode/", "game/Assets/Tests/PlayMode/", "Assets/Tests/PlayMode/"],
    "fixture_namespace": "",
    "smoke_fixture": "",
    "asset_groups": [
        {"prefixes": ["Scripts/Runtime/UI/", "UI/", "Art/UI/", "Resources/UI/"], "fixtures": ["UiPlayModeTests"]},
        {"prefixes": ["Scripts/Runtime/World/", "Art/Environment/", "Scenes/World"], "fixtures": ["WorldPlayModeTests"]},
        {"prefixes": ["Scripts/Runtime/Character/", "Art/Characters/"], "fixtures": ["CharacterPlayModeTests"]},
        {"prefixes": ["Scripts/Runtime/Audio/", "Audio/"], "fixtures": ["AudioPlayModeTests"]},
    ],
}


def _norm_host_os(host_os: str = "auto") -> str:
    val = host_os.strip().lower()
    if val in ("windows", "macos", "linux"):
        return val
    return "windows" if sys.platform.startswith("win") else ("macos" if sys.platform == "darwin" else "linux")


def _norm_rel(path: str) -> str:
    return path.strip().replace("\\", "/").lstrip("./")


def parse_version_tuple(text: str) -> tuple[int, ...]:
    nums = [int(tok) for tok in re.findall(r"\d+", text)]
    return tuple(nums[:3]) if nums else (0, 0)


def parse_changed_paths_bytes(raw: bytes) -> list[str]:
    sep = "\x00" if b"\x00" in raw else "\n"
    return [_norm_rel(p) for p in raw.decode("utf-8", errors="replace").split(sep) if p.strip()]


def collect_git_changed_paths(base_sha: str, repo_root: Path | None = None) -> list[str]:
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}|HEAD~\d+|[A-Za-z0-9._/-]+", base_sha.strip()):
        raise ValueError(f"Invalid git diff base ref: {base_sha!r}")
    proc = subprocess.run(
        ["git", "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-only", "-z", f"{base_sha.strip()}...HEAD"],
        cwd=str(repo_root) if repo_root else None, capture_output=True, check=False, timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed (rc={proc.returncode}): {proc.stderr.decode('utf-8', 'replace')}")
    return parse_changed_paths_bytes(proc.stdout)


def _route_res(mode: str, reason: str, count: int, filt: str = "", fixtures: Sequence[str] = ()) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "command": "route-unity", "mode": mode, "filter": filt, "selected_fixtures": list(fixtures), "reason": reason, "paths_checked": count}


def route_unity_tests(changed_paths: Sequence[str], *, config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    cfg = {**DEFAULT_UNITY_ROUTING, **(dict(config) if config else {})}
    norm_paths = [_norm_rel(p) for p in changed_paths if _norm_rel(p)]
    if not norm_paths:
        return _route_res("both", "empty_diff_failsafe", 0)
    edit, play_files, selected = False, set(), set()
    asset_roots, full_prefixes, full_exact = tuple(cfg["asset_roots"]), tuple(cfg["full_prefixes"]), set(cfg["full_exact"])
    full_suffixes, edit_prefixes, edit_suffixes = tuple(cfg["full_suffixes"]), tuple(cfg["edit_prefixes"]), tuple(cfg["edit_suffixes"])
    edit_tests, play_tests, groups = tuple(cfg["edit_test_prefixes"]), tuple(cfg["play_test_prefixes"]), cfg["asset_groups"]

    for p in norm_paths:
        if p in full_exact or p.startswith(full_prefixes):
            return _route_res("both", f"shared_engine_config:{p}", len(norm_paths))
        if p.startswith(edit_prefixes) or p.endswith(edit_suffixes) or (p.startswith(edit_tests) and p.endswith((".cs", ".cs.meta"))):
            edit = True
            continue
        matched_play = next((pre for pre in play_tests if p.startswith(pre)), None)
        if matched_play and p.endswith((".cs", ".cs.meta")):
            play_files.add(p.removeprefix(matched_play))
            continue
        matched_root = next((r for r in asset_roots if p.startswith(r)), None)
        if matched_root is not None:
            asset = p.removeprefix(matched_root)
            if asset.endswith(full_suffixes):
                return _route_res("both", f"assembly_definition:{p}", len(norm_paths))
            hit = False
            for grp in groups:
                if any(asset.startswith(pre) for pre in grp["prefixes"]):
                    selected.update(grp["fixtures"])
                    hit = True
            if not hit:
                return _route_res("both", f"unknown_asset_failsafe:{p}", len(norm_paths))

    if selected:
        smoke = str(cfg.get("smoke_fixture") or "").strip()
        if smoke:
            selected.add(smoke)
        for pf in play_files:
            if not any(pf.startswith(name.replace(".", "/") + ".") for name in selected):
                return _route_res("both", f"unmapped_playmode_test:{pf}", len(norm_paths))
        ns, ordered = str(cfg.get("fixture_namespace") or "").strip(), sorted(selected)
        return _route_res("both", "selective_fixtures", len(norm_paths), ";".join(f"{ns}.{n}" if ns else n for n in ordered), ordered)
    if play_files:
        return _route_res("both" if edit else "playmode", "playmode_tests_changed", len(norm_paths))
    return _route_res("editmode" if edit else "skip", "editmode_or_contracts" if edit else "non_unity_changes", len(norm_paths))


def _version_from_blender_path(exe: Path) -> tuple[int, ...]:
    for part in (exe.parent.name, exe.parent.parent.name, exe.parent.parent.parent.name):
        if "blender" in part.lower():
            nums = parse_version_tuple(part)
            if nums >= (1, 0):
                return nums
    return (0, 0)


def find_blender(
    *, blender_path: str | Path | None = None, min_version: str = "5.2", host_os: str = "auto",
    env: Mapping[str, str] | None = None, search_roots: Sequence[str | Path] | None = None, which_fn: Any = None,
) -> dict[str, Any]:
    os_name, env_map, which, min_ver, checked = _norm_host_os(host_os), dict(os.environ if env is None else env), (shutil.which if which_fn is None else which_fn), parse_version_tuple(min_version), []

    def _ok(exe: Path, src: str, ver: tuple[int, ...]) -> dict[str, Any]:
        return {"schema_version": SCHEMA_VERSION, "command": "find-blender", "found": True, "verdict": "PASS", "executable": str(exe), "version": ".".join(str(x) for x in ver) if ver != (0, 0) else "unknown", "source": src, "min_version": min_version, "host_os": os_name, "candidates_checked": checked}

    direct: list[tuple[str, str]] = []
    if blender_path: direct.append(("explicit_arg", str(blender_path)))
    for key in ("BLENDER_PATH", "BLENDER_BIN"):
        if env_map.get(key, "").strip(): direct.append((f"env:{key}", env_map[key].strip()))
    for bname in (("blender.exe", "blender") if os_name == "windows" else ("blender",)):
        if (hit := which(bname)): direct.append(("PATH", hit))
    for src, raw in direct:
        p = Path(raw)
        checked.append(str(p))
        if p.is_file():
            ver = _version_from_blender_path(p)
            if ver == (0, 0) or ver >= min_ver:
                return _ok(p, src, ver)

    if search_roots is not None:
        roots = [Path(r) for r in search_roots]
    elif os_name == "windows":
        roots = [Path(env_map.get("ProgramFiles", r"C:\Program Files").strip() or r"C:\Program Files") / "Blender Foundation"]
    elif os_name == "macos":
        roots = [Path("/Applications")]
    else:
        roots = [Path("/opt"), Path("/usr/local/bin"), Path("/usr/bin"), Path("/snap/bin")]

    discovered: list[tuple[tuple[int, ...], Path]] = []
    for root in roots:
        checked.append(str(root))
        if not root.is_dir(): continue
        pats = ("Blender */blender.exe",) if os_name == "windows" else (("Blender*.app/Contents/MacOS/Blender",) if os_name == "macos" else ("blender", "blender-*/blender", "blender*/blender"))
        for pat in pats:
            for exe in root.glob(pat):
                if not exe.is_file(): continue
                if os_name == "windows" and not re.fullmatch(r"Blender \d+(\.\d+)*", exe.parent.name): continue
                ver = parse_version_tuple(exe.parent.name) if os_name == "windows" else _version_from_blender_path(exe)
                if ver >= min_ver or (os_name != "windows" and ver == (0, 0)):
                    discovered.append((ver, exe))
    if discovered:
        discovered.sort(key=lambda item: item[0], reverse=True)
        return _ok(discovered[0][1], "os_install_root", discovered[0][0])
    return {"schema_version": SCHEMA_VERSION, "command": "find-blender", "found": False, "verdict": "FAIL", "executable": None, "version": None, "source": None, "min_version": min_version, "host_os": os_name, "candidates_checked": checked}


def locate_unity_roslyn_csc(
    *, csc_dll: str | Path | None = None, unity_editor: str | Path | None = None, host_os: str = "auto",
    env: Mapping[str, str] | None = None, search_roots: Sequence[str | Path] | None = None,
) -> Path | None:
    os_name, env_map = _norm_host_os(host_os), dict(os.environ if env is None else env)
    for raw in (csc_dll, env_map.get("ROSLYN_CSC_DLL")):
        if raw and Path(raw).is_file():
            return Path(raw)
    if (ed_raw := unity_editor or env_map.get("UNITY_EDITOR") or env_map.get("UNITY_EDITOR_PATH")):
        for rel in ("Data/DotNetSdkRoslyn/csc.dll", "../DotNetSdkRoslyn/csc.dll"):
            cand = (Path(ed_raw).parent / rel).resolve()
            if cand.is_file():
                return cand
    roots = [Path(r) for r in search_roots] if search_roots is not None else (
        [Path(env_map.get("ProgramFiles", r"C:\Program Files")) / "Unity/Hub/Editor"] if os_name == "windows"
        else ([Path("/Applications/Unity/Hub/Editor")] if os_name == "macos" else [Path("/opt/unity")])
    )
    glob_pat = "*/Unity.app/Contents/DotNetSdkRoslyn/csc.dll" if os_name == "macos" else "*/Editor/Data/DotNetSdkRoslyn/csc.dll"
    matches = [(parse_version_tuple(str(hit)), hit) for root in roots if root.is_dir() for hit in root.glob(glob_pat) if hit.is_file()]
    return sorted(matches, key=lambda item: item[0], reverse=True)[0][1] if matches else None


def build_roslyn_command(
    sources: Sequence[str | Path], out_dll: str | Path, *, dotnet_exe: str = "dotnet", csc_dll: str | Path | None = None,
    unity_editor: str | Path | None = None, runtime_dir: str | Path | None = None, runtime_version: str = "8.0.0",
    extra_refs: Sequence[str | Path] = (), defines: Sequence[str] = ("NETCOREAPP",), lang_version: str = DEFAULT_LANG_VERSION,
    target: str = "exe", host_os: str = "auto", env: Mapping[str, str] | None = None,
    search_roots: Sequence[str | Path] | None = None, write_runtimeconfig: bool = False,
) -> dict[str, Any]:
    src_list = [str(Path(s)) for s in sources]
    if not src_list:
        return {"schema_version": SCHEMA_VERSION, "command": "build-roslyn-cmd", "valid": False, "verdict": "FAIL", "error": "At least one C# source file is required.", "argv": []}
    resolved_csc = locate_unity_roslyn_csc(csc_dll=csc_dll, unity_editor=unity_editor, host_os=host_os, env=env, search_roots=search_roots)
    if resolved_csc is None:
        return {"schema_version": SCHEMA_VERSION, "command": "build-roslyn-cmd", "valid": False, "verdict": "FAIL", "error": "Unity-bundled Roslyn csc.dll not found; pass --csc-dll or set ROSLYN_CSC_DLL / UNITY_EDITOR.", "argv": []}
    refs = ([str(Path(runtime_dir) / dll) for dll in RUNTIME_REF_DLLS if (Path(runtime_dir) / dll).is_file()] if runtime_dir else []) + [str(Path(r)) for r in extra_refs]
    out_path = Path(out_dll)
    argv = [dotnet_exe, str(resolved_csc), "-nologo", f"-langversion:{lang_version}", "-warnaserror", "-deterministic", "-optimize+", f"-target:{target}", *(f"-define:{d}" for d in defines if d.strip()), f"-out:{out_path}", *(f"-r:{ref}" for ref in refs), *src_list]
    major_minor = ".".join(runtime_version.split(".")[:2]) if "." in runtime_version else "8.0"
    rt_cfg = {"runtimeOptions": {"tfm": f"net{major_minor}", "framework": {"name": "Microsoft.NETCore.App", "version": runtime_version}}}
    rt_cfg_path: str | None = None
    if write_runtimeconfig:
        cfg_file = out_path.with_suffix(".runtimeconfig.json")
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        cfg_file.write_text(json.dumps(rt_cfg, indent=2) + "\n", encoding="utf-8")
        rt_cfg_path = str(cfg_file)
    return {"schema_version": SCHEMA_VERSION, "command": "build-roslyn-cmd", "valid": True, "verdict": "PASS", "csc_dll": str(resolved_csc), "out_dll": str(out_path), "runtimeconfig_path": rt_cfg_path, "runtimeconfig": rt_cfg, "ref_count": len(refs), "source_count": len(src_list), "argv": argv}


def audit_unity_args(unity_args: Sequence[str], *, workspace_root: str | Path | None = None, allow_nographics: bool = False) -> dict[str, Any]:
    argv, findings = [str(a) for a in unity_args], []
    lower_set = {a.lower() for a in argv}
    is_test_run = "-runtests" in lower_set or "-testplatform" in lower_set
    if "-batchmode" not in lower_set:
        findings.append({"severity": "error", "rule": "missing_batchmode", "detail": "Headless Unity CI runs must pass -batchmode."})
    # WHY(platform): Unity returns blank pixels under -nographics, breaking GPU and shader readback tests.
    if "-nographics" in lower_set and not allow_nographics:
        findings.append({"severity": "error", "rule": "forbidden_nographics", "detail": "Omit -nographics so GPU/shader pixel readbacks are not blank."})
    # WHY(platform): Unity Test Framework aborts before async PlayMode tests and NUnit XML flush when -quit is passed.
    if "-quit" in lower_set and is_test_run:
        findings.append({"severity": "error", "rule": "forbidden_quit_with_run_tests", "detail": "Omit -quit with -runTests; Unity exits automatically after XML flushes."})
    if is_test_run and "-testresults" not in lower_set:
        findings.append({"severity": "error", "rule": "missing_test_results", "detail": "Pass -testResults <xml_path> with -runTests."})
    # WHY(platform): Unity.Licensing.Client inherits open log handles and outlives Unity, hanging CI pipes or locking workspace files.
    log_idx = next((i for i, a in enumerate(argv) if a.lower() == "-logfile"), None)
    if log_idx is None or log_idx + 1 >= len(argv) or argv[log_idx + 1].strip() in ("", "-"):
        findings.append({"severity": "error", "rule": "logfile_pipe_or_missing", "detail": "Redirect -logFile to an external temp directory outside the workspace (never stdout '-')."})
    else:
        log_raw, log_path = argv[log_idx + 1].strip(), Path(argv[log_idx + 1].strip())
        if workspace_root is not None:
            ws = Path(workspace_root).resolve()
            resolved_log = log_path.resolve() if log_path.is_absolute() else (ws / log_path).resolve()
            try:
                resolved_log.relative_to(ws)
                in_ws = True
            except ValueError:
                in_ws = False
            if in_ws:
                findings.append({"severity": "error", "rule": "logfile_inside_workspace", "detail": f"-logFile {log_raw!r} lies inside workspace {ws}; place it under {tempfile.gettempdir()}."})
        elif not log_path.is_absolute():
            findings.append({"severity": "error", "rule": "logfile_inside_workspace", "detail": f"Relative -logFile {log_raw!r} resolves inside the workspace; use an absolute temp-dir path."})
    errors = [f for f in findings if f["severity"] == "error"]
    return {"schema_version": SCHEMA_VERSION, "command": "audit-unity-args", "valid": not errors, "verdict": "PASS" if not errors else "FAIL", "error_count": len(errors), "findings": findings, "argv": argv}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="engine_ci_helpers.py", description="Cross-platform Unity/Blender/Roslyn CI routing, locator, and argument audit helpers.")
    sub = p.add_subparsers(dest="command", required=True)
    pr = sub.add_parser("route-unity", help="Selectively route Unity EditMode/PlayMode/both test plans from changed paths.")
    pr.add_argument("--paths", nargs="*", default=[])
    for fl in ("--paths-file", "--git-diff-base", "--repo-root", "--config-json", "--out-json"): pr.add_argument(fl, default=None)
    pb = sub.add_parser("find-blender", help="Locate newest installed Blender 5.2+/5.3 executable across OSes.")
    pb.add_argument("--blender-path", default=None); pb.add_argument("--min-version", default="5.2")
    pb.add_argument("--host-os", choices=("auto", "windows", "macos", "linux"), default="auto")
    pb.add_argument("--search-roots", nargs="*", default=None); pb.add_argument("--out-json", default=None)
    pc = sub.add_parser("build-roslyn-cmd", help="Build deterministic Unity-bundled Roslyn csc.dll compile argv.")
    pc.add_argument("--sources", nargs="+", required=True); pc.add_argument("--out-dll", required=True)
    pc.add_argument("--dotnet-exe", default="dotnet"); pc.add_argument("--runtime-version", default="8.0.0")
    for fl in ("--csc-dll", "--unity-editor", "--runtime-dir", "--out-json"): pc.add_argument(fl, default=None)
    pc.add_argument("--extra-refs", nargs="*", default=[]); pc.add_argument("--define", action="append", default=[])
    pc.add_argument("--lang-version", default=DEFAULT_LANG_VERSION); pc.add_argument("--target", choices=("exe", "library"), default="exe")
    pc.add_argument("--host-os", choices=("auto", "windows", "macos", "linux"), default="auto")
    pc.add_argument("--search-roots", nargs="*", default=None); pc.add_argument("--write-runtimeconfig", action="store_true")
    pa = sub.add_parser("audit-unity-args", help="Audit headless Unity CLI arguments for -nographics, -quit, and log-handle traps.")
    pa.add_argument("--cmd-json", default=None); pa.add_argument("--workspace-root", default=None)
    pa.add_argument("--allow-nographics", action="store_true"); pa.add_argument("--out-json", default=None)
    pa.add_argument("--args", nargs=argparse.REMAINDER, default=[])
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    if args.command == "route-unity":
        paths = list(args.paths)
        if args.paths_file: paths.extend(parse_changed_paths_bytes(Path(args.paths_file).read_bytes()))
        if args.git_diff_base: paths.extend(collect_git_changed_paths(args.git_diff_base, Path(args.repo_root) if args.repo_root else None))
        cfg = json.loads(Path(args.config_json).read_text(encoding="utf-8")) if args.config_json else None
        res, rc = route_unity_tests(paths, config=cfg), 0
    elif args.command == "find-blender":
        res = find_blender(blender_path=args.blender_path, min_version=args.min_version, host_os=args.host_os, search_roots=args.search_roots)
        rc = 0 if res["found"] else 1
    elif args.command == "build-roslyn-cmd":
        res = build_roslyn_command(args.sources, args.out_dll, dotnet_exe=args.dotnet_exe, csc_dll=args.csc_dll, unity_editor=args.unity_editor, runtime_dir=args.runtime_dir, runtime_version=args.runtime_version, extra_refs=args.extra_refs, defines=tuple(args.define) if args.define else ("NETCOREAPP",), lang_version=args.lang_version, target=args.target, host_os=args.host_os, search_roots=args.search_roots, write_runtimeconfig=args.write_runtimeconfig)
        rc = 0 if res["valid"] else 1
    else:
        u_args = [a for a in (args.args or []) if a != "--"]
        if args.cmd_json:
            raw = Path(args.cmd_json).read_text(encoding="utf-8") if Path(args.cmd_json).is_file() else args.cmd_json
            u_args = list(json.loads(raw)) + u_args
        res = audit_unity_args(u_args, workspace_root=args.workspace_root, allow_nographics=args.allow_nographics)
        rc = 0 if res["valid"] else 1
    if args.out_json:
        out = Path(args.out_json); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
