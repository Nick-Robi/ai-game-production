from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.visual_pipeline import decode_png

VIEWS = ("front", "right", "back", "left")
LANDMARKS = ("eyes", "shoulders", "hips", "knees")
GATES = {
    "sketches": ("art_director", "game_director", "a b c", "shape_language thumbnail_read"),
    "design": ("character_artist", "art_director", "model_sheet detail_callouts", "identity construction"),
    "turnaround": ("character_artist", "art_director", "front right back left", "proportions asymmetry orbit_continuity"),
    "clay": ("character_artist", "art_director", "clay_views silhouette_overlay", "mass_balance negative_space"),
    "sculpt": ("character_artist", "art_director", "neutral_turntable planes_closeup", "anatomy form_hierarchy"),
    "retopo": ("technical_artist", "technical_animator", "wireframe flexion_sheet", "joint_loops facial_flow volume_retention"),
    "uv": ("technical_artist", "art_director", "layout checker", "density seams_overlap"),
    "bake": ("technical_artist", "art_director", "normal ao cage_comparison", "projection tangent_seams"),
    "texture": ("technical_artist", "art_director", "albedo orm relight", "material_response palette"),
    "skin": ("technical_animator", "gameplay_animator", "weights extreme_poses", "shoulder_twist facial_range"),
    "animation": ("gameplay_animator", "technical_animator", "contact_sheet loop_boundary", "timing contacts_root_motion"),
    "engine": ("technical_artist", "qa_lead", "runtime_capture playback", "scene_parity frame_budget"),
}


def template():
    stages = []
    for name, (owner, reviewer, files, criteria) in GATES.items():
        stages.append({
            "stage": name, "owner_role": owner, "author": "", "recipe": "",
            "files": {key: f"{name}/{key}.png" for key in files.split()},
            "review": {"role": reviewer, "reviewer": "", "decision": "HOLD", "digest": "",
                       "observations": dict.fromkeys(criteria.split(), "")},
        })
    stages[1]["selected"] = ""
    stages[2]["mode"] = "orbit"
    stages[2]["files"]["video"] = "turnaround/orbit.mp4"
    stages[2]["heights"] = {view: dict.fromkeys(LANDMARKS) for view in VIEWS}
    return {"character": "", "stages": stages}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prose(value):
    return isinstance(value, str) and len(set(value.casefold().split())) >= 4


def identity(value):
    require(isinstance(value, str) and value.strip(), "missing identity")
    return "".join(value.casefold().split())


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def evidence(root, raw, video):
    require(isinstance(raw, str) and not Path(raw).anchor, "expected relative evidence path")
    path = (root / raw).resolve(strict=True)
    require(path.is_relative_to(root) and path.is_file(), "evidence outside review directory")
    if video:
        with path.open("rb") as stream:
            require(path.suffix.lower() == ".mp4" and stream.read(8)[4:] == b"ftyp", "expected MP4")
            stream.seek(0)
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov", "-select_streams", "v:0",
                 "-count_frames", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)],
                capture_output=True, text=True, timeout=120, check=True,
            )
            require(not result.stderr and int(result.stdout) >= 8, "invalid orbit video")
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            return digest, digest
    image = decode_png(path)
    pixels = image["pixels"]
    require(min(image["width"], image["height"]) >= 64 and len(pixels) == image["width"] * image["height"],
            "invalid review image dimensions")
    require(len({p[:3] for p in pixels if p[3]}) > 1, "blank review image")
    visual = hashlib.sha256(bytes(channel for pixel in pixels for channel in pixel)).hexdigest()
    return visual, hashlib.sha256(path.read_bytes()).hexdigest()


def turnaround(row):
    require(row["mode"] in ("orbit", "orthos"), "expected orbit or orthos")
    heights = row["heights"]
    require(set(heights) == set(VIEWS), "missing view")
    for view in VIEWS:
        points = heights[view]
        require(set(points) == set(LANDMARKS), "missing landmarks")
        last = 1
        for key in LANDMARKS:
            value = points[key]
            require(type(value) in (int, float) and 0 < value < last, f"{view}: invalid {key}")
            last = value
    for key in LANDMARKS:
        values = [heights[v][key] for v in VIEWS]
        require(max(values) - min(values) <= 0.020000001, f"{key} drift exceeds 2%")
    return {"video"} if row["mode"] == "orbit" else set()


def check(packet, root, through="engine", prepare=False):
    rows = packet["stages"]
    previous = fingerprint(identity(packet["character"]))
    seen = set()
    require(isinstance(rows, list) and len(rows) <= len(GATES), "invalid stage list")
    for index, (name, (owner, role, files, criteria)) in enumerate(GATES.items()):
        row = rows[index]
        require(row["stage"] == name and row["owner_role"] == owner, f"expected {name} by {owner}")
        require(prose(row["recipe"]), f"{name}: missing reproducible recipe")
        author = identity(row["author"])
        expected = set(files.split())
        if name == "design":
            require(row["selected"] in ("a", "b", "c"), "select an explored sketch")
        if name == "turnaround":
            expected.update(turnaround(row))
        require(set(row["files"]) == expected, f"{name}: expected {sorted(expected)}")
        hashes = {}
        for key, raw in row["files"].items():
            digest, hashes[key] = evidence(root, raw, key == "video")
            require(digest not in seen, f"{name}: reused evidence")
            seen.add(digest)
        submission = {k: v for k, v in row.items() if k != "review"}
        digest = fingerprint([previous, submission, hashes])
        if prepare and name == through:
            return {"status": "HOLD", "stage": name, "digest": digest}
        review = row["review"]
        require(review["role"] == role and identity(review["reviewer"]) != author,
                f"{name}: independent {role} required")
        require(review["digest"] == digest, f"{name}: stale review")
        notes = review["observations"]
        require(set(notes) == set(criteria.split()) and all(prose(v) for v in notes.values())
                and all(any(key in note.split() for key in expected) for note in notes.values())
                and len(set(notes.values())) == len(notes), f"{name}: distinct observations required")
        require(review["decision"] == "PASS", f"{name}: approval required")
        previous = fingerprint([digest, review])
        if name == through:
            return {"status": "PASS", "through": name, "receipt": previous}
    raise ValueError("unknown gate")


def main(argv=None):
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("packet", type=Path, nargs="?")
    source.add_argument("--template", action="store_true")
    parser.add_argument("--through", choices=GATES, default="engine")
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args(argv)
    if args.template:
        print(json.dumps(template(), indent=2))
        return 0
    try:
        path = args.packet.resolve(strict=True)
        result = check(json.loads(path.read_text(encoding="utf-8-sig")), path.parent, args.through, args.prepare)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, struct.error,
            subprocess.SubprocessError, zlib.error, OverflowError, RecursionError) as exc:
        result = {"status": "FAIL", "error": str(exc)}
    print(json.dumps(result))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
