import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys


HERE = Path(__file__).resolve().parent


def parse(argv):
    parser = argparse.ArgumentParser(description="Local Blender character review")
    parser.add_argument("--blender", default=shutil.which("blender"))
    parser.add_argument("--gpu-device", help="Vulkan device index or ID for this process only")
    commands = parser.add_subparsers(dest="action", required=True)
    watch = commands.add_parser("watch", help="Open a live read-only preview of published mesh stages")
    watch.add_argument("folder", type=Path)
    for action in ("compare", "guide", "rig"):
        cmd = commands.add_parser(action)
        cmd.add_argument("scene", type=Path)
        cmd.add_argument("output", type=Path, help="New directory for this review")
        if action == "compare":
            cmd.add_argument("--source", required=True)
            cmd.add_argument("--cage", required=True)
            cmd.add_argument("--prepare", action="store_true", help="Fit and unwrap a copy before checking")
            cmd.add_argument("--new-uv", action="store_true", help="With --prepare, unwrap a separate UV layer")
            cmd.add_argument("--transfer", action="store_true", help="With --prepare, sample sculpt normals on the copy")
            cmd.add_argument("--watch-dir", type=Path)
            cmd.add_argument("--render", action="store_true", help="Capture matched workbench views")
        else:
            cmd.add_argument("--mesh", required=True)
            cmd.add_argument("--joints", type=Path)
            cmd.add_argument("--pose", type=Path)
            if action == "rig":
                cmd.add_argument("--suite", type=Path, help="Named poses to evaluate individually from rest")
    return parser.parse_args(argv)


def launch(argv):
    args = parse(argv)
    if not args.blender:
        raise ValueError("Install Blender 5.3 or pass --blender before the subcommand")
    cmd = [args.blender, "--factory-startup", "--disable-autoexec"]
    if args.gpu_device:
        cmd.extend(["--gpu-backend", "vulkan", "--gpu-device", args.gpu_device])
    if args.action in ("compare", "rig"):
        cmd.append("--background")
    cmd.extend(["--python-exit-code", "1", "--python", str(HERE / "session.py"), "--", *argv])
    return subprocess.call(cmd)


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def read(path):
    if not path:
        return None
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict) or not value:
        raise ValueError(f"Expected a non-empty object in {path}")
    json.dumps(value, allow_nan=False)
    return value


if __name__ == "__main__":
    sys.exit(launch(sys.argv[1:]))
