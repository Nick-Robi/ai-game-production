from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}")


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def parse_jobs(text: str) -> dict[str, dict]:
    # WHY(compat): PyYAML is not installed by CI, so `parse_jobs` reads only the shape these workflows use.
    lines = text.splitlines()
    jobs: dict[str, dict] = {}
    job: dict | None = None
    step: dict | None = None
    parent = ""
    i = lines.index("jobs:") + 1
    while i < len(lines):
        line = lines[i]
        i += 1
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        depth = indent_of(line)
        if depth == 0:
            break
        if depth == 2:
            job = {"runs_on": "", "steps": []}
            jobs[stripped.rstrip(":")] = job
            step = None
            continue
        if depth == 6 and stripped.startswith("- "):
            step = {"env": {}}
            job["steps"].append(step)
            stripped, depth = stripped[2:], 8
        key, _, value = stripped.partition(":")
        value = value.strip()
        if depth == 4 and key == "runs-on":
            job["runs_on"] = value
        if step is None or depth < 8:
            continue
        if depth == 8:
            if value in ("|", ">"):
                block = []
                while i < len(lines) and (not lines[i].strip() or indent_of(lines[i]) > 8):
                    block.append(lines[i])
                    i += 1
                value = textwrap.dedent("\n".join(block)).strip("\n") + "\n"
            if key != "env":
                step[key] = value
            parent = key
        elif depth == 10 and parent == "env":
            step["env"][key] = value
    return jobs


def gating_workflows() -> list[Path]:
    return sorted(p for p in WORKFLOWS.glob("*.yml") if re.search(r"^  pull_request:", p.read_text(), re.M))


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def expand(value: str, context: dict[str, str]) -> str:
    def resolve(match: re.Match) -> str:
        options = [part.strip() for part in match.group(1).split("||")]
        known = [context[o] for o in options if o in context]
        if not known:
            sys.exit(f"ci_local: no local value for ${{{{{match.group(1)}}}}}; teach scripts/ci_local.py about it")
        return known[0]

    return EXPRESSION.sub(resolve, value)


def runs_in_pull_request(condition: str) -> bool:
    if condition in ("", "github.event_name == 'pull_request'"):
        return True
    sys.exit(f"ci_local: cannot evaluate step condition `{condition}`; teach scripts/ci_local.py about it")


def python_shim() -> str:
    # WHY(platform): workflows call `python`, which macOS does not ship.
    shim = Path(tempfile.mkdtemp(prefix="ci-local-"))
    if os.name != "nt":
        (shim / "python").symlink_to(sys.executable)
    return str(shim)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the pull-request CI jobs from .github/workflows locally.")
    parser.add_argument("--job", action="append", help="run only these job ids")
    parser.add_argument("--base", default="main", help="branch the change targets (default: main)")
    parser.add_argument("--list", action="store_true", help="list jobs and steps without running them")
    parser.add_argument("--keep-going", action="store_true", help="run remaining steps after a failure")
    args = parser.parse_args()

    on_windows = os.name == "nt"
    plan = []
    for workflow in gating_workflows():
        for job_id, job in parse_jobs(workflow.read_text()).items():
            if args.job and job_id not in args.job:
                continue
            if ("windows" in job["runs_on"]) != on_windows and not args.list:
                continue
            plan.append((workflow.name, job_id, job))
    if not plan:
        print("ci_local: no matching jobs", file=sys.stderr)
        return 2

    if args.list:
        for name, job_id, job in plan:
            print(f"{name} :: {job_id} ({job['runs_on']})")
            for step in job["steps"]:
                label = step.get("name") or step.get("uses") or step.get("run", "").splitlines()[0]
                print(f"    {'skip (action)' if 'uses' in step else 'run'}: {label}")
        return 0

    try:
        git("fetch", "--quiet", "origin", args.base)
    except subprocess.CalledProcessError:
        print(f"ci_local: could not fetch origin/{args.base}; using the local copy", file=sys.stderr)
    base_sha = git("merge-base", "HEAD", f"origin/{args.base}")
    context = {
        "github.base_ref": args.base,
        "github.event.pull_request.base.sha": base_sha,
    }
    env = dict(os.environ, CI="true", PATH=python_shim() + os.pathsep + os.environ["PATH"])
    windows_shell = shutil.which("pwsh") or shutil.which("powershell") or "powershell"
    shell = [windows_shell, "-NoProfile", "-Command"] if on_windows else ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c"]
    if not on_windows and not shutil.which("node"):
        print("ci_local: node is not on PATH; node steps will fail", file=sys.stderr)

    failures = []
    for name, job_id, job in plan:
        print(f"\n=== {name} :: {job_id}", flush=True)
        for step in job["steps"]:
            if "run" not in step or not runs_in_pull_request(step.get("if", "")):
                continue
            label = step.get("name") or step["run"].splitlines()[0]
            print(f"--- {label}", flush=True)
            step_env = dict(env, **{k: expand(v, context) for k, v in step["env"].items()})
            if subprocess.run([*shell, expand(step["run"], context)], cwd=ROOT, env=step_env).returncode:
                failures.append(f"{job_id}: {label}")
                if not args.keep_going:
                    break
        if failures and not args.keep_going:
            break

    print("\nci_local: " + ("FAILED\n  " + "\n  ".join(failures) if failures else "all steps passed"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
