"""Blender visible-mesh sampler. JSON files are shared with check-world.mjs."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("world", type=Path)
parser.add_argument("routes", type=Path)
parser.add_argument("--height", type=float)
parser.add_argument("--radius", type=float)
parser.add_argument("--spacing", type=float, default=0.1)
parser.add_argument("--step", type=float, default=0.217, help="Geometry tolerance, in metres")
cfg = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
world = json.loads(cfg.world.read_text(encoding="utf-8-sig"))
paths = json.loads(cfg.routes.read_text(encoding="utf-8-sig"))
player = world.get("player", {})
if cfg.height is None:
    cfg.height = player.get("height", 1.8 if world.get("version") else 1.86)
if cfg.radius is None:
    cfg.radius = player.get("radius", 0.32 if world.get("version") else 0.247)
if not (cfg.height > cfg.step > 0 and cfg.spacing > 0 and cfg.radius >= 0):
    parser.error("Require height > step > 0, spacing > 0 and radius >= 0")
max_step = player.get("step", .35 if world.get("version") else .36)
dg = bpy.context.evaluated_depsgraph_get()
issues = defaultdict(list)

def height(x, z, last):
    best, result = max_step + 1e-6, None
    for f in world["floors"]:
        if not (f["x"]-1e-6 <= x <= f["X"]+1e-6 and f["z"]-1e-6 <= z <= f["Z"]+1e-6):
            continue
        axis = f.get("axis", "")
        h = f["y"]
        if axis:
            t = ((x if axis == "x" else z) - f[axis]) / (f[axis.upper()] - f[axis])
            h += t * (f["end"] - h)
        diff = abs(h-last)
        if diff < best or (axis and diff <= max_step):
            result, best = h, diff
    if result is None:
        raise ValueError(f"No continuous surface at x={x:.3f} z={z:.3f} from y={last:.3f}")
    return result

def test(x, z, h):
    radius = cfg.radius
    for a, b in [(0,0), (radius,0), (-radius,0), (0,radius), (0,-radius)]:
        ground = height(x+a, z+b, h)
        origin = Vector((x+a, -z-b, ground+cfg.step))
        hit, point, _, _, obj, _ = bpy.context.scene.ray_cast(
            dg, origin, Vector((0,0,1)), distance=cfg.height-cfg.step)
        if hit:
            issues["intrusion:"+obj.name].append((x,z,h,point.z))
        if not (a or b) and not bpy.context.scene.ray_cast(
                dg, origin, Vector((0,0,-1)), distance=2*cfg.step)[0]:
            issues["missing_ground"].append((x,z,h))

count = skipped = 0
for index, path in enumerate(paths):
    if len(path) < 2:
        raise ValueError(f"Route {index+1} needs two points")
    for i, p in enumerate(path):
        if not (len(p)==3 or (i==len(path)-1 and len(p)==4 and p[3] is False)):
            raise ValueError(f"Invalid waypoint on route {index+1}")
    previous = path[0][2]
    for start, end in zip(path, path[1:]):
        if len(end)==4:
            skipped += 1
            continue
        n = max(1, math.ceil(math.dist(start,end)/cfg.spacing))
        for j in range(n+1):
            x, z = (start[k]+(end[k]-start[k])*j/n for k in (0,1))
            previous = height(x,z,previous)
            if (j==0 and abs(previous-start[2])>.02) or (j==n and abs(previous-end[2])>.02):
                raise ValueError(f"Unexpected elevation on route {index+1} at {x}, {z}")
            test(x,z,previous)
            count += 1
for name,x,z,y in world.get("spots",[]):
    if abs(height(x,z,y)-y)>.02:
        raise ValueError("Wrong spot elevation at "+name)
    test(x,z,y)
    count += 1
for key, samples in issues.items():
    print("ISSUE",key,len(samples),[tuple(round(v,2) for v in row) for row in samples[:5]])
print("CHECKPOINTS",count,"issues",len(issues),"blocked segments skipped",skipped)
if not count or issues:
    raise RuntimeError("Missing samples or failed clearance checks")
