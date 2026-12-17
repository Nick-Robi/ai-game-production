import json
from types import SimpleNamespace
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import guided_rig as rigging


def humanoid():
    cells = set()
    for x0, x1, z0, z1, d in [
        (-4, 4, 18, 32, 2),
        (-3, 3, 32, 40, 3),
        (-20, 20, 29, 33, 2),
        (-4, -1, 0, 18, 2),
        (1, 4, 0, 18, 2),
    ]:
        cells.update((x, y, z) for x in range(x0, x1) for y in range(-d, d) for z in range(z0, z1))
    vertices = {}
    faces = []
    for origin in sorted(cells):
        for axis in range(3):
            for step in (-1, 1):
                point = list(origin)
                point[axis] += step
                if tuple(point) in cells:
                    continue
                point[axis] = origin[axis] + int(step > 0)
                face = []
                for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    point[(axis + 1) % 3] = origin[(axis + 1) % 3] + a
                    point[(axis + 2) % 3] = origin[(axis + 2) % 3] + b
                    face.append(vertices.setdefault(tuple(point), len(vertices)))
                faces.append(face[::step])
    data = bpy.data.meshes.new("T pose")
    data.from_pydata([Vector(v) / 20 for v in vertices], [], faces)
    obj = bpy.data.objects.new("Character", data)
    bpy.context.collection.objects.link(obj)
    obj.location = (2, -3, 1)
    obj.scale = (1.2, 0.9, 1.05)
    obj.rotation_euler = (0.12, 0.22, 0.51)
    obj.vertex_groups.new(name="Original").add([0], 1, "REPLACE")
    bpy.context.view_layer.objects.active = obj
    bpy.context.view_layer.update()
    return obj


def points(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = evaluated.to_mesh()
    try:
        return np.array([evaluated.matrix_world @ v.co for v in data.vertices])
    finally:
        evaluated.to_mesh_clear()


def difference(a, b):
    return float(np.linalg.norm(a - b, axis=1).max())


def weights(mesh):
    return [[(g.group, g.weight) for g in v.groups] for v in mesh.data.vertices]


def check(report, status="PASS"):
    json.dumps(report, allow_nan=False)
    assert report["status"] == status, report
    return report["metrics"]


def corrections(rig, skin, marker, pose):
    original = rigging.read_joints(rig)
    start = points(skin)
    old_weights = weights(skin)
    lines = next(o for o in bpy.context.scene.objects if o.get("studio_rig") == rig and o.type == "CURVE")
    paths = points(lines)
    marker.location.z += 0.055
    bpy.context.view_layer.objects.active = marker
    bpy.context.view_layer.update()
    assert difference(paths, points(lines)) > 0.04
    assert bpy.ops.studio.apply_joints() == {"FINISHED"}
    after = points(skin)
    changed = difference(start, after)
    assert changed > 0.005 and weights(skin) != old_weights
    assert (rig.data.bones["wrist.L"].head_local - marker.location).length < 1e-5
    saved = rigging.read_joints(rig)
    prior_weights = weights(skin)
    check(rigging.apply(rig, original, requested_pose={"missing": [1, 0, 0]}), "FAIL")
    assert rigging.read_joints(rig) == saved and weights(skin) == prior_weights
    assert difference(points(skin), after) < 1e-5
    marker.location = original["shoulder.L"]["position"]
    check(rigging.apply(rig), "FAIL")
    assert rigging.read_joints(rig) == saved
    assert difference(points(skin), after) < 1e-5
    check(rigging.apply(rig, original))
    assert difference(points(skin), start) < 1e-5
    check(rigging.apply(rig, saved))
    assert difference(points(skin), after) < 1e-5
    check(rigging.preview(rig, {"missing": [1, 0, 0]}), "FAIL")
    check(rigging.preview(rig, {"wrist.L": [float("nan"), 0, 0]}), "FAIL")
    assert difference(points(skin), after) < 1e-5
    assert bpy.ops.studio.reset_pose() == {"FINISHED"}
    check(rigging.preview(rig, pose))
    assert difference(points(skin), after) < 1e-5
    return changed


def destructive_controls(rig, skin):
    accepted = points(skin)
    skin.modifiers[0].show_viewport = False
    check(rigging.preview(rig, {}), "FAIL")
    skin.modifiers[0].show_viewport = True
    old = rigging.read_joints(rig)
    old_weights = weights(skin)
    bad = rigging.read_joints(rig)
    bad["elbow.L"]["position"][1] += 0.05
    skin.shape_key_add(name="Basis")
    key = skin.shape_key_add(name="Damaged")
    a, b, c = skin.data.loop_triangles[0].vertices[:]
    key.data[c].co = 2 * key.data[a].co - key.data[c].co
    key.value = 1
    original_data = skin.data
    flipped = check(rigging.apply(rig, bad), "FAIL")
    assert original_data == skin.data
    assert flipped["flips"] > 0
    assert rigging.read_joints(rig) == old and weights(skin) == old_weights
    key = skin.data.shape_keys.key_blocks["Damaged"]
    key.data[c].co = key.data[b].co
    collapsed = check(rigging.preview(rig, {}), "FAIL")
    assert collapsed["min_area_ratio"] < 0.01
    skin.shape_key_clear()
    bpy.context.view_layer.update()
    assert difference(points(skin), accepted) < 1e-5
    for group in skin.vertex_groups:
        group.remove([0])
    invalid = check(rigging.preview(rig, {}), "FAIL")
    assert invalid["unweighted"] == 1
    return flipped, collapsed, invalid


def finger_weights():
    hand = bpy.data.meshes.new("Finger near thigh")
    tip = Vector((0.412, 0.008, 0.732))
    def bone(name, parent, a, b):
        return SimpleNamespace(name=name, parent=parent, head_local=Vector(a), tail_local=Vector(b))
    upper = bone("elbow.L", None, (.173, .012, 1.395), (.321, .025, 1.14))
    lower = bone("wrist.L", upper, upper.tail_local, (.38, -.008, .93))
    thigh = bone("knee.L", None, (.094, 0, .88), (.11, -.018, .459))
    calf = bone("ankle.L", thigh, thigh.tail_local, (.118, .012, .085))
    hand.from_pydata([tip, tip + Vector((0.01, 0, 0)), tip + Vector((0, 0.01, 0))], [], [(0, 1, 2)])
    hand.update()
    bones = [upper, lower, thigh, calf]
    slots, values = rigging.skinning._influences(hand, bones)
    groups = {bones[i].name for row, weights in zip(slots, values) for i, w in zip(row, weights) if w > 0}
    assert "wrist.L" in groups and groups <= {"wrist.L", "elbow.L"}, groups
    bpy.data.meshes.remove(hand)


def run(path):
    assert bpy.app.version[:2] == (5, 3)
    rigging.register()
    rigging.register()
    source = humanoid()
    start = points(source)
    assert bpy.ops.studio.create_rig() == {"FINISHED"}
    rig = bpy.context.object
    skin = rigging.bound_mesh(rig)
    finger_weights()
    assert skin.data != source.data and difference(points(skin), start) < 1e-5
    marker = next(o for o in bpy.context.scene.objects if o.get("studio_joint") == "elbow.L")
    assert (marker.location - source.matrix_world @ Vector((0.58, 0, 1.54))).length < 1e-5
    assert bpy.ops.studio.preview_pose() == {"FINISHED"}
    pose = {"wrist.L": [0.52, 0, 0]}
    metrics = check(rigging.preview(rig, pose))
    delta = corrections(rig, skin, marker, pose)
    expected = points(skin)
    saved = rigging.read_joints(rig)
    assert difference(start, points(source)) == 0 and source.vertex_groups["Original"].weight(0) == 1
    name = rig.name
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    bpy.ops.wm.open_mainfile(filepath=str(path))
    rig = bpy.data.objects[name]
    skin = rigging.bound_mesh(rig)
    assert rigging.read_joints(rig) == saved
    check(rigging.apply(rig))
    replay = difference(expected, points(skin))
    assert replay < 1e-5
    check(rigging.reset(rig))
    assert difference(points(skin), start) < 1e-5
    check(rigging.preview(rig, pose))
    controls = destructive_controls(rig, skin)
    return {"metrics": metrics, "changed": delta, "replay": replay, "controls": controls}


if __name__ == "__main__":
    print("RIG_RESULT " + json.dumps(run(Path(sys.argv[-1])), allow_nan=False), flush=True)
