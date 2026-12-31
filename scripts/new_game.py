import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

SCRIPT = Path(__file__).resolve()
STUDIO = SCRIPT.parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(STUDIO))

CHOICES = {
    "engine": ["godot", "unity", "unreal", "web", "custom"],
    "mode": ["ai_first_autonomous", "hybrid_ai", "human_only"],
    "dimensions": ["2d", "3d"],
    "features": ["procedural", "multiplayer", "narrative", "persistent_world"],
}
FIELDS = "owner title slug seed genre scope art budget platforms".split() + list(CHOICES)
BRANCHES = ["refs/heads/main", "refs/heads/staging"]


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate(brief):
    require(isinstance(brief, dict) and set(brief) == set(FIELDS), f"Expected fields {FIELDS}")
    for key, value in brief.items():
        if key in ("features", "platforms"):
            require(isinstance(value, list) and (value or key == "features"), key)
            values = value
        else:
            values = [value]
        for item in values:
            require(isinstance(item, str) and item.strip() and item == item.strip() and item.isprintable(), key)
            require(key not in CHOICES or item in CHOICES[key], key)
        require(len(set(values)) == len(values), key)
    require(re.fullmatch(r"[A-Za-z0-9]+(-[A-Za-z0-9]+)*", brief["owner"]) and len(brief["owner"]) <= 39, "owner")
    slug = brief["slug"]
    require(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug) and len(slug) <= 100, "slug")
    require(not re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d|win", slug), "reserved slug")
    require(re.fullmatch(r"[\w][\w .,'-]*", brief["title"]), "Use a plain project title")


class MissingExecutable(ValueError):
    pass


def run(root, *args, data=None):
    exe = shutil.which(args[0])
    if not exe:
        raise MissingExecutable(f"Missing {args[0]} on PATH")
    exe = os.path.abspath(exe)
    if Path(exe).suffix.lower() in (".bat", ".cmd"):
        require(all(not re.search(r'[&|<>^%!"\r\n()]', s) for s in (exe, *args)), "Unsafe shell argument")
    result = subprocess.run([exe, *args[1:]], cwd=root, input=data, capture_output=True,
                            encoding="utf-8", errors="replace", check=False)
    if result.returncode:
        raise RuntimeError(f"{args[:2]} failed ({result.returncode}) {result.stderr.strip()}")
    return result.stdout.rstrip("\r\n")


@contextmanager
def locked(folder):
    with (folder / "launch.lock").open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def command(root, action):
    args = [sys.executable, "-B", str(SCRIPT), action, str(root)]
    if os.name == "nt":
        return "& " + " ".join("'" + s.replace("'", "''") + "'" for s in args)
    import shlex
    return shlex.join(args)


def video_ready():
    binary = shutil.which("ffprobe")
    if not binary or Path(binary).suffix.lower() in (".cmd", ".bat"):
        return False
    try:
        probe = subprocess.run([binary, "-version"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0 and probe.stdout.startswith("ffprobe version ")


def turnaround_readiness(brief):
    if brief["dimensions"] != "3d":
        return
    if video_ready():
        print("360-degree turnaround video ready (FFprobe detected). Still images are also supported.")
    else:
        print("Optional FFprobe unavailable in this process. Continue with orthographic turnarounds.")
        print("Set the turnaround stage mode to orthos, remove files.video and supply front, right, back and left PNGs.")
        print("For video, install FFmpeg including FFprobe on the host PATH, then restart T3 or your terminal")
        print("and verify with ffprobe -version. Keep binaries outside the project and game builds.")


def interview(root):
    return f"""Grill Me about my new game
Act as game director. Ask one question at a time. Start with the player fantasy.
Explore what players do repeatedly, the camera and visual style, target devices,
team constraints and what to cut first. Propose a working title and two alternatives
from the fantasy. Recommend a genre, dimensions and engine, with reasons.
Explain which specialists will be needed, how to test the riskiest assumption
in a small prototype, and how to measure success. Use the genre and mechanics
to select the feature flags. Include the loop and prototype in scope. Adapt to my answers,
skip answered questions, recommend concrete tradeoffs for the 30-second loop,
art, platform constraints, engine, production mode, budget and scope.
For procedural worlds ask about replayability. For multiplayer clarify online
scope. For narrative clarify authorship. Keep unresolved M0 gates open.
For mobile targets (iOS, iPhone, iPad or Android), ask about min-spec devices,
30/60 fps, touch and controller support, orientation, monetization and account model.
Record these answers in scope. Present mobile setup notes before confirmation.
On cancellation stop immediately without provisioning. Leave {root} empty.
Write UTF-8 JSON to {root.parent / 'brief.json'} with exactly these keys
{FIELDS}. Use nonempty single-line strings except nonempty platforms array
and features array (possibly empty). Allowed values {json.dumps(CHOICES)}.
Use plain title, GitHub owner and unique lowercase hyphenated repository slug.
Run this command from the empty workspace
{command(root, 'review')}
Present the exact reviewed JSON, owner/slug and any turnaround readiness guidance. Ask for explicit confirmation
to create the private GitHub repository, push main and staging and register
Linux runners plus Windows runners for Windows targets. Changed answers invalidate
confirmation. Review and ask again. Only after confirmation use the reviewed digest
{command(root, 'finish')} --approve <digest>
Report results and any resume command. Never bypass a failed check."""


def mobile_notes(brief):
    from scripts.game_guard import is_mobile

    if is_mobile(brief):
        from scripts.mobile_audit_helpers import MOBILE_SETUP_PREREQUISITES

        print("Mobile setup scaffolds both iOS and Android stores. Only the approved platforms are in scope."
              " Scaffolding grants no additional release approval.")
        print("Per-project prerequisites (not preinstalled by New-Game)", *MOBILE_SETUP_PREREQUISITES, sep="\n")
        print("Inspect doctor JSON for missing_tools even on exit 0. Use the pinned studio checkout for"
              " release_compliance_pipeline.py, grading_rubric.py, telemetry and autonomous QA.")


def check_paths(root, paths):
    require(paths and len(set(paths)) == len(paths), "Missing or duplicate install paths")
    for name in paths:
        path = root / name
        require(path.is_file() and path.resolve() == path and path.relative_to(root).as_posix() == name, name)
        require(path.stat().st_nlink == 1, f"Unexpected hard link {name}")
        require(not any(part.lower() in (".git", ".ssh", ".aws") for part in Path(name).parts), name)
        require(not re.search(r"(^|/)(\.env.*|\.netrc|\.npmrc|\.git-credentials|id_rsa|id_ed25519|credentials.*|secrets?\.json|launch\.json|brief\.json|.*\.(pem|key|pfx|p12))$", name, re.I), name)


def git(root, *args, data=None):
    return run(root, "git", "--literal-pathspecs", *args, data=data)


def stage(root, paths):
    check_paths(root, paths)
    git(root, "add", "-f", "--pathspec-from-file=-", "--pathspec-file-nul", data="\0".join(paths) + "\0")
    entries = git(root, "ls-files", "-s", "-z").split("\0")[:-1]
    require(sorted(e.split("\t", 1)[1] for e in entries) == sorted(paths), "Index differs from install list")
    require(all(e.startswith(("100644 ", "100755 ")) for e in entries), "Unexpected link or gitlink")
    return git(root, "write-tree")


class Launch:
    def __init__(self, root, state):
        self.root = root
        self.state = state

    def save(self, **updates):
        self.state.update(updates)
        path = self.root.parent / "launch.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.state), encoding="utf-8")
        temp.replace(path)

    def start(self):
        if self.state["local"]:
            print(self.root.parent / "brief.json", FIELDS, CHOICES)
            print(command(self.root, "review"))
            return
        path = str(self.root)
        pending = self.state.get("pending")
        if not self.state.get("project"):
            if pending == "add":
                run(self.root, "t3", "thread", "list", "--project", path, "--json")
            else:
                self.save(pending="add")
                run(self.root, "t3", "project", "add", path)
            self.save(project=True, pending=None)
        if pending == "thread":
            rows = json.loads(run(self.root, "t3", "thread", "list", "--project", path, "--json"))
            rows = rows if isinstance(rows, list) else rows["threads"]
            require(len(rows) == 1, "Ambiguous interview. Inspect T3 before proceeding")
            thread = rows[0].get("threadId") or rows[0]["id"]
        else:
            self.save(pending="thread")
            thread = run(self.root, "t3", "thread", "start", path, "-", data=interview(self.root))
        require(isinstance(thread, str) and len(thread.split()) == 1, "Missing T3 thread ID")
        self.save(thread=thread, pending=None)
        print("Interview thread", thread)

    def prepare(self, brief):
        from scripts import game_inheritance
        root = self.root
        if not self.state.get("tree"):
            require(not any(root.iterdir()), "Workspace occupied. Preserve edits and use a fresh launch")
            if not self.state["local"]:
                self.save(pending="rename")
                run(root, "t3", "project", "rename", str(root), brief["title"])
            self.save(pending="install")
            git(root, "init", "-b", "setup")
            paths = game_inheritance.install(root, brief)
            game_inheritance.verify(root)
            self.save(tree=stage(root, paths), pending="commit")
        require((root / ".git").is_dir() and (root / ".git").resolve() == root / ".git", "Invalid Git root")
        require(git(root, "branch", "--show-current") == "setup", "Changed setup branch")
        require(git(root, "write-tree") == self.state["tree"], "Changed index")
        git(root, "diff", "--exit-code")
        if not git(root, "branch", "--list", "setup"):
            require(not self.state.get("commit"), "Missing setup branch")
            git(root, "commit", "-m", "Initialize game from approved studio brief")
        sha = git(root, "rev-parse", "HEAD")
        require(git(root, "rev-parse", "HEAD^{tree}") == self.state["tree"], "Unexpected commit tree")
        require(sha == self.state.get("commit", sha) and git(root, "rev-list", "--count", "HEAD") == "1", "Changed HEAD")
        self.save(commit=sha, pending="refs")
        for ref in BRANCHES:
            if not git(root, "branch", "--list", ref.split("/")[-1]):
                git(root, "branch", ref.split("/")[-1], sha)
            require(git(root, "rev-parse", ref) == sha, f"Changed {ref}")
        require(not git(root, "status", "--porcelain"), "Workspace changed")

    def publish(self, brief):
        root = self.root
        repo = f"{brief['owner']}/{brief['slug']}"
        url = f"https://github.com/{repo}.git"
        if "marker" not in self.state or (self.state.get("create_not_started") and not self.state.get("repo_id")):
            marker = self.state.get("marker") or "Studio launch " + uuid.uuid4().hex
            self.save(marker=marker, pending="create", create_not_started=False)
            try:
                run(root, "gh", "repo", "create", repo, "--private", "--description", marker)
            except (MissingExecutable, FileNotFoundError, PermissionError):
                self.save(create_not_started=True)
                raise
        info = json.loads(run(root, "gh", "repo", "view", repo, "--json", "nameWithOwner,id,visibility,description,url"))
        require(info["visibility"] == "PRIVATE" and info["nameWithOwner"] == repo and info["url"] == url[:-4],
                "Expected exact private GitHub repository")
        require(info["id"] and info["id"] == self.state.get("repo_id", info["id"])
                and info["description"] == self.state["marker"], "Repository identity mismatch")
        self.save(repo_id=info["id"], pending="push")
        if "origin" not in git(root, "remote").splitlines():
            git(root, "remote", "add", "origin", url)
        for flags in [(), ("--push",)]:
            require(git(root, "remote", "get-url", *flags, "--all", "origin") == url, "Unexpected destination")
        refs = git(root, "ls-remote", "--refs", "origin", *BRANCHES)
        expected = {f"{self.state['commit']}\t{ref}" for ref in BRANCHES}
        if not refs and not self.state.get("pushed"):
            git(root, "push", "--atomic", "origin", *(f"{self.state['commit']}:{ref}" for ref in BRANCHES))
        else:
            require(set(refs.splitlines()) == expected, "Unexpected remote refs")
        self.save(pushed=True, pending="runner")
        args = ["-IncludeWindows"] if any(re.search(r"\bwin(?:dows|32|64)?\b", p, re.I) for p in brief["platforms"]) else []
        run(root, "ci-runner-setup", "-Repo", repo, *args)
        self.save(registered=True)

    def finish(self, action, approval):
        brief = json.loads((self.root.parent / "brief.json").read_text(encoding="utf-8-sig"))
        validate(brief)
        summary = json.dumps(brief, sort_keys=True, indent=2, ensure_ascii=False)
        digest = hashlib.sha256(summary.encode()).hexdigest()
        require(self.state.get("approved", digest) == digest, "Changed approved brief. Start a new launch")
        turnaround_readiness(brief)
        if action == "review":
            self.save(reviewed=digest)
            print(summary, f"{brief['owner']}/{brief['slug']}", sep="\n")
            mobile_notes(brief)
            print(command(self.root, "finish"), "--approve", digest)
            return
        if action == "finish":
            require(approval == digest == self.state.get("reviewed"), "Review and confirm the exact brief first")
            self.save(approved=digest)
        require(self.state.get("approved") == digest, "Awaiting owner confirmation")
        if not self.state.get("done"):
            self.prepare(brief)
            if not self.state["local"] and not self.state.get("registered"):
                self.publish(brief)
            self.save(done=True, pending=None)
        print("Local" if self.state["local"] else "Private GitHub + runners", brief["owner"], brief["slug"],
              self.state["commit"], "main staging", self.root)
        mobile_notes(brief)


def upgrade_plan(root):
    from scripts import game_guard, game_inheritance
    current = game_guard.read(root, game_guard.MANIFEST)
    require(current["version"] == 1, "Unsupported inheritance version")
    validate(current["brief"])
    candidate = Path(tempfile.mkdtemp(prefix="studio-upgrade-", dir=root.parent))
    print("Upgrade candidate", candidate, flush=True)
    git(candidate, "init", "-b", "setup")
    game_inheritance.install(candidate, current["brief"])
    game_inheritance.verify(candidate)
    proposed = game_guard.read(candidate, game_guard.MANIFEST)
    old, new = current["files"], proposed["files"]
    print("Studio", current["studio"]["sha"], "->", proposed["studio"]["sha"])
    print("Rehab kit", current["rehab"]["kit_sha"], "->", proposed["rehab"]["kit_sha"])
    for name in sorted(new):
        if new[name] == old.get(name):
            continue
        path = root / name
        if path.resolve() != path or path.is_symlink():
            label = "conflict"
        elif not path.exists() and name not in old:
            label = "add"
        elif path.is_file() and game_guard.digest(path) == old.get(name):
            label = "update"
        else:
            label = "conflict"
        print(label, name)
    for name in sorted(old.keys() - new.keys()):
        print("retained", name)
    print("Review the candidate before applying changes. The existing game is unchanged.")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "review", "finish", "resume", "upgrade-plan"])
    parser.add_argument("root", type=Path, nargs="?")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--approve")
    args = parser.parse_args(argv)
    launch = None
    try:
        require(not any(os.getenv(k) for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")), "Unset Git overrides")
        if args.action == "start":
            default_root = STUDIO.parent if os.name == "nt" else Path.home() / "Games"
            base = (args.root or default_root).resolve()
            require(not base.is_relative_to(STUDIO), "Choose a location outside the studio")
            base.mkdir(parents=True, exist_ok=True)
            root = Path(tempfile.mkdtemp(prefix="studio-", dir=base)) / "game"
            root.mkdir()
        else:
            require(args.root and not args.local, "Specify the launch workspace")
            root = args.root.resolve(strict=True)
        if args.action == "upgrade-plan":
            upgrade_plan(root)
            return 0
        print("Workspace", root, flush=True)
        with locked(root.parent):
            if args.action == "start":
                launch = Launch(root, {})
                launch.save(root=str(root), local=args.local)
            else:
                state = json.loads((root.parent / "launch.json").read_text(encoding="utf-8"))
                require(state["root"] == str(root), "Workspace mismatch")
                launch = Launch(root, state)
            if not launch.state["local"] and not launch.state.get("thread"):
                require(args.action in ("start", "resume"), "Resume interview setup first")
                launch.start()
            elif args.action == "start":
                launch.start()
            elif args.action == "resume" and not launch.state.get("approved"):
                print("Awaiting confirmation", launch.state.get("thread", ""), command(root, "review"))
            else:
                launch.finish(args.action, args.approve)
        return 0
    except (ValueError, OSError, RuntimeError, KeyError, ImportError, subprocess.SubprocessError) as error:
        print("HOLD", error, file=sys.stderr)
        if launch:
            print("Pending", launch.state.get("pending"), command(launch.root, "resume"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
